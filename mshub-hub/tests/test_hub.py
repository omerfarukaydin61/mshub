"""Hub API'si ve yaşam döngüsü — sahte Docker ve sahte worker'larla."""

import io
import json
import time
import zipfile

from conftest import entry_states, submit, wait_job, wait_state

# ── katalog ──────────────────────────────────────────────────────────────────


def test_catalog_list(client):
    items = {i["name"]: i for i in client.get("/api/catalog").json()}
    assert items["echo"]["state"] == "absent"
    assert items["echo"]["weights"] == "n/a"
    assert items["weighted"]["weights"] == "missing"
    assert items["broken"]["state"] == "invalid" and items["broken"]["error"]
    assert items["gui"]["kind"] == "app" and items["gui"]["vram_gb"] == 8


def test_catalog_entry_detail(client):
    detail = client.get("/api/catalog/weighted").json()
    assert detail["image"] == "mshub-weighted:0.1.0"
    assert detail["idle_seconds"] == 600
    assert {w["repo"]: w["present"] for w in detail["weights"]} == {
        "acme/missing-model": False,
        "acme/present-model": True,
    }
    assert detail["weights"][0]["command"] == "hf download acme/missing-model"
    missing = client.get("/api/catalog/nope")
    assert missing.status_code == 404 and missing.json()["code"] == "not_found"


# ── işler ────────────────────────────────────────────────────────────────────


def test_cold_then_warm_job(client, backend):
    job = wait_job(client, submit(client, "echo", {"msg": "selam"}))
    assert job["state"] == "done", job
    assert backend.builds == ["mshub-echo:0.1.0"]
    spec = backend.runs[0]
    assert spec.name == "mshub-echo" and spec.network == "mshub-test" and not spec.gpu
    assert spec.env["MSHUB_WORKER_PORT"] == "8000"
    assert (
        spec.labels["io.mshub.managed"] == "true" and spec.labels["io.mshub.idle_timeout"] == "600"
    )

    result = client.get(f"/api/jobs/{job['id']}/result")
    assert result.headers["content-type"] == "application/zip"
    data = json.loads(zipfile.ZipFile(io.BytesIO(result.content)).read("result.json"))
    assert data["params"] == {"msg": "selam", "sleep": 0, "fail": False, "crash": False}

    assert entry_states(client) == {"echo": "ready"}
    warm = wait_job(client, submit(client, "echo"))
    assert warm["state"] == "done"
    assert len(backend.builds) == 1 and len(backend.runs) == 1


def test_job_with_file_is_forwarded(client, workers):
    files = {"file": ("not.txt", b"dosya icerigi", "text/plain")}
    job = wait_job(client, submit(client, "echo", files=files))
    assert job["state"] == "done" and job["files"] == {"file": "not.txt"}
    body = workers.requests[-1]
    assert b'name="file"; filename="not.txt"' in body and b"dosya icerigi" in body


def test_failed_job_keeps_entry_ready(client):
    job = wait_job(client, submit(client, "echo", {"fail": True}))
    assert job["state"] == "error"
    assert job["error"]["code"] == "infer_failed" and job["error"]["error"] == "istenen hata"
    assert entry_states(client) == {"echo": "ready"}
    bad = wait_job(client, submit(client, "echo", {"msg": "kötü"}))
    assert bad["error"]["code"] == "bad_input"


def test_bad_params_rejected_at_submit(client):
    response = client.post("/api/jobs", data={"entry": "echo", "params": '{"nope": 1}'})
    assert response.status_code == 400
    assert response.json()["code"] == "bad_params"
    assert response.json()["hint"] == "mshub run echo --help"
    assert client.post("/api/jobs", data={"entry": "echo", "params": "[1]"}).status_code == 400
    assert client.post("/api/jobs", data={"entry": "gui"}).json()["code"] == "not_a_model"
    assert client.post("/api/jobs", data={"entry": "echo", "keep": "5d"}).status_code == 400


def test_weights_missing(client, backend):
    job = wait_job(client, submit(client, "weighted"))
    assert job["error"]["code"] == "weights_missing"
    assert job["error"]["hint"] == "hf download acme/missing-model"
    assert backend.builds == []  # ağırlık yoksa derlemeye bile girmez


def test_mounts_resolved_or_missing(make_client, backend):
    with make_client() as client:
        assert wait_job(client, submit(client, "mounted"))["state"] == "done"
        mount = backend.runs[-1].mounts[0]
        assert (mount.source, mount.target, mount.read_only, mount.volume) == (
            "C:/Users/test/thing",
            "/thing",
            True,
            False,
        )
    backend.containers.clear()
    with make_client(mounts={}) as client:
        job = wait_job(client, submit(client, "mounted"))
        assert (
            job["error"]["code"] == "mount_missing" and "MSHUB_MOUNT_THING" in job["error"]["error"]
        )


def test_crash_during_job(client):
    job = wait_job(client, submit(client, "echo", {"crash": True}))
    assert job["error"]["code"] == "crashed"
    ps = client.get("/api/ps").json()["entries"][0]
    assert ps["state"] == "error" and "kapandı" in ps["error"]
    assert "log satırı" in client.get("/api/entries/echo/logs").text  # son loglar saklandı
    # sonraki iş öğeyi yeniden başlatır
    assert wait_job(client, submit(client, "echo"))["state"] == "done"


def test_queue_is_fifo_and_queued_job_cancellable(client):
    slow = submit(client, "echo", {"sleep": 0.3})
    wait_state(client, slow, "running")
    assert entry_states(client) == {"echo": "busy"}
    second = submit(client, "echo")
    third = submit(client, "echo")
    deleted = client.delete(f"/api/jobs/{second}").json()
    assert deleted["job"]["state"] == "cancelled"
    assert client.delete(f"/api/jobs/{slow}").status_code == 409
    assert wait_job(client, third)["state"] == "done"
    assert wait_job(client, slow)["state"] == "done"
    assert client.get(f"/api/jobs/{second}").json()["state"] == "cancelled"
    assert client.delete(f"/api/jobs/{third}").json()["deleted"] is True
    assert client.get(f"/api/jobs/{third}").status_code == 404


# ── GPU hakemi ───────────────────────────────────────────────────────────────


def test_lru_eviction(client):
    assert wait_job(client, submit(client, "big-a"))["state"] == "done"
    assert wait_job(client, submit(client, "big-b"))["state"] == "done"
    assert entry_states(client) == {"big-b": "ready"}
    ps = client.get("/api/ps").json()
    assert ps["vram_used_gb"] == 10 and ps["vram_budget_gb"] == 15


def test_vram_busy_then_wait(client):
    wait_job(client, submit(client, "echo"))  # echo CPU'dur, VRAM tutmaz
    first = client.post("/api/entries/big-a/start").json()
    assert first == {"state": "ready", "url": None}
    sup = client.app.state.sup
    sup.runtime["big-a"].state = "busy"  # big-a üzerinde iş sürüyor gibi
    job = wait_job(client, submit(client, "big-b"))
    assert job["error"]["code"] == "vram_busy"
    assert "big-a 10 GB (busy)" in job["error"]["error"] and "--wait" in job["error"]["hint"]

    waiting = submit(client, "big-b", wait=True)
    wait_state(client, waiting, "starting")
    time.sleep(0.1)
    assert "VRAM bekleniyor" in client.get(f"/api/jobs/{waiting}").json()["message"]
    sup.release("big-a")  # iş bitti → big-a boşta → tahliye edilebilir
    assert wait_job(client, waiting)["state"] == "done"
    assert entry_states(client) == {"big-b": "ready", "echo": "ready"}


def test_apps_evicted_only_with_evict(client, backend):
    started = client.post("/api/entries/gui/start", json={}).json()
    assert started == {"state": "ready", "url": "http://127.0.0.1:18188/ui"}
    spec = backend.runs[-1]
    assert spec.publish == {8188: 18188} and spec.gpu
    assert spec.mounts[0].volume and spec.mounts[0].source == "mshub-gui-venv"
    assert spec.labels["io.mshub.idle_timeout"] == "never"

    refused = client.post("/api/entries/big-a/start", json={})
    assert refused.status_code == 409 and refused.json()["code"] == "vram_busy"
    assert client.post("/api/entries/big-a/start", json={"evict": True}).json()["state"] == "ready"
    assert entry_states(client) == {"big-a": "ready"}


def _availability(client) -> dict[str, tuple[str, str | None]]:
    return {
        i["name"]: (i["availability"]["status"], i["availability"]["reason"])
        for i in client.get("/api/catalog").json()
    }


def test_availability_cold_catalog(client):
    a = _availability(client)
    assert a["echo"] == ("startable", "ilk çalıştırmada derlenir")
    assert a["weighted"] == ("blocked", "ağırlık yok → mshub info weighted")
    assert a["mounted"][0] == "startable"
    assert a["broken"] == ("blocked", "manifest geçersiz → mshub info broken")
    detail = client.get("/api/catalog/big-a").json()["availability"]
    assert detail == {"status": "startable", "reason": "ilk çalıştırmada derlenir"}


def test_availability_follows_the_arbiter(client):
    assert client.post("/api/entries/big-a/start", json={}).json()["state"] == "ready"
    a = _availability(client)
    assert a["big-a"] == ("ready", None)
    assert a["big-b"] == ("startable", "boştaki big-a durur; ilk çalıştırmada derlenir")

    client.app.state.sup.runtime["big-a"].state = "busy"
    a = _availability(client)
    assert a["big-a"] == ("ready", "iş yapıyor; yeni iş sıraya girer")
    assert a["big-b"] == ("blocked", "VRAM yok; tutan: big-a 10 GB")
    client.app.state.sup.release("big-a")

    assert client.post("/api/entries/gui/start", json={"evict": True}).json()["state"] == "ready"
    a = _availability(client)
    assert a["gui"] == ("ready", None)
    assert a["big-a"] == ("blocked", "VRAM yok; --evict gui uygulamasını durdurur")
    assert a["echo"][0] == "startable"  # CPU öğesi VRAM'e bakmaz


def test_availability_after_failed_start(client, workers):
    workers.unhealthy_polls["mshub-slow"] = 10**6
    assert client.post("/api/entries/slow/start", json={}).status_code == 409
    assert _availability(client)["slow"] == ("blocked", "son açılış başarısız → mshub logs slow")


def test_availability_missing_mount(make_client):
    with make_client(mounts={}) as client:
        assert _availability(client)["mounted"] == ("blocked", "host yolu tanımlı değil (.env)")


def test_availability_larger_than_budget(make_client):
    with make_client(vram_budget_gb=5) as client:
        assert _availability(client)["big-a"] == (
            "blocked",
            "VRAM bütçeden büyük (10 > 5 GB)",
        )


def test_entry_larger_than_budget(make_client):
    with make_client(vram_budget_gb=5) as client:
        response = client.post("/api/entries/big-a/start", json={})
        assert response.json()["code"] == "vram_busy"
        assert "bütçe yalnız 5 GB" in response.json()["error"]


# ── yaşam döngüsü ────────────────────────────────────────────────────────────


def test_start_timeout(client, workers, backend):
    workers.unhealthy_polls["mshub-slow"] = 10**6
    response = client.post("/api/entries/slow/start", json={})
    assert response.status_code == 409 and response.json()["code"] == "start_timeout"
    assert "mshub-slow" not in backend.containers  # VRAM'ı ve portu tutan hayalet kalmaz
    assert entry_states(client) == {"slow": "error"}


def test_loading_then_ready(client, workers):
    workers.unhealthy_polls["mshub-echo"] = 3
    assert client.post("/api/entries/echo/start", json={}).json()["state"] == "ready"
    assert workers.health_calls["mshub-echo"] == 4


def test_idle_reaping_and_keep(client, backend):
    sup = client.app.state.sup
    wait_job(client, submit(client, "echo", keep="never"))
    sup.runtime["echo"].last_used -= 10**6
    client.portal.call(sup.reap_once)
    assert entry_states(client) == {"echo": "ready"}  # --keep never

    wait_job(client, submit(client, "echo", keep="2s"))
    assert sup.runtime["echo"].idle_s == 2
    client.portal.call(sup.reap_once)
    assert entry_states(client) == {"echo": "ready"}  # süre dolmadı
    sup.runtime["echo"].last_used -= 3
    client.portal.call(sup.reap_once)
    assert entry_states(client) == {}
    assert "mshub-echo" not in backend.containers


def test_reaper_catches_dead_container(client, backend):
    client.post("/api/entries/echo/start", json={})
    backend.containers["mshub-echo"]["status"] = "exited"
    client.portal.call(client.app.state.sup.reap_once)
    assert entry_states(client) == {"echo": "error"}
    assert "log satırı" in client.get("/api/entries/echo/logs?tail=5").text


def test_stop(client, backend):
    client.post("/api/entries/echo/start", json={})
    assert client.post("/api/entries/echo/stop").json() == {"state": "built"}
    assert "mshub-echo" not in backend.containers
    client.post("/api/entries/echo/start", json={})
    client.app.state.sup.runtime["echo"].state = "busy"
    assert client.post("/api/entries/echo/stop").json()["code"] == "entry_busy"
    assert client.get("/api/entries/nope/logs").status_code == 404


def test_build_job_and_clean(client, backend):
    client.post("/api/entries/gui/start", json={})
    job_id = client.post("/api/entries/gui/build?clean=true").json()["job_id"]
    job = wait_job(client, job_id)
    assert job["kind"] == "build" and job["state"] == "done"
    assert backend.volumes == set() and "mshub-gui" not in backend.containers
    assert backend.builds == ["mshub-gui:0.1.0", "mshub-gui:0.1.0"]

    backend.fail_build.add("echo")
    failed = wait_job(client, client.post("/api/entries/echo/build").json()["job_id"])
    assert failed["error"]["code"] == "build_failed"
    assert "failed to solve" in failed["error"]["error"]


def test_adoption_after_restart(make_client, backend, workers):
    with make_client() as client:
        assert wait_job(client, submit(client, "echo", keep="45s"))["state"] == "done"
        client.post("/api/entries/big-a/start", json={})
    backend.containers["mshub-big-a"]["status"] = "exited"
    with make_client() as client:
        deadline = time.monotonic() + 5
        while entry_states(client).get("echo") != "ready" and time.monotonic() < deadline:
            time.sleep(0.01)
        assert entry_states(client) == {"echo": "ready", "big-a": "error"}
        assert client.app.state.sup.runtime["echo"].idle_s == 45
        assert "mshub-big-a" not in backend.containers
        # sahiplenilen öğe yeniden derlenmeden/başlatılmadan iş alır
        assert wait_job(client, submit(client, "echo"))["state"] == "done"
        assert len(backend.runs) == 2


def test_jobs_survive_restart_and_retention(make_client, tree):
    with make_client() as client:
        done = wait_job(client, submit(client, "echo"))
        slow = submit(client, "echo", {"sleep": 5})
        wait_state(client, slow, "running")
    with make_client() as client:
        assert client.get(f"/api/jobs/{done['id']}/result").status_code == 200
        lost = client.get(f"/api/jobs/{slow}").json()
        assert lost["state"] == "error" and lost["error"]["code"] == "hub_restarted"
        jobs = client.app.state.jobs
        jobs.jobs[done["id"]].finished_at -= 3601
        jobs.cleanup_once()
        assert client.get(f"/api/jobs/{done['id']}").status_code == 404
        assert not (tree / "jobs" / done["id"]).exists()
        assert (tree / "jobs" / slow).exists()


def test_follow_logs(client, backend):
    client.post("/api/entries/echo/start", json={})
    with client.stream("GET", "/api/entries/echo/logs?follow=true&tail=5") as r:
        assert r.status_code == 200
        assert "".join(r.iter_text()) == "mshub-echo log satırı\nyeni satir\n"
    # konteyner hatayla kaldırıldıysa saklanan son satırlar tek parça döner
    backend.containers["mshub-echo"]["status"] = "exited"
    client.portal.call(client.app.state.sup.reap_once)
    assert "log satırı" in client.get("/api/entries/echo/logs?follow=true").text
    client.post("/api/entries/echo/start", json={})
    client.post("/api/entries/echo/stop")
    assert client.get("/api/entries/gui/logs?follow=true").json()["code"] == "not_running"


def test_single_entry_state_does_not_list_all_images(client, backend, monkeypatch):
    # Docker Desktop'ta images.list ~300 ms; tek öğe için image_exists yeter (sıcak run yolu).
    def boom():
        raise AssertionError("tek öğe için bütün imajlar listelenmemeli")

    monkeypatch.setattr(backend, "images", boom)
    assert client.get("/api/catalog/echo").json()["state"] == "absent"
    backend.tags.add("mshub-echo:0.1.0")
    assert client.get("/api/catalog/echo").json()["state"] == "built"
    assert client.post("/api/entries/echo/stop").json() == {"state": "built"}
