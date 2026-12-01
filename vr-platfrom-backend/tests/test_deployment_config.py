from sqlalchemy.engine import make_url

from app.config import Settings


def test_deployment_env_supports_proxy_backup_and_mysql_password_symbols(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "MYSQLDUMP_PATH='/opt/mysql/bin/mysqldump'\n"
        "NO_PROXY=127.0.0.1,campus.test\n",
        encoding="utf-8",
    )
    config = Settings(
        _env_file=env,
        db_user="user@example",
        db_password="a:/@?#%+b",
    )
    assert config.mysqldump_path == "/opt/mysql/bin/mysqldump"
    parsed = make_url(config.db_url)
    assert parsed.username == config.db_user
    assert parsed.password == config.db_password
