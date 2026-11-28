import sqlite3

from django.core.management import call_command


def test_backup_db_snapshots_and_keeps_newest(tmp_path, settings):
    db = tmp_path / "live.sqlite3"
    live = sqlite3.connect(db)
    live.execute("CREATE TABLE t (x)")
    live.execute("INSERT INTO t VALUES (1)")
    live.commit()
    settings.DATABASES = {"default": {"NAME": str(db)}}
    out = tmp_path / "backups"
    out.mkdir()
    for name in ["db-20260101-000000.sqlite3", "db-20260102-000000.sqlite3"]:
        (out / name).write_text("")

    call_command("backup_db", str(out), "--keep", "2")

    files = sorted(p.name for p in out.iterdir())
    assert len(files) == 2 and files[0] == "db-20260102-000000.sqlite3"
    snapshot = sqlite3.connect(out / files[1])
    assert snapshot.execute("SELECT x FROM t").fetchall() == [(1,)]
