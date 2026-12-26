"""Create a consistent, timestamped SQLite backup without overwriting existing files."""
from datetime import datetime
from contextlib import closing
import os
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]

if __name__ == '__main__':
    source = Path(os.environ.get('DJANGO_DB_PATH', str(ROOT / 'db.sqlite3'))).resolve()
    if not source.is_file():
        raise SystemExit('数据库不存在，请先迁移；不会自动创建空数据库。')
    directory = ROOT / 'release/backups'
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.sqlite3')
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as database:
        with closing(sqlite3.connect(target)) as destination:
            database.backup(destination)
            result = destination.execute('PRAGMA integrity_check').fetchone()[0]
    if result != 'ok':
        raise SystemExit('备份完整性检查失败：' + result)
    print('备份已生成并通过SQLite完整性检查：' + str(target))
