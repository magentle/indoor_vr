"""Launcher routing and deployment safeguards without touching a live service."""

import io
import subprocess

import pytest

import start


class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.mark.parametrize(("inputs", "expected"), [
    ("bad\n1\n", ["serve"]),
    ("2\n", ["setup"]),
    ("5\nn\n", []),
    ("5\n", []),
    ("0\n", []),
])
def test_interactive_menu(monkeypatch, tmp_path, inputs, expected):
    monkeypatch.setattr(start.sys, "stdin", Terminal(inputs))
    monkeypatch.setattr(start, "VENV_PYTHON", tmp_path / "missing")
    calls = []
    monkeypatch.setattr(start, "serve", lambda: calls.append("serve") or 0)
    monkeypatch.setattr(start, "setup", lambda _skip, **_: calls.append("setup") or 0)
    assert start.main([]) == 0
    assert calls == expected


def test_noninteractive_default_and_explicit_serve(monkeypatch, tmp_path):
    monkeypatch.setattr(start.sys, "stdin", io.StringIO())
    monkeypatch.setattr(start, "VENV_PYTHON", tmp_path / "missing")
    monkeypatch.setattr(start, "serve", lambda: 23)
    assert start.main([]) == 23
    monkeypatch.setattr(start.sys, "stdin", Terminal())
    assert start.main(["serve"]) == 23


def test_explicit_menu_requires_terminal(monkeypatch):
    monkeypatch.setattr(start.sys, "stdin", io.StringIO())
    assert start.main(["menu"]) == 1


def test_local_venv_is_used_for_runtime_command(monkeypatch, tmp_path):
    python = tmp_path / "python"
    python.touch()
    monkeypatch.setattr(start, "VENV_PYTHON", python)
    monkeypatch.setattr(start, "VENV", tmp_path)
    calls = []
    monkeypatch.setattr(start, "run_step", lambda _label, command: calls.append(command))
    assert start.main(["db", "check"]) == 0
    assert calls == [[str(python), "start.py", "db", "check"]]


@pytest.fixture
def project(monkeypatch, tmp_path):
    monkeypatch.setattr(start, "ROOT", tmp_path)
    monkeypatch.setattr(start, "VENV", tmp_path / ".venv")
    monkeypatch.setattr(start, "VENV_PYTHON", tmp_path / ".venv" / "python")
    monkeypatch.setattr(start.shutil, "which", lambda name: name)
    (tmp_path / ".env").touch()
    dist = tmp_path / "planner" / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").touch()
    return tmp_path


@pytest.mark.parametrize("skip_build", [False, True])
def test_setup_verifies_before_build_and_starts_once(monkeypatch, project, skip_build):
    calls = []
    monkeypatch.setattr(start, "run_step", lambda _label, command, **_: calls.append(command))
    argv = ["setup", "--skip-planner-build"] if skip_build else ["setup"]
    assert start.main(argv) == 0
    assert [command[1:] for command in calls] == [
        ["start.py", "manifest", "check"],
        ["-m", "venv", str(project / ".venv")],
        ["-m", "pip", "install", "-r", "requirements.txt"],
        *([] if skip_build else [["ci"], ["run", "build"]]),
        ["-m", "compileall", "-q", "app", "blender", "celery_app", "scripts", "start.py"],
        ["start.py", "serve"],
    ]


def test_failed_manifest_check_stops_setup(monkeypatch, project):
    calls = []

    def reject(_label, command):
        calls.append(command)
        raise subprocess.CalledProcessError(7, command)

    monkeypatch.setattr(start, "run_step", reject)
    assert start.main(["setup"]) == 7
    assert [command[1:] for command in calls] == [["start.py", "manifest", "check"]]


def test_setup_skip_build_requires_existing_dist(monkeypatch, project, capsys):
    (project / "planner" / "dist" / "index.html").unlink()
    monkeypatch.setattr(start, "run_step", lambda *_args, **_kwargs: pytest.fail("unexpected step"))
    assert start.main(["setup", "--skip-planner-build"]) == 1
    assert "--skip-planner-build" in capsys.readouterr().err


def test_verify_bypasses_proxy_only_for_child(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "example.test")
    calls = []
    monkeypatch.setattr(start, "run_step", lambda _label, command, **kwargs: calls.append((command, kwargs)))
    assert start.verify("unity") == 0
    command, kwargs = calls[0]
    assert command[-1] == "scripts/verify_unity_protocol.py"
    assert {"example.test", "127.0.0.1", "localhost"} <= set(kwargs["env"]["NO_PROXY"].split(","))
    assert start.os.environ["NO_PROXY"] == "example.test"


def test_build_only_does_not_start_backend(monkeypatch, project):
    calls = []
    monkeypatch.setattr(start, "run_step", lambda _label, command, **_: calls.append(command))
    assert start.main(["setup", "--build-only"]) == 0
    assert calls[-1][1:4] == ["-m", "compileall", "-q"]
    assert all("serve" not in command for command in calls)
