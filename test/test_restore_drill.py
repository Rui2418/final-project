"""Recovery checks use temporary databases, independent of the demo database."""
from pathlib import Path
from contextlib import closing
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools.restore_drill import drill, snapshot


class RestoreDrillTests(TestCase):
    def test_R01_backup_restores_data_without_changing_source(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'source.sqlite3'
            with closing(sqlite3.connect(source)) as database:
                database.executescript('CREATE TABLE parent (id INTEGER PRIMARY KEY);'
                                       'CREATE TABLE child (value TEXT, owner INTEGER REFERENCES parent(id));'
                                       'INSERT INTO parent VALUES (1);'
                                       "INSERT INTO child VALUES ('private-evidence', 1);")
            original = source.read_bytes()
            result = drill(source, root / 'drill')
            self.assertEqual(result['status'], 'PASS')
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(result['tables']['child']['rows'], 1)
            self.assertNotIn('private-evidence', (root / 'drill/result.json').read_text())
            with closing(sqlite3.connect(root / 'drill/restored.sqlite3')) as restored:
                self.assertEqual(restored.execute('SELECT value FROM child').fetchone()[0], 'private-evidence')
                restored.execute("UPDATE child SET value='changed'")
                self.assertNotEqual(snapshot(restored)['tables'], result['tables'])

    def test_R02_missing_source_and_existing_output_are_rejected(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'missing.sqlite3'
            with self.assertRaises(ValueError):
                drill(source, root / 'output')
            self.assertFalse(source.exists())
            self.assertFalse((root / 'output').exists())
            with closing(sqlite3.connect(source)) as database:
                database.execute('CREATE TABLE example (id INTEGER)')
            (root / 'output').mkdir()
            marker = root / 'output/backup.sqlite3'
            marker.write_bytes(b'existing backup')
            with self.assertRaises(FileExistsError):
                drill(source, root / 'output')
            self.assertEqual(marker.read_bytes(), b'existing backup')

    def test_R03_broken_foreign_keys_fail_the_drill(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'broken.sqlite3'
            with closing(sqlite3.connect(source)) as database:
                database.executescript('CREATE TABLE parent (id INTEGER PRIMARY KEY);'
                                       'CREATE TABLE child (owner INTEGER REFERENCES parent(id));'
                                       'INSERT INTO child VALUES (99);')
            with self.assertRaisesRegex(ValueError, 'foreign_key_check'):
                drill(source, root / 'output')
            self.assertFalse((root / 'output/result.json').exists())
