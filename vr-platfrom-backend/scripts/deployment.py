"""Read-only preflight and explicit Compose actions. Never print secret values."""
import os
from pathlib import Path
import shutil
import socket
import secrets
import subprocess
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def validate_settings(settings):
    errors = []
    if settings.deployment_mode == "production":
        if len(settings.jwt_secret) < 32 or settings.jwt_secret in {
            "vr-platform-dev-secret", "replace_with_a_long_random_value"
        }:
            errors.append("JWT_SECRET must be a private random value of at least 32 characters")
        if not settings.db_password or settings.db_password in {"your_password", "change_me"}:
            errors.append("DB_PASSWORD must be configured")
        if settings.db_user == "root":
            errors.append("DB_USER must be a dedicated non-root account")
    return errors


def doctor(*, online=False):
    from app.config import settings
    errors = validate_settings(settings)
    print(f"Mode: {settings.deployment_mode}; conversion: {settings.conversion_mode}")
    print(f"Python: {sys.version_info.major}.{sys.version_info.minor}; free disk: {shutil.disk_usage(ROOT).free // (1024**3)} GiB")
    if sys.version_info < (3, 11):
        errors.append("Python >=3.11 required; release container uses 3.14")
    dump = settings.mysqldump_path or shutil.which("mysqldump") or shutil.which("mariadb-dump")
    if not dump:
        dump = next((p for p in (
            r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe",
            r"C:\Program Files\MySQL\MySQL Workbench 8.0\mysqldump.exe",
            r"C:\xampp\mysql\bin\mysqldump.exe", r"D:\xampp\mysql\bin\mysqldump.exe",
        ) if Path(p).is_file()), None)
    for label, path in (
        ("Blender", settings.blender_path),
        ("IfcConvert (required for IFC uploads)", settings.ifcconvert_path),
        ("mysqldump", dump),
    ):
        resolved = path and (Path(path).is_file() or shutil.which(path))
        print(f"{'OK' if resolved else 'WARN'}: {label}")
    if not Path(settings.planner_dist_dir, "index.html").is_file():
        errors.append("Planner build missing; run start.py setup --build-only")
    for folder in ("uploads", "models", "cache", "backups"):
        path = ROOT / folder
        parent = path if path.exists() else ROOT
        if not os.access(parent, os.W_OK):
            errors.append(f"{folder} is not writable")
    if online:
        import pymysql
        try:
            connection = pymysql.connect(
                host=settings.db_host, port=settings.db_port, user=settings.db_user,
                password=settings.db_password, database=settings.db_name, connect_timeout=5,
            )
            connection.close()
            print("OK: MySQL connection")
        except Exception:
            errors.append("MySQL connection failed (check address, database and credentials)")
    for name, url in (("Furniture", settings.furniture_service_url), ("AI layout", settings.ai_layout_service_url)):
        if not url:
            print(f"WARN: {name} disabled")
        elif urlparse(url).scheme not in {"http", "https"} or not urlparse(url).hostname:
            errors.append(f"{name} URL must be HTTP(S)")
        elif online:
            parsed = urlparse(url)
            try:
                with socket.create_connection((parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)), timeout=5):
                    print(f"OK: {name} TCP reachable (not an API/authorization test)")
            except OSError:
                print(f"WARN: {name} unreachable; campus routing may be required")
    for error in errors:
        print("ERROR:", error)
    return int(bool(errors))


def read_env(path):
    if not path.is_file():
        raise RuntimeError("Deployment config missing; copy deploy.env.example to deploy.env")
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep or not key.strip().replace("_", "").isalnum():
            raise RuntimeError("Invalid deployment config line (expected KEY=value)")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        result[key.strip()] = value
    return result


def deploy(action, env_path):
    if action == "init":
        template = (ROOT / "deploy.env.example").read_text(encoding="utf-8")
        for name in ("DB_PASSWORD", "MYSQL_ROOT_PASSWORD", "JWT_SECRET"):
            old = next(line for line in template.splitlines() if line.startswith(name + "="))
            template = template.replace(old, name + "=" + secrets.token_urlsafe(48))
        # Never overwrite an existing config or display generated secrets.
        with env_path.open("x", encoding="utf-8") as stream:
            stream.write(template)
        if os.name != "nt":
            env_path.chmod(0o600)
        print("Created deployment configuration with private random credentials; review network settings before starting")
        return 0
    values = read_env(env_path)
    # Match Compose interpolation precedence without exposing any secret values.
    values.update({key: os.environ[key] for key in values if key in os.environ})
    for name in ("DB_PASSWORD", "MYSQL_ROOT_PASSWORD", "JWT_SECRET"):
        if len(values.get(name, "")) < (32 if name == "JWT_SECRET" else 12) or values.get(name) in {
            "replace_with_a_long_random_value", "your_password", "change_me"
        }:
            raise RuntimeError(f"Configure a strong {name} in deployment config")
    if not values.get("DB_USER") or values["DB_USER"] == "root":
        raise RuntimeError("Configure a dedicated DB_USER")
    docker = shutil.which("docker")
    if not docker:
        raise RuntimeError("Docker Engine/Desktop with Compose v2 is required; docker was not found")
    command = [docker, "compose", "--env-file", str(env_path.resolve()), "-f", str(ROOT / "compose.yaml")]
    def run(*args):
        subprocess.run([*command, *args], cwd=ROOT, check=True)
    run("config", "--quiet")
    if action == "check":
        subprocess.run([docker, "info"], stdout=subprocess.DEVNULL, check=True)
        print("OK: deployment configuration and Docker daemon (image/runtime not yet verified)")
    elif action == "up":
        run("up", "-d", "--build", "--wait", "--wait-timeout", "240")
    elif action == "update":
        # Build before stopping old service; a failed build leaves it untouched.
        run("build", "app")
        run("stop", "app")
        # Do not replace services if the database backup fails.
        run("run", "--rm", "--no-deps", "app", "python", "start.py", "db", "backup")
        run("up", "-d", "--wait", "--wait-timeout", "240")
    elif action == "backup":
        run("exec", "-T", "app", "python", "start.py", "db", "backup")
    elif action == "stop":
        run("stop")
    elif action == "status":
        run("ps")
    else:
        run("logs", "--tail", "150", "-f", "app")
    return 0
