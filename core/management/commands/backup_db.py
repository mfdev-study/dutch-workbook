import sqlite3
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Write a consistent SQLite snapshot (safe with WAL) and keep the newest N."

    def add_arguments(self, parser):
        parser.add_argument("directory")
        parser.add_argument("--keep", type=int, default=30)

    def handle(self, directory, keep, **options):
        folder = Path(directory)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"db-{datetime.now():%Y%m%d-%H%M%S}.sqlite3"
        source = sqlite3.connect(settings.DATABASES["default"]["NAME"])
        dest = sqlite3.connect(target)
        with dest:
            source.backup(dest)
        dest.close()
        source.close()
        for old in sorted(folder.glob("db-*.sqlite3"), reverse=True)[keep:]:
            old.unlink()
        self.stdout.write(str(target))
