"""Service manager for dockerized AI services on gpu-host.
Health: same cheap TCP/HTTP probe as the Windows original.
Start/Stop: docker start/stop by container name (compose-managed containers)."""
from __future__ import annotations
import socket
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent


def is_port_open(host: str, port: int, timeout: float = 0.15) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def is_http_up(url: str, timeout: float = 3.0) -> bool:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status < 600
    except Exception:
        try:
            p = urlparse(url)
            return is_port_open(p.hostname or "127.0.0.1", p.port or 80)
        except Exception:
            return False


def service_ports(service: dict) -> list:
    urls = list(service.get("health_urls", []))
    if service.get("web_url"):
        urls.append(service["web_url"])
    ports = []
    for u in urls:
        try:
            p = urlparse(u)
            port = p.port or (443 if p.scheme == "https" else 80)
            if port not in ports:
                ports.append(port)
        except Exception:
            continue
    return ports


def check_running(service: dict) -> bool:
    """A listening socket on one of the service's own ports means it is up.
    Probes the dashboard host's loopback — dashboard runs on the host network."""
    for port in service_ports(service):
        if is_port_open("127.0.0.1", port):
            return True
    return False


def check_all(services, max_workers: int = 8) -> dict:
    def one(svc):
        return svc["id"], check_running(svc)

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        return dict(ex.map(one, services))


def _docker(*args) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=90)


def start_service(service: dict) -> dict:
    if check_running(service):
        return {"ok": True, "msg": "already running"}
    name = service.get("container")
    if not name:
        return {"ok": False, "msg": "no container configured for this service"}
    r = _docker("start", name)
    if r.returncode != 0:
        return {"ok": False, "msg": f"docker start failed: {(r.stderr or r.stdout).strip()[:200]}"}
    return {"ok": True, "msg": f"container {name} starting — watch its badge turn green"}


def stop_service(service: dict) -> dict:
    name = service.get("container")
    if not name:
        return {"ok": False, "msg": "no container configured for this service"}
    r = _docker("stop", name)
    stopped = r.returncode == 0
    if stopped:
        for _ in range(10):
            if not check_running(service):
                break
            time.sleep(0.5)
        stopped = not check_running(service)
    msg = (r.stdout or r.stderr).strip()[:200] or ("stopped" if stopped else "still running")
    return {"ok": stopped, "stopped": stopped, "msg": msg}
