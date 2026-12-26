"""Verify SQLite backup and restore using new copies; never replace the source."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time


ROOT = Path(__file__).resolve().parents[1]


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)


def snapshot(connection):
    integrity = [row[0] for row in connection.execute('PRAGMA integrity_check')]
    if integrity != ['ok']:
        raise ValueError('SQLite integrity_check failed')
    if connection.execute('PRAGMA foreign_key_check').fetchone() is not None:
        raise ValueError('SQLite foreign_key_check failed')
    schema = list(connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_schema ORDER BY type, name"))
    tables = {}
    for name, in connection.execute("SELECT name FROM sqlite_schema WHERE type='table' ORDER BY name"):
        quoted = '"' + name.replace('"', '""') + '"'
        # Keep only digests in memory/output, never personal data or credentials.
        row_hashes = sorted(hashlib.sha256(repr(tuple(row)).encode('utf-8')).hexdigest()
                            for row in connection.execute('SELECT * FROM ' + quoted))
        tables[name] = {'rows': len(row_hashes),
                        'sha256': hashlib.sha256(''.join(row_hashes).encode('ascii')).hexdigest()}
    return {'schema_sha256': hashlib.sha256(repr(schema).encode('utf-8')).hexdigest(), 'tables': tables}


def drill(source, directory):
    if not source.is_file():
        raise ValueError('Source database does not exist; no empty database will be created')
    # The output directory must be new, so a rerun cannot overwrite prior evidence.
    directory.mkdir(parents=True, exist_ok=False)
    backup = directory / 'backup.sqlite3'
    restored = directory / 'restored.sqlite3'
    started = time.perf_counter()
    with closing(readonly(source)) as original, closing(sqlite3.connect(backup)) as destination:
        original.backup(destination)
    with closing(readonly(backup)) as saved:
        expected = snapshot(saved)
        with closing(sqlite3.connect(restored)) as recovered:
            saved.backup(recovered)
            actual = snapshot(recovered)
    if actual != expected:
        raise ValueError('Restored schema or row digests differ from the backup')
    result = {
        'status': 'PASS', 'scope': 'local SQLite copies; not a production failover',
        'executed_at': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': round(time.perf_counter() - started, 3),
        'source_open_mode': 'read-only', 'source_replaced': False,
        'integrity_check': 'ok', 'foreign_key_check': 'ok',
        'schema_and_row_digests_match': True, **actual,
    }
    (directory / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'db.sqlite3')
    args = parser.parse_args()
    directory = ROOT / 'release/backups' / ('drill-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    try:
        result = drill(args.source, directory)
    except (ValueError, OSError, sqlite3.Error) as error:
        raise SystemExit('Restore drill failed: ' + str(error))
    # Published evidence omits the full database path and all row contents.
    (ROOT / 'test/restore-drill.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print('PASS: local backup/restore; integrity, foreign keys, schema and row digests match.')
    print('Database copies are retained in the ignored release/backups directory.')
