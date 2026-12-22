"""Docker layer. The only place in the hub that talks to Docker — mshub-docs/03-contracts.md §6.

Running, listing, logs and volumes use the docker SDK. Builds use the `docker build` CLI
(BuildKit): entry Dockerfiles use `RUN --mount=type=cache`, which the SDK's old builder does
not support. The CLI and the buildx plugin are copied into the hub image from
`docker:<version>-cli`.

The methods are synchronous (they block); the supervisor calls them with `asyncio.to_thread`.
Unit tests implement the same interface with a fake class.
"""

from __future__ import annotations

import logging
import subprocess
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

LABEL_MANAGED = "io.mshub.managed"
LABEL_ENTRY = "io.mshub.entry"
LABEL_KIND = "io.mshub.kind"
LABEL_IDLE = "io.mshub.idle_timeout"
LABEL_VRAM = "io.mshub.vram_gb"
LABEL_STARTED = "io.mshub.started_at"

BUILD_TAIL_LINES = 30

log = logging.getLogger(__name__)


class BuildError(Exception):
    """The build failed; the message is the last lines of the build output."""


@dataclass(frozen=True)
class BindMount:
    source: str  # host path or volume name
    target: str
    read_only: bool
    volume: bool


@dataclass(frozen=True)
class RunSpec:
    name: str
    image: str
    labels: dict[str, str]
    network: str
    env: dict[str, str]
    mounts: list[BindMount] = field(default_factory=list)
    gpu: bool = False
    # container port → host port to publish on 127.0.0.1 (apps only)
    publish: dict[int, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ContainerInfo:
    name: str
    status: str  # running | exited | created | ...
    labels: dict[str, str]


class DockerBackend(Protocol):
    def images(self) -> set[str]: ...
    def image_exists(self, tag: str) -> bool: ...
    def build(
        self, context: Path, tag: str, entry: str, on_line: Callable[[str], None]
    ) -> None: ...
    def remove_other_images(self, entry: str, keep_tag: str) -> None: ...
    def run(self, spec: RunSpec) -> None: ...
    def remove_container(self, name: str) -> None: ...
    def status(self, name: str) -> str | None: ...
    def managed(self) -> list[ContainerInfo]: ...
    def logs(self, name: str, tail: int) -> str | None: ...
    def follow_logs(self, name: str, tail: int) -> Iterator[bytes] | None: ...
    def remove_volume(self, name: str) -> bool: ...


class DockerSDKBackend:
    def __init__(self) -> None:
        import docker

        self._docker = docker
        self.client = docker.from_env()

    def images(self) -> set[str]:
        tags: set[str] = set()
        for image in self.client.images.list(filters={"label": LABEL_ENTRY}):
            tags.update(image.tags)
        return tags

    def image_exists(self, tag: str) -> bool:
        try:
            self.client.images.get(tag)
        except self._docker.errors.ImageNotFound:
            return False
        return True

    def build(self, context: Path, tag: str, entry: str, on_line: Callable[[str], None]) -> None:
        cmd = [
            "docker",
            "build",
            "--progress=plain",
            "--tag",
            tag,
            "--label",
            f"{LABEL_ENTRY}={entry}",
            str(context),
        ]
        tail: deque[str] = deque(maxlen=BUILD_TAIL_LINES)
        with subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        ) as proc:
            assert proc.stdout is not None
            for raw in proc.stdout:
                line = raw.rstrip()
                if line:
                    tail.append(line)
                    on_line(line)
        if proc.returncode != 0:
            raise BuildError("\n".join(tail))

    def remove_other_images(self, entry: str, keep_tag: str) -> None:
        """Deletes the entry's other version-tagged and dangling images; skips any in use."""
        keep = self.client.images.get(keep_tag).id
        for image in self.client.images.list(filters={"label": f"{LABEL_ENTRY}={entry}"}):
            if image.id == keep:
                continue
            try:
                self.client.images.remove(image.id)
            except self._docker.errors.APIError as exc:
                log.info("old image not deleted (%s): %s", image.tags or image.short_id, exc)

    def run(self, spec: RunSpec) -> None:
        types = self._docker.types
        self.client.containers.run(
            spec.image,
            name=spec.name,
            detach=True,
            labels=spec.labels,
            network=spec.network,
            environment=spec.env,
            mounts=[
                types.Mount(
                    target=m.target,
                    source=m.source,
                    type="volume" if m.volume else "bind",
                    read_only=m.read_only,
                )
                for m in spec.mounts
            ],
            ports={f"{c}/tcp": ("127.0.0.1", h) for c, h in spec.publish.items()},
            device_requests=(
                [types.DeviceRequest(count=-1, capabilities=[["gpu"]])] if spec.gpu else None
            ),
        )

    def _container(self, name: str):
        try:
            return self.client.containers.get(name)
        except self._docker.errors.NotFound:
            return None

    def remove_container(self, name: str) -> None:
        container = self._container(name)
        if container is None:
            return
        if container.status == "running":
            container.stop(timeout=10)  # worker contract: exits within 10 s of SIGTERM
        try:
            container.remove(force=True)
        except self._docker.errors.NotFound:
            pass

    def status(self, name: str) -> str | None:
        container = self._container(name)
        return None if container is None else container.status

    def managed(self) -> list[ContainerInfo]:
        return [
            ContainerInfo(c.name, c.status, dict(c.labels))
            for c in self.client.containers.list(
                all=True, filters={"label": f"{LABEL_MANAGED}=true"}
            )
        ]

    def logs(self, name: str, tail: int) -> str | None:
        container = self._container(name)
        if container is None:
            return None
        return container.logs(tail=tail).decode("utf-8", errors="replace")

    def follow_logs(self, name: str, tail: int) -> Iterator[bytes] | None:
        """The last `tail` lines, then new ones; ends when the container stops (blocking generator)."""
        container = self._container(name)
        if container is None:
            return None
        return container.logs(stream=True, follow=True, tail=tail)

    def remove_volume(self, name: str) -> bool:
        try:
            self.client.volumes.get(name).remove(force=True)
        except self._docker.errors.NotFound:
            return False
        return True
