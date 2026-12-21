"""İşler: öğe başına FIFO kuyruk, worker'a iletme, sonuç zip'ini saklama, saklama süresi.

İş yaşam döngüsü: mshub-docs/02-kavramlar.md (İş). Her iş `<jobs>/<id>/` dizinindedir:
`job.json` (durum), `inputs/<param>/<dosya>` (yüklenenler), `result.zip` (sonuç).
Hub veritabanı tutmaz; açılışta `job.json`'lar okunur, yarıda kalan işler `hub_restarted`
hatasıyla kapanır.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

import httpx2

from mshub_hub.catalog import Catalog
from mshub_hub.config import Settings
from mshub_hub.errors import HubError
from mshub_hub.ids import new_id
from mshub_hub.manifest import Manifest
from mshub_hub.params import validate_params
from mshub_hub.supervisor import Supervisor, container_name, iso, parse_keep

TERMINAL = ("done", "error", "cancelled")

log = logging.getLogger(__name__)


@dataclass
class Job:
    id: str
    entry: str
    kind: str  # run | build
    state: str  # queued | building | starting | running | done | error | cancelled
    created_at: float
    message: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)  # parametre → dosya adı
    keep: str | None = None
    evict: bool = False
    wait: bool = False
    clean: bool = False
    started_at: float | None = None
    finished_at: float | None = None
    error: dict[str, str] | None = None
    result_size: int | None = None

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "entry": self.entry,
            "kind": self.kind,
            "state": self.state,
            "message": self.message,
            "error": self.error,
            "params": self.params,
            "files": self.files,
            "created_at": iso(self.created_at),
            "started_at": iso(self.started_at),
            "finished_at": iso(self.finished_at),
            "result_size": self.result_size,
        }


def _error_message(body: bytes) -> str:
    try:
        data = json.loads(body)
        if isinstance(data, dict) and isinstance(data.get("error"), str):
            return data["error"]
    except ValueError:
        pass
    return body.decode("utf-8", errors="replace")[:500] or "boş cevap"


class JobManager:
    def __init__(
        self,
        settings: Settings,
        catalog: Catalog,
        supervisor: Supervisor,
        http: httpx2.AsyncClient,
        *,
        clock: Any = time.time,
    ) -> None:
        self.settings = settings
        self.catalog = catalog
        self.sup = supervisor
        self.http = http
        self.clock = clock
        self.jobs: dict[str, Job] = {}
        self._queues: dict[str, asyncio.Queue[str]] = {}
        self._tasks: set[asyncio.Task[Any]] = set()
        supervisor.has_pending = self.has_pending

    # ── saklama ──────────────────────────────────────────────────────────────

    def dir(self, job_id: str) -> Path:
        return self.settings.jobs_dir / job_id

    def save(self, job: Job) -> None:
        path = self.dir(job.id) / "job.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(job), ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    def load(self) -> None:
        self.settings.jobs_dir.mkdir(parents=True, exist_ok=True)
        now = self.clock()
        for path in sorted(self.settings.jobs_dir.glob("*/job.json")):
            try:
                job = Job(**json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError) as exc:
                log.warning("iş kaydı okunamadı: %s (%s)", path, exc)
                continue
            if job.state not in TERMINAL:
                error = HubError(
                    "hub_restarted", "hub yeniden başladı; iş yarıda kaldı", "işi yeniden gönderin"
                )
                job.state, job.message, job.error, job.finished_at = (
                    "error",
                    error.message,
                    error.to_dict(),
                    now,
                )
                self.save(job)
            self.jobs[job.id] = job

    def get(self, job_id: str) -> Job:
        job = self.jobs.get(job_id)
        if job is None:
            raise HubError(
                "job_not_found",
                f"iş yok: {job_id}",
                "sonuçlar saklama süresinden sonra silinir",
                404,
            )
        return job

    def result_path(self, job_id: str) -> Path:
        job = self.get(job_id)
        path = self.dir(job_id) / "result.zip"
        if job.state != "done" or not path.is_file():
            raise HubError("no_result", f"iş {job_id} sonucu yok (durum: {job.state})", "", 404)
        return path

    def has_pending(self, entry: str) -> bool:
        return any(
            j.entry == entry and j.kind == "run" and j.state == "queued" for j in self.jobs.values()
        )

    # ── gönderme ─────────────────────────────────────────────────────────────

    async def submit_run(
        self,
        entry: str,
        raw_params: dict[str, Any],
        uploads: list[tuple[str, str, BinaryIO]],
        *,
        keep: str | None = None,
        evict: bool = False,
        wait: bool = False,
    ) -> Job:
        manifest = self.catalog.manifest(entry)
        if manifest.kind != "model":
            raise HubError(
                "not_a_model", f"{entry} bir uygulama; işi yok", f"mshub open {entry}", 400
            )
        names = [param for param, _, _ in uploads]
        if dup := sorted({n for n in names if names.count(n) > 1}):
            raise HubError("bad_params", f"aynı dosya parametresi birden çok kez: {dup}", "", 400)
        params = validate_params(manifest, raw_params, set(names))
        parse_keep(keep)
        job = Job(
            id=new_id(),
            entry=entry,
            kind="run",
            state="queued",
            created_at=self.clock(),
            message="sırada",
            params=params,
            files={param: filename for param, filename, _ in uploads},
            keep=keep,
            evict=evict,
            wait=wait,
        )
        directory = self.dir(job.id)
        for param, filename, source in uploads:
            target = directory / "inputs" / param / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(_copy, source, target)
        directory.mkdir(parents=True, exist_ok=True)
        self.jobs[job.id] = job
        self.save(job)
        self._queue(entry).put_nowait(job.id)
        return job

    async def submit_build(self, entry: str, *, clean: bool = False) -> Job:
        self.catalog.manifest(entry)
        job = Job(new_id(), entry, "build", "queued", self.clock(), "sırada", clean=clean)
        self.dir(job.id).mkdir(parents=True, exist_ok=True)
        self.jobs[job.id] = job
        self.save(job)
        self._spawn(self._run_build(job))
        return job

    def delete(self, job_id: str) -> Job | None:
        """Kuyruktaki işi iptal eder (iş döner); bitmiş işi sonucuyla siler (None döner)."""
        job = self.get(job_id)
        if job.state == "queued":
            self._finish(job, "cancelled", "iptal edildi")
            return job
        if job.state in TERMINAL:
            shutil.rmtree(self.dir(job_id), ignore_errors=True)
            self.jobs.pop(job_id, None)
            return None
        raise HubError(
            "job_running",
            f"iş {job_id} çalışıyor ({job.state}); iptal edilemez",
            "bitmesini bekleyin",
        )

    # ── yürütme ──────────────────────────────────────────────────────────────

    def _queue(self, entry: str) -> asyncio.Queue[str]:
        queue = self._queues.get(entry)
        if queue is None:
            queue = self._queues[entry] = asyncio.Queue()
            self._spawn(self._runner(queue))
        return queue

    async def _runner(self, queue: asyncio.Queue[str]) -> None:
        while True:
            job = self.jobs.get(await queue.get())
            if job is not None and job.state == "queued":
                await self._run(job)

    def _set(self, job: Job, state: str, message: str) -> None:
        changed = job.state != state
        job.state, job.message = state, message
        if changed:
            self.save(job)

    def _finish(
        self, job: Job, state: str, message: str, error: dict[str, str] | None = None
    ) -> None:
        job.state, job.message, job.error = state, message, error
        job.finished_at = self.clock()
        self.save(job)

    async def _run(self, job: Job) -> None:
        job.started_at = self.clock()
        acquired = False
        try:
            manifest = self.catalog.manifest(job.entry)
            await self.sup.acquire(
                job.entry,
                keep=job.keep,
                evict=job.evict,
                wait=job.wait,
                progress=lambda state, message: self._set(job, state, message),
            )
            acquired = True
            self._set(job, "running", "çıkarım sürüyor")
            await self._infer(job, manifest)
            self._finish(job, "done", "tamam")
        except HubError as exc:
            self._finish(job, "error", exc.message, exc.to_dict())
        except Exception as exc:
            log.exception("iş %s beklenmedik hata", job.id)
            error = HubError("internal", f"hub hatası: {exc}", "docker logs mshub-hub")
            self._finish(job, "error", error.message, error.to_dict())
        finally:
            if acquired:
                self.sup.release(job.entry)

    async def _infer(self, job: Job, m: Manifest) -> None:
        directory = self.dir(job.id)
        url = f"http://{container_name(m.name)}:{m.port}/api/infer"
        handles: list[BinaryIO] = []
        try:
            # `params` dosya adı olmayan bir parça: dosya yüklenmese de istek multipart
            # gider (httpx2 yalnız `data` ile urlencoded gönderir; 03 §2 multipart ister).
            files: list[tuple[str, tuple[str | None, Any]]] = [
                ("params", (None, json.dumps(job.params)))
            ]
            # Eşzamanlı tutamaklar bilerek: httpx2 multipart gövdesi dosyadan parça parça okur.
            for param, filename in job.files.items():
                handle = open(directory / "inputs" / param / filename, "rb")  # noqa: SIM115, ASYNC230
                handles.append(handle)
                files.append((param, (filename, handle)))
            async with self.http.stream(
                "POST",
                url,
                files=files,
                timeout=httpx2.Timeout(None, connect=10.0),
            ) as response:
                if response.status_code == 200:
                    part = directory / "result.zip.part"
                    size = 0
                    with open(part, "wb") as out:  # noqa: ASYNC230 — yerel diske parça yazımı
                        async for chunk in response.aiter_bytes():
                            out.write(chunk)
                            size += len(chunk)
                    part.replace(directory / "result.zip")
                    job.result_size = size
                    return
                status, body = response.status_code, await response.aread()
        except httpx2.TransportError as exc:
            if not await self.sup.check_alive(m.name):
                raise HubError(
                    "crashed", f"{m.name} iş sırasında kapandı", f"mshub logs {m.name}"
                ) from exc
            raise HubError(
                "infer_failed", f"worker'a ulaşılamadı: {exc}", f"mshub logs {m.name}"
            ) from exc
        finally:
            for handle in handles:
                handle.close()
        message = _error_message(body)
        if status < 500:
            raise HubError("bad_input", message, f"mshub run {m.name} --help", status=400)
        raise HubError("infer_failed", message, f"mshub logs {m.name}")

    async def _run_build(self, job: Job) -> None:
        job.started_at = self.clock()
        self._set(job, "building", "derleme sırası bekleniyor")

        def on_line(line: str) -> None:
            job.message = line

        try:
            await self.sup.build(job.entry, clean=job.clean, on_line=on_line)
            self._finish(job, "done", "derlendi")
        except HubError as exc:
            self._finish(job, "error", exc.message, exc.to_dict())
        except Exception as exc:
            log.exception("derleme işi %s beklenmedik hata", job.id)
            error = HubError("internal", f"hub hatası: {exc}", "docker logs mshub-hub")
            self._finish(job, "error", error.message, error.to_dict())

    # ── temizlik ─────────────────────────────────────────────────────────────

    def cleanup_once(self) -> None:
        """Saklama süresi geçmiş bitmiş işleri, sonuçlarıyla birlikte siler."""
        retention = self.settings.job_retention_s
        if retention is None:
            return
        cutoff = self.clock() - retention
        for job in list(self.jobs.values()):
            if job.state in TERMINAL and job.finished_at is not None and job.finished_at < cutoff:
                shutil.rmtree(self.dir(job.id), ignore_errors=True)
                self.jobs.pop(job.id, None)

    def _spawn(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def shutdown(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)


def _copy(source: BinaryIO, target: Path) -> None:
    source.seek(0)
    with open(target, "wb") as out:
        shutil.copyfileobj(source, out, 1024 * 1024)
