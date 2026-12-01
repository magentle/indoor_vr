from scripts import migrate
import pytest


class Cursor:
    def __init__(self, applied, locked=True):
        self.applied, self.locked, self.query = applied, locked, ''
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def execute(self, query, args=None): self.query = query
    def fetchone(self):
        return (int(self.locked),) if 'GET_LOCK' in self.query else ('schema_migrations',)
    def fetchall(self): return [(v,) for v in self.applied]


def setup(monkeypatch, applied, locked=True):
    events = []
    cursor = Cursor(applied, locked)
    class Connection:
        def cursor(self): return cursor
        def close(self): events.append('close')
    monkeypatch.setattr(migrate, 'connect', Connection)
    monkeypatch.setattr(migrate, 'backup_database', lambda: events.append('backup'))
    monkeypatch.setattr(migrate, 'apply_migrations', lambda: events.append('migrate'))
    return events


def test_no_pending_does_not_backup(monkeypatch):
    events = setup(monkeypatch, [v for v, _ in migrate.MIGRATIONS])
    migrate.auto_migrate()
    assert events == ['close']


def test_backup_precedes_upgrade(monkeypatch):
    events = setup(monkeypatch, [])
    migrate.auto_migrate()
    assert events == ['backup', 'migrate', 'close']


def test_backup_failure_stops_upgrade(monkeypatch):
    events = setup(monkeypatch, [])
    def fail(): raise RuntimeError('backup unavailable')
    monkeypatch.setattr(migrate, 'backup_database', fail)
    with pytest.raises(RuntimeError): migrate.auto_migrate()
    assert events == ['close']


def test_lock_failure_stops_upgrade(monkeypatch):
    events = setup(monkeypatch, [], False)
    with pytest.raises(RuntimeError): migrate.auto_migrate()
    assert events == ['close']
