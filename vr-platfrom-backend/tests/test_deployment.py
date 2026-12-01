from types import SimpleNamespace
from pathlib import Path

import pytest

from scripts import deployment as d


def test_production_rejects_defaults():
    value = SimpleNamespace(deployment_mode="production", jwt_secret="vr-platform-dev-secret",
                            db_password="", db_user="root")
    assert len(d.validate_settings(value)) == 3
    value.deployment_mode = "development"
    assert d.validate_settings(value) == []


def test_init_creates_private_secrets_without_overwrite(tmp_path, capsys):
    config = tmp_path / "deploy.env"
    assert d.deploy("init", config) == 0
    values = d.read_env(config)
    for key in ("DB_PASSWORD", "MYSQL_ROOT_PASSWORD", "JWT_SECRET"):
        assert len(values[key]) >= 32
        assert values[key] not in capsys.readouterr().out
    before = config.read_bytes()
    with pytest.raises(FileExistsError):
        d.deploy("init", config)
    assert config.read_bytes() == before


def test_env_does_not_execute_or_expand(tmp_path):
    config = tmp_path / "deploy.env"
    config.write_text("# comment\nKEY='literal $VALUE'\n", encoding="utf-8")
    assert d.read_env(config) == {"KEY": "literal $VALUE"}
    config.write_text("INVALID", encoding="utf-8")
    with pytest.raises(RuntimeError):
        d.read_env(config)


@pytest.fixture
def config(tmp_path, monkeypatch):
    for key in ("DB_USER", "DB_PASSWORD", "JWT_SECRET", "MYSQL_ROOT_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    path = tmp_path / "deploy.env"
    path.write_text("DB_USER=smartlayout\nDB_PASSWORD=sample-password-123\n"
                    "MYSQL_ROOT_PASSWORD=sample-root-password-123\nJWT_SECRET=" + "x" * 48,
                    encoding="utf-8")
    return path


def test_missing_docker_is_actionable(config, monkeypatch):
    monkeypatch.setattr(d.shutil, "which", lambda _: None)
    with pytest.raises(RuntimeError, match="Docker"):
        d.deploy("check", config)


def test_update_order_and_no_volume_removal(config, monkeypatch):
    monkeypatch.setattr(d.shutil, "which", lambda _: "docker")
    calls = []
    monkeypatch.setattr(d.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    assert d.deploy("update", config) == 0
    actions = [cmd[6:] for cmd in calls]
    assert actions == [
        ["config", "--quiet"], ["build", "app"], ["stop", "app"],
        ["run", "--rm", "--no-deps", "app", "python", "start.py", "db", "backup"],
        ["up", "-d", "--wait", "--wait-timeout", "240"],
    ]
    assert all("down" not in cmd for cmd in calls)


def test_failed_backup_prevents_replacement(config, monkeypatch):
    import subprocess
    monkeypatch.setattr(d.shutil, "which", lambda _: "docker")
    calls = []
    def run(cmd, **kw):
        calls.append(cmd)
        if "backup" in cmd:
            raise subprocess.CalledProcessError(1, cmd)
    monkeypatch.setattr(d.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        d.deploy("update", config)
    assert all("up" not in cmd for cmd in calls)


def test_placeholder_fails_before_docker(tmp_path):
    config = tmp_path / "deploy.env"
    config.write_text("DB_PASSWORD=change_me", encoding="utf-8")
    with pytest.raises(RuntimeError, match="DB_PASSWORD"):
        d.deploy("check", config)
