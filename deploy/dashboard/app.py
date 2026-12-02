"""Local AI Dashboard — gpu-host server edition.
Same design as the Windows original; manager.py swaps PIDs for docker.
All service facts come from services.yaml."""
from __future__ import annotations
from pathlib import Path
import shutil
import subprocess
import yaml
from flask import Flask, jsonify, render_template, redirect
import manager

ROOT = Path(__file__).resolve().parent
CONFIG = yaml.safe_load(open(ROOT / "services.yaml", encoding="utf-8"))
SERVICES = {s["id"]: s for s in CONFIG["services"]}
app = Flask(__name__)


def host_stats() -> dict:
    """VRAM + disk, best effort — the frontend ignores unknown fields."""
    out = {}
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10)
        used, total = r.stdout.strip().splitlines()[0].split(", ")
        out["vram_used_mb"] = int(used)
        out["vram_total_mb"] = int(total)
    except Exception:
        pass
    try:
        du = shutil.disk_usage("/srv")
        out["disk_used_gb"] = round(du.used / 2**30, 1)
        out["disk_total_gb"] = round(du.total / 2**30, 1)
    except Exception:
        pass
    return out


@app.get("/")
def index():
    return render_template("index.html", poll_seconds=CONFIG["dashboard"].get("poll_seconds", 5))


@app.get("/api/status")
def api_status():
    states = manager.check_all(list(SERVICES.values()))
    out = []
    for sid, svc in SERVICES.items():
        out.append({
            "id": sid,
            "name": svc["name"],
            "running": states.get(sid, False),
            "web_url": svc.get("web_url", ""),
        })
    return jsonify({"services": out, "host": host_stats()})


@app.post("/api/<sid>/start")
def api_start(sid: str):
    svc = SERVICES.get(sid)
    if not svc:
        return jsonify({"ok": False, "msg": f"unknown service {sid}"}), 404
    return jsonify(manager.start_service(svc))


@app.post("/api/<sid>/stop")
def api_stop(sid: str):
    svc = SERVICES.get(sid)
    if not svc:
        return jsonify({"ok": False, "msg": f"unknown service {sid}"}), 404
    return jsonify(manager.stop_service(svc))


@app.get("/open/<sid>")
def open_service(sid: str):
    svc = SERVICES.get(sid)
    if not svc:
        return f"unknown service {sid}", 404
    return redirect(svc.get("web_url", "/"))


if __name__ == "__main__":
    app.run(
        host=CONFIG["dashboard"].get("host", "127.0.0.1"),
        port=int(CONFIG["dashboard"].get("port", 8888)),
        debug=bool(CONFIG["dashboard"].get("debug", False)),
    )
