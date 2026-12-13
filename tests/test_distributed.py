"""Pieces the Docker deployment relies on: liveness check, replica tag, compose and nginx files."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.api import main as api_main

ROOT = Path(__file__).resolve().parents[1]


def test_liveness_is_cheap_and_names_the_replica():
    c = TestClient(api_main.app)
    r = c.get("/health/live")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.headers["x-served-by"] == r.json()["instance"]


def test_every_response_is_tagged_with_its_replica():
    c = TestClient(api_main.app)
    assert c.get("/health").headers.get("x-served-by")


def test_compose_replicates_the_api_behind_the_load_balancer():
    compose = (ROOT / "docker-compose.yml").read_text()
    nginx = (ROOT / "deploy" / "nginx.conf").read_text()
    assert "replicas: ${API_REPLICAS:-3}" in compose
    assert '127.0.0.1:${PORT:-8000}:80' in compose          # only the load balancer is published, and only locally
    assert "server api:8000" in nginx and "proxy_next_upstream" in nginx
    assert "/health/live" in (ROOT / "Dockerfile").read_text()


def test_docker_net_picks_a_free_range():
    import ipaddress
    import importlib.util
    spec = importlib.util.spec_from_file_location("docker_net", ROOT / "scripts" / "docker_net.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    nets = lambda *s: [ipaddress.ip_network(x) for x in s]
    assert str(mod.pick(nets())) == "172.31.250.0/24"
    assert str(mod.pick(nets("172.16.0.0/12"))) == "10.213.200.0/24"
    free = mod.pick(nets("172.16.0.0/12", "10.0.0.0/8", "192.168.200.0/24"))
    assert str(free) == "192.168.201.0/24"
