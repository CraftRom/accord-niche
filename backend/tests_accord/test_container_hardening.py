"""Жоден контейнер ACCORD (крім разового data-init, що лише робить chown) не отримує нових привілеїв."""
from pathlib import Path

import yaml

COMPOSE = Path(__file__).resolve().parents[2] / "deploy/docker-compose.domains.yml"


def _services():
    return yaml.safe_load(COMPOSE.read_text())["services"]


def test_long_running_services_have_no_new_privileges():
    missing = [name for name, svc in _services().items()
               if name != "data-init" and "no-new-privileges:true" not in (svc.get("security_opt") or [])]
    assert not missing, f"без no-new-privileges: {missing}"


def test_backend_image_runs_without_capabilities():
    services = _services()
    for name in ("api", "migrate", "bot", "scheduler", "maintenance"):
        assert services[name]["cap_drop"] == ["ALL"], name
        assert not services[name].get("cap_add"), name


def test_scheduler_and_bot_start_with_plain_up():
    """Журнал 14.12: scheduler із profiles: [workers] не оновлювався з 18.11 — звичайний `up -d --build` його не чіпав."""
    services = _services()
    for name in ("api", "bot", "scheduler", "maintenance"):
        assert not services[name].get("profiles"), name
