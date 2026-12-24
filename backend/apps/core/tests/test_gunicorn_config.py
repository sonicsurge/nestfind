from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
NODE_FETCH_IDLE_SECONDS = 4


def test_django_keeps_idle_connections_longer_than_the_web_server():
    """Otherwise a request that follows a short pause can hit a closed connection."""
    config = {}
    exec((BACKEND / "gunicorn.conf.py").read_text(), config)
    assert config["keepalive"] > NODE_FETCH_IDLE_SECONDS * 2


def test_every_server_starts_gunicorn_where_the_config_is():
    for template in ("deploy/systemd", "deploy/qemu/systemd"):
        unit = (BACKEND.parent / template / "nestfind-backend.service.template").read_text()
        folder = next(x for x in unit.splitlines() if x.startswith("WorkingDirectory="))
        assert folder.endswith("/backend")
        assert "--keep-alive" not in unit and "--config" not in unit
