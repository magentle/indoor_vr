"""Unified launcher for SmartLayout. Help and menu require only Python."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

# The menu dispatches the same commands as the non-interactive CLI.
MENU = (
    ("启动服务", ("serve",)),
    ("首次部署 / 更新并启动（安装依赖、构建网页）", ("setup",)),
    ("检查数据库结构", ("db", "check")),
    ("备份数据库", ("db", "backup")),
    ("迁移数据库（先备份；请先停止旧服务）", ("db", "migrate")),
    ("检查家具清单是否与模型一致", ("manifest", "check")),
    ("重建家具清单（覆盖 data/ 中的生成文件）", ("manifest", "rebuild")),
    ("验证 Web / VR 多人协作", ("verify", "collab")),
    ("验证 Unity 联机协议", ("verify", "unity")),
)


def parse_args(argv):
    parser = argparse.ArgumentParser(description="SmartLayout 服务与维护入口")
    commands = parser.add_subparsers(dest="command", title="命令")
    commands.add_parser("menu", help="打开交互菜单")
    commands.add_parser("serve", help="启动服务；仅对待执行迁移自动备份")
    doctor = commands.add_parser("doctor", help="检查环境、配置和工具；不修改数据库")
    doctor.add_argument("--online", action="store_true", help="额外检查数据库和上游网络")
    deploy_cmd = commands.add_parser("deploy", help="Docker Compose 部署与维护")
    deploy_cmd.add_argument("action", choices=("init", "check", "up", "update", "logs", "status", "stop", "backup"))
    deploy_cmd.add_argument("--env-file", default="deploy.env", help="容器部署配置文件")
    data = commands.add_parser("data", help="现有示例房间数据迁移（含私有账号哈希）")
    data.add_argument("action", choices=("export", "import"))
    data.add_argument("bundle")
    data.add_argument("--apply", action="store_true", help="实际导入；默认仅检查")
    deploy = commands.add_parser("setup", help="校验清单、安装依赖、构建网页并启动")
    deploy.add_argument("--skip-planner-build", action="store_true", help="复用已有网页构建")
    deploy.add_argument("--build-only", action="store_true", help="准备依赖和网页，不启动服务或迁移数据库")
    for name, help_text, actions in (
        ("db", "数据库维护", ("check", "backup", "migrate")),
        ("manifest", "示例家具清单", ("check", "rebuild")),
        ("verify", "运行隔离的联机测试", ("collab", "unity")),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("action", choices=actions)
    return parser.parse_args(argv)


def choose_command():
    if sys.stdin is None or not sys.stdin.isatty():
        raise RuntimeError("菜单需要交互终端；自动化请显式指定子命令，例如 serve。")
    print("\nSmartLayout 启动与维护")
    for number, (label, _) in enumerate(MENU, 1):
        print(f"  {number}. {label}")
    print("  0. 退出")
    while True:
        choice = input("请选择操作编号：").strip()
        if choice in ("", "0"):
            return None
        for number, (_, command) in enumerate(MENU, 1):
            if choice == str(number):
                if command in (("db", "migrate"), ("manifest", "rebuild")):
                    return command if input("继续？[y/N] ").strip().lower() == "y" else None
                return command
        print("无效编号，请重新选择。")


def run_step(label, command, *, cwd=ROOT, env=None):
    print(f"[SmartLayout] {label}", flush=True)
    subprocess.run(command, cwd=cwd, env=env, check=True)


def setup(skip_planner_build, *, build_only=False):
    if not (ROOT / ".env").is_file():
        raise RuntimeError("缺少 .env；请复制 .env.example 并填写本机配置后重试。")
    planner = ROOT / "planner"
    if skip_planner_build:
        if not (planner / "dist" / "index.html").is_file():
            raise RuntimeError("找不到现有 Planner 构建，请去掉 --skip-planner-build。")
        npm = None
    else:
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if npm is None:
            raise RuntimeError("找不到 npm，请安装 Node.js 后重试。")

    # Verify the checkout before rebuilding the deployed frontend or changing dependencies.
    run_step("校验示例家具清单", [sys.executable, "start.py", "manifest", "check"])
    if not VENV_PYTHON.is_file():
        run_step("创建 Python 虚拟环境", [sys.executable, "-m", "venv", str(VENV)])
    run_step("安装 Python 依赖", [str(VENV_PYTHON), "-m", "pip", "install", "-r", "requirements.txt"])
    if npm:
        run_step("安装 Planner 依赖", [npm, "ci"], cwd=planner)
        run_step("构建 Planner", [npm, "run", "build"], cwd=planner)
    run_step(
        "预编译 Python 后端",
        [str(VENV_PYTHON), "-m", "compileall", "-q", "app", "blender", "celery_app", "scripts", "start.py"],
    )
    if build_only:
        return 0
    # Do not run a separate migration: the FastAPI lifespan already owns it.
    run_step("启动服务（自动检查数据库迁移）", [str(VENV_PYTHON), "start.py", "serve"])
    return 0


def serve():
    import uvicorn

    from app.config import settings

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, log_level="info")
    return 0


def database(action):
    if action == "check":
        from scripts.check_schema import main

        return main()
    if action == "backup":
        from scripts.migrate import backup_database

        print(f"Backup created: {backup_database()}")
        return 0

    import asyncio

    from scripts.migrate import auto_migrate, ensure_tables_exist, verify_schema_after_migration

    asyncio.run(ensure_tables_exist())
    auto_migrate()
    return verify_schema_after_migration()


def verify(action):
    script = {
        "collab": "scripts/verify_collab_e2e.py",
        "unity": "scripts/verify_unity_protocol.py",
    }[action]
    # Both tests start a disposable loopback server. Proxying these requests
    # can turn a healthy local server into a misleading HTTP 502.
    env = os.environ.copy()
    previous = [value for key, value in env.items() if key.lower() == "no_proxy"]
    exclusions = ",".join([*filter(None, previous), "127.0.0.1", "localhost"])
    env["NO_PROXY"] = env["no_proxy"] = exclusions
    run_step(f"运行联机验证：{action}", [sys.executable, "-X", "utf8", script], env=env)
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        args = parse_args(argv)
        if args.command == "menu" or (args.command is None and sys.stdin and sys.stdin.isatty()):
            selected = choose_command()
            if selected is None:
                return 0
            argv = list(selected)
            args = parse_args(argv)
        command = args.command or "serve"
        if command == "deploy":
            from scripts.deployment import deploy
            return deploy(args.action, ROOT / args.env_file)
        if command == "setup":
            return setup(args.skip_planner_build, build_only=args.build_only)
        if command == "manifest":
            from scripts.build_demo_furniture_manifest import main as manifest

            return manifest(["--check"] if args.action == "check" else [])

        # Bare python can launch an existing project venv without manual activation.
        if VENV_PYTHON.is_file() and Path(sys.prefix).resolve() != VENV.resolve():
            run_step("使用项目虚拟环境", [str(VENV_PYTHON), "start.py", *(argv or ["serve"])])
            return 0
        if command == "serve":
            return serve()
        if command == "doctor":
            from scripts.deployment import doctor
            return doctor(online=args.online)
        if command == "data":
            run_step("示例房间数据迁移", [sys.executable, "scripts/data_transfer.py", args.action,
                     args.bundle, *(["--apply"] if args.apply else [])])
            return 0
        if command == "db":
            return database(args.action)
        return verify(args.action)
    except subprocess.CalledProcessError as exc:
        print(f"[SmartLayout] 操作失败（退出码 {exc.returncode}）。", file=sys.stderr)
        return exc.returncode
    except (OSError, RuntimeError, ImportError) as exc:
        print(f"[SmartLayout] {exc}", file=sys.stderr)
        if isinstance(exc, ImportError):
            print("请先运行 python start.py setup 安装依赖。", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n[SmartLayout] 操作已中断。", file=sys.stderr)
        return 130
    except EOFError:
        return 0


if __name__ == "__main__":
    os.chdir(ROOT)
    raise SystemExit(main())
