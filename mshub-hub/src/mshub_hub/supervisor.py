"""Lifecycle, GPU arbiter and idle reaper.

Entry states: mshub-docs/02-concepts.md (Entry). VRAM rules: decisions/0006.

Concurrency:
- one lock per entry: build, start and stop run one after another on the same entry;
- a single admission lock: the VRAM decision and evictions; once room is reserved the entry goes
  into the ledger as `starting` right away, so two entries starting at the same time cannot
  exceed the budget together;
- eviction does not take the victim's lock: it picks only a `ready` entry and makes it
  `stopping` with no `await` in between; whoever starts a job makes the `ready → busy`
  transition the same way.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Coroutine, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx2

from mshub_hub.catalog import Catalog
from mshub_hub.config import Settings
from mshub_hub.docker_backend import (
    LABEL_ENTRY,
    LABEL_IDLE,
    LABEL_KIND,
    LABEL_MANAGED,
    LABEL_STARTED,
    LABEL_VRAM,
    BindMount,
    BuildError,
    DockerBackend,
    RunSpec,
)
from mshub_hub.errors import HubError
from mshub_hub.manifest import Manifest, duration_seconds

# States that hold VRAM (counted in the ledger).
ACTIVE = ("starting", "ready", "busy", "stopping")
LOG_TAIL = 50

log = logging.getLogger(__name__)

Progress = Callable[[str, str], None]  # (job state, message)


def _noop(state: str, message: str) -> None:
    pass


def _availability(status: str, reason: str | None) -> dict[str, str | None]:
    return {"status": status, "reason": reason}


def container_name(entry: str) -> str:
    return f"mshub-{entry}"


def iso(ts: float | None) -> str | None:
    return None if ts is None else datetime.fromtimestamp(ts, UTC).isoformat()


def parse_keep(keep: str | None) -> int | None:
    """`--keep` duration → seconds (`never` → None); 400 if invalid."""
    if keep is None:
        return None
    try:
        return duration_seconds(keep)
    except ValueError as exc:
        raise HubError("bad_params", f"keep: {exc}", "e.g. --keep 30m", status=400) from exc


def _parse_iso(value: str | None) -> float | None:
    try:
        return datetime.fromisoformat(value).timestamp() if value else None
    except ValueError:
        return None


@dataclass
class Runtime:
    """In-memory state of an entry that has a container (or whose last attempt failed)."""

    name: str
    kind: str
    state: str  # starting | ready | busy | stopping | error
    vram_gb: float
    idle_s: int | None  # None = never
    since: float
    last_used: float
    url: str | None = None
    error: str | None = None
    log_tail: str | None = None


class Supervisor:
    def __init__(
        self,
        settings: Settings,
        catalog: Catalog,
        backend: DockerBackend,
        http: httpx2.AsyncClient,
        *,
        clock: Callable[[], float] = time.time,
        poll_s: float = 0.25,
        vram_wait_s: float = 1.0,
    ) -> None:
        self.settings = settings
        self.catalog = catalog
        self.backend = backend
        self.http = http
        self.clock = clock
        self.poll_s = poll_s
        self.vram_wait_s = vram_wait_s
        self.runtime: dict[str, Runtime] = {}
        # Set by the jobs layer: an entry with queued jobs does not count as idle.
        self.has_pending: Callable[[str], bool] = lambda name: False
        self._locks: dict[str, asyncio.Lock] = {}
        self._admission = asyncio.Lock()
        self._tasks: set[asyncio.Task[Any]] = set()

    # ── state ────────────────────────────────────────────────────────────────

    def _lock(self, name: str) -> asyncio.Lock:
        return self._locks.setdefault(name, asyncio.Lock())

    def state_of(self, name: str, manifest: Manifest | None, built: bool) -> str:
        """`built`: whether the entry's image exists. A single entry uses `backend.image_exists`
        (~20 ms), the whole catalog one `backend.images` call (~300 ms, Docker Desktop)."""
        if manifest is None:
            return "invalid"
        rt = self.runtime.get(name)
        if rt is not None:
            return rt.state
        return "built" if built else "absent"

    def vram_used(self) -> float:
        return sum(rt.vram_gb for rt in self.runtime.values() if rt.state in ACTIVE)

    def availability(self, m: Manifest, built: bool) -> dict[str, str | None]:
        """What a plain `run` / `start` does right now (decisions/0011): `ready` runs at once,
        `startable` cold-starts, `blocked` returns an admission error. No side effects."""
        rt = self.runtime.get(m.name)
        state = rt.state if rt is not None else None
        if state == "busy":
            return _availability("ready", "running a job; new jobs are queued")
        if state == "ready":
            return _availability("ready", None)
        if state == "error":
            return _availability("blocked", f"last start failed → mshub logs {m.name}")
        if state == "starting":
            return _availability("startable", "starting")
        try:
            self._check_weights(m)
            self._resolve_mounts(m)
        except HubError as exc:
            reason = {
                "weights_missing": f"weights missing → mshub info {m.name}",
                "mount_missing": "host path not set (.env)",
            }[exc.code]
            return _availability("blocked", reason)
        try:
            victims = self._plan(m, evict=False)
        except HubError:
            return _availability("blocked", self._vram_reason(m))
        notes = ["stopping"] if state == "stopping" else []
        if victims:
            notes.append(f"stops idle {', '.join(victims)}")
        if not built:
            notes.append("built on first run")
        return _availability("startable", "; ".join(notes) or None)

    def _vram_reason(self, m: Manifest) -> str:
        budget = self.settings.vram_budget_gb
        if m.vram_gb > budget:
            return f"needs more VRAM than the budget ({m.vram_gb:g} > {budget:g} GB)"
        try:
            victims = self._plan(m, evict=True)
        except HubError:
            holders = [
                f"{rt.name} {rt.vram_gb:g} GB"
                for rt in self.runtime.values()
                if rt.state in ACTIVE and rt.vram_gb > 0 and rt.name != m.name
            ]
            return f"no VRAM; held by: {', '.join(holders)}"
        apps = [name for name in victims if self.runtime[name].kind == "app"]
        return f"no VRAM; --evict stops {', '.join(apps)}"

    def ps(self) -> dict[str, Any]:
        now = self.clock()
        entries = []
        for rt in sorted(self.runtime.values(), key=lambda r: r.name):
            idle_left = None
            if rt.state == "ready" and rt.idle_s is not None:
                idle_left = max(0, round(rt.last_used + rt.idle_s - now))
            entries.append(
                {
                    "name": rt.name,
                    "kind": rt.kind,
                    "state": rt.state,
                    "since": iso(rt.since),
                    "last_used": iso(rt.last_used),
                    "idle_timeout": rt.idle_s,
                    "idle_left": idle_left,
                    "vram_gb": rt.vram_gb,
                    "url": rt.url,
                    "error": rt.error,
                }
            )
        return {
            "entries": entries,
            "vram_used_gb": self.vram_used(),
            "vram_budget_gb": self.settings.vram_budget_gb,
        }

    async def logs(self, name: str, tail: int) -> str:
        self.catalog.get(name)
        text = await asyncio.to_thread(self.backend.logs, container_name(name), tail)
        if text is not None:
            return text
        return self._saved_logs(name, tail)

    async def follow_logs(self, name: str, tail: int) -> Iterator[bytes]:
        """Live log stream; if there is no container, the saved last lines as one chunk."""
        self.catalog.get(name)
        stream = await asyncio.to_thread(self.backend.follow_logs, container_name(name), tail)
        if stream is not None:
            return stream
        return iter([self._saved_logs(name, tail).encode()])

    def _saved_logs(self, name: str, tail: int) -> str:
        rt = self.runtime.get(name)
        if rt is not None and rt.log_tail:
            return "\n".join(rt.log_tail.splitlines()[-tail:]) + "\n"
        raise HubError("not_running", f"{name} is not running; no logs", f"mshub start {name}", 404)

    # ── build ────────────────────────────────────────────────────────────────

    async def build(
        self, name: str, *, clean: bool = False, on_line: Callable[[str], None] = lambda _: None
    ) -> None:
        manifest = self.catalog.manifest(name)
        async with self._lock(name):
            if clean:
                await self._settle(name)
                rt = self.runtime.get(name)
                if rt is not None and rt.state == "busy":
                    raise HubError(
                        "entry_busy", f"{name} is running a job", "try again when the job finishes"
                    )
                if rt is not None:
                    rt.state = "stopping"
                    await self._remove(name)
                for mount in manifest.mounts:
                    if mount.volume and await asyncio.to_thread(
                        self.backend.remove_volume, mount.volume
                    ):
                        log.info("volume deleted: %s", mount.volume)
            await self._build_locked(manifest, on_line)

    async def _build_locked(self, m: Manifest, on_line: Callable[[str], None]) -> None:
        context = self.catalog.get(m.name).context
        log.info("building: %s (%s)", m.image, context)
        try:
            await asyncio.to_thread(self.backend.build, context, m.image, m.name, on_line)
        except BuildError as exc:
            raise HubError(
                "build_failed", f"{m.image} failed to build:\n{exc}", f"mshub build {m.name}"
            ) from exc
        try:
            await asyncio.to_thread(self.backend.remove_other_images, m.name, m.image)
        except Exception:  # a failed cleanup does not fail the build
            log.exception("could not clean up old images: %s", m.name)

    # ── start ────────────────────────────────────────────────────────────────

    async def _settle(self, name: str) -> None:
        """Waits for a transition driven by another path (adoption, eviction) to finish."""
        while (rt := self.runtime.get(name)) is not None and rt.state in ("starting", "stopping"):
            await asyncio.sleep(self.poll_s)

    async def ensure_running(
        self,
        name: str,
        *,
        keep: str | None = None,
        evict: bool = False,
        wait: bool = False,
        progress: Progress = _noop,
    ) -> Runtime:
        """Builds, makes room, starts and waits until the entry is `ready` (or `busy`)."""
        manifest = self.catalog.manifest(name)
        keep_s = parse_keep(keep)
        async with self._lock(name):
            await self._settle(name)
            rt = self.runtime.get(name)
            if rt is not None and rt.state in ("ready", "busy"):
                if keep is not None:
                    rt.idle_s = keep_s
                return rt
            if rt is not None:  # `error` record left by the previous attempt
                self.runtime.pop(name)
            self._check_weights(manifest)
            mounts = self._resolve_mounts(manifest)
            if not await asyncio.to_thread(self.backend.image_exists, manifest.image):
                progress("building", f"building {manifest.image}")
                await self._build_locked(manifest, lambda line: progress("building", line))
            progress("starting", "reserving VRAM" if manifest.gpu else "starting")
            idle_s = keep_s if keep is not None else manifest.idle_seconds
            rt = await self._admit(manifest, idle_s, evict, wait, progress)
            progress("starting", f"{container_name(name)} started, waiting for health")
            try:
                await asyncio.to_thread(self.backend.remove_container, container_name(name))
                await asyncio.to_thread(self.backend.run, self._spec(manifest, rt, mounts))
                await self._wait_healthy(manifest)
            except HubError as exc:
                await self._fail(name, rt, exc)
                raise
            except Exception as exc:
                error = HubError(
                    "start_failed", f"{name} could not be started: {exc}", f"mshub logs {name}"
                )
                await self._fail(name, rt, error)
                raise error from exc
            rt.state = "ready"
            rt.last_used = self.clock()
            log.info("ready: %s", name)
            return rt

    async def acquire(
        self,
        name: str,
        *,
        keep: str | None = None,
        evict: bool = False,
        wait: bool = False,
        progress: Progress = _noop,
    ) -> Runtime:
        """Makes the entry `busy` for a job; restarts it if an eviction stopped it in between."""
        while True:
            rt = await self.ensure_running(
                name, keep=keep, evict=evict, wait=wait, progress=progress
            )
            if self.runtime.get(name) is rt and rt.state == "ready":
                rt.state = "busy"
                return rt
            await asyncio.sleep(0)

    def release(self, name: str) -> None:
        rt = self.runtime.get(name)
        if rt is not None and rt.state == "busy":
            rt.state = "ready"
            rt.last_used = self.clock()

    def _check_weights(self, m: Manifest) -> None:
        missing = [w for w in self.catalog.weights(m) if not w.present]
        if missing:
            raise HubError(
                "weights_missing",
                f"{m.name} weights not in the HF cache: {', '.join(w.weight.repo for w in missing)}",
                "\n".join(w.weight.download_command for w in missing),
            )

    def _resolve_mounts(self, m: Manifest) -> list[BindMount]:
        mounts: list[BindMount] = []
        missing: list[str] = []
        for mount in m.mounts:
            read_only = mount.mode == "ro"
            if mount.volume:
                mounts.append(BindMount(mount.volume, mount.target, read_only, volume=True))
                continue
            assert mount.env_var is not None
            source = self.settings.mounts.get(mount.env_var)
            if not source:
                missing.append(mount.env_var)
                continue
            mounts.append(BindMount(source, mount.target, read_only, volume=False))
        if missing:
            raise HubError(
                "mount_missing",
                f"host path not set for {m.name}: {', '.join(missing)}",
                "add it to .env and pass it to the hub in docker-compose.yml, then: make up",
            )
        return mounts

    def _url(self, m: Manifest) -> str | None:
        return f"http://127.0.0.1:{m.ui.host_port}{m.ui.path}" if m.ui else None

    def _spec(self, m: Manifest, rt: Runtime, mounts: list[BindMount]) -> RunSpec:
        labels = {
            LABEL_MANAGED: "true",
            LABEL_ENTRY: m.name,
            LABEL_KIND: m.kind,
            LABEL_IDLE: "never" if rt.idle_s is None else str(rt.idle_s),
            LABEL_VRAM: f"{m.vram_gb:g}",
            LABEL_STARTED: iso(rt.since) or "",
        }
        return RunSpec(
            name=container_name(m.name),
            image=m.image,
            labels=labels,
            network=self.settings.network,
            env={**m.env, "MSHUB_WORKER_PORT": str(m.port)},
            mounts=mounts,
            gpu=m.gpu,
            publish={m.port: m.ui.host_port} if m.ui else {},
        )

    async def _wait_healthy(self, m: Manifest) -> None:
        name = container_name(m.name)
        url = f"http://{name}:{m.port}{m.ui.path if m.ui else '/healthz'}"
        deadline = time.monotonic() + m.startup_seconds
        while True:
            try:
                response = await self.http.get(url, timeout=2.0)
                if response.status_code == 200:
                    return
            except httpx2.TransportError:
                pass
            status = await asyncio.to_thread(self.backend.status, name)
            if status != "running":
                raise HubError(
                    "crashed",
                    f"{name} exited during startup (status: {status})",
                    f"mshub logs {m.name}",
                )
            if time.monotonic() >= deadline:
                raise HubError(
                    "start_timeout",
                    f"{name} did not become healthy within {m.startup_timeout}",
                    f"mshub logs {m.name}",
                )
            await asyncio.sleep(self.poll_s)

    async def _fail(self, name: str, rt: Runtime, exc: HubError) -> None:
        """Saves the container's last logs and removes it; the entry stays in `error` (holds no VRAM)."""
        log.warning("error: %s — %s", name, exc.message)
        cname = container_name(name)
        try:
            rt.log_tail = await asyncio.to_thread(self.backend.logs, cname, LOG_TAIL)
            await asyncio.to_thread(self.backend.remove_container, cname)
        except Exception:
            log.exception("could not clean up the failed container: %s", cname)
        rt.state = "error"
        rt.error = exc.message
        self.runtime[name] = rt

    async def check_alive(self, name: str) -> bool:
        """Whether the container is running; if not, moves the entry to `error` with `crashed`."""
        cname = container_name(name)
        status = await asyncio.to_thread(self.backend.status, cname)
        if status == "running":
            return True
        rt = self.runtime.get(name)
        if rt is not None and rt.state != "error":
            await self._fail(
                name,
                rt,
                HubError("crashed", f"{cname} exited (status: {status})", f"mshub logs {name}"),
            )
        return False

    # ── GPU arbiter ──────────────────────────────────────────────────────────

    async def _admit(
        self, m: Manifest, idle_s: int | None, evict: bool, wait: bool, progress: Progress
    ) -> Runtime:
        while True:
            async with self._admission:
                try:
                    victims = self._plan(m, evict)
                except HubError as exc:
                    if not wait:
                        raise
                    waiting = exc.message
                else:
                    for victim in victims:  # no await in between: they cannot become busy
                        self.runtime[victim].state = "stopping"
                    for victim in victims:
                        log.info("evicting: %s (for %s)", victim, m.name)
                        progress("starting", f"stopping {victim} to free VRAM")
                        await self._remove(victim)
                    now = self.clock()
                    rt = Runtime(
                        m.name, m.kind, "starting", m.vram_gb, idle_s, now, now, self._url(m)
                    )
                    self.runtime[m.name] = rt
                    return rt
            progress("starting", f"waiting for VRAM — {waiting}")
            await asyncio.sleep(self.vram_wait_s)

    def _plan(self, m: Manifest, evict: bool) -> list[str]:
        """Entries to stop to make it fit (LRU, only `ready`); `vram_busy` if it cannot fit."""
        if not m.gpu:
            return []
        budget = self.settings.vram_budget_gb
        if m.vram_gb > budget:
            raise HubError(
                "vram_busy",
                f"{m.name} needs {m.vram_gb:g} GB; the budget is only {budget:g} GB",
                "MSHUB_VRAM_BUDGET_GB (.env) or vram_gb in the manifest",
            )
        holders = [
            rt
            for rt in self.runtime.values()
            if rt.state in ACTIVE and rt.vram_gb > 0 and rt.name != m.name
        ]
        free = budget - sum(rt.vram_gb for rt in holders)
        victims: list[str] = []
        candidates = sorted(
            (rt for rt in holders if rt.state == "ready" and (rt.kind == "model" or evict)),
            key=lambda rt: rt.last_used,
        )
        for rt in candidates:
            if free >= m.vram_gb:
                break
            victims.append(rt.name)
            free += rt.vram_gb
        if free >= m.vram_gb:
            return victims
        held = ", ".join(f"{rt.name} {rt.vram_gb:g} GB ({rt.state})" for rt in holders)
        raise HubError(
            "vram_busy",
            f"{m.name} needs {m.vram_gb:g} GB of VRAM (budget {budget:g} GB; held by: {held})",
            "--evict also stops idle apps; --wait waits until there is room; or: mshub stop <name>",
        )

    # ── stopping, reaping, adoption ──────────────────────────────────────────

    async def _remove(self, name: str) -> None:
        try:
            await asyncio.to_thread(self.backend.remove_container, container_name(name))
        finally:
            self.runtime.pop(name, None)

    async def stop(self, name: str, reason: str = "request") -> None:
        self.catalog.get(name)
        async with self._lock(name):
            await self._settle(name)
            rt = self.runtime.get(name)
            if rt is None:
                return
            if rt.state == "busy":
                raise HubError(
                    "entry_busy", f"{name} is running a job", "try again when the job finishes"
                )
            log.info("stopping: %s (%s)", name, reason)
            rt.state = "stopping"
            await self._remove(name)

    async def reap_once(self) -> None:
        """Stops `ready` entries whose idle timeout has expired; catches ones that exited by themselves."""
        now = self.clock()
        containers = {c.name: c for c in await asyncio.to_thread(self.backend.managed)}
        for name, rt in list(self.runtime.items()):
            if rt.state != "ready" or self._lock(name).locked():
                continue
            info = containers.get(container_name(name))
            if info is None or info.status != "running":
                await self.check_alive(name)
                continue
            if (
                rt.idle_s is not None
                and now - rt.last_used >= rt.idle_s
                and not self.has_pending(name)
            ):
                try:
                    await self.stop(name, reason="idle timeout expired")
                except HubError:
                    pass

    async def adopt(self) -> None:
        """Adopts labelled containers at startup (01-architecture: If the hub restarts)."""
        entries = self.catalog.refresh()
        now = self.clock()
        for info in await asyncio.to_thread(self.backend.managed):
            name = info.labels.get(LABEL_ENTRY, "")
            entry = entries.get(name)
            if entry is None or entry.manifest is None or info.name != container_name(name):
                log.warning("not adopted: %s (no valid entry in the catalog)", info.name)
                continue
            m = entry.manifest
            idle_label = info.labels.get(LABEL_IDLE, "")
            if idle_label == "never":
                idle_s = None
            elif idle_label.isdigit():
                idle_s = int(idle_label)
            else:
                idle_s = m.idle_seconds
            try:
                vram = float(info.labels.get(LABEL_VRAM, m.vram_gb))
            except ValueError:
                vram = m.vram_gb
            since = _parse_iso(info.labels.get(LABEL_STARTED)) or now
            rt = Runtime(name, m.kind, "starting", vram, idle_s, since, now, self._url(m))
            self.runtime[name] = rt
            if info.status != "running":
                await self._fail(
                    name,
                    rt,
                    HubError("crashed", f"{info.name} was found stopped", f"mshub logs {name}"),
                )
                continue
            self._spawn(self._adopt_health(m, rt))

    async def _adopt_health(self, m: Manifest, rt: Runtime) -> None:
        try:
            await self._wait_healthy(m)
        except HubError as exc:
            await self._fail(m.name, rt, exc)
            return
        rt.state = "ready"
        rt.last_used = self.clock()
        log.info("adopted: %s", m.name)

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def shutdown(self) -> None:
        """On hub shutdown, leaves entries alone (adopted on the next start); only ends the tasks."""
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
