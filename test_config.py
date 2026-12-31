import sqlite3
import tempfile
import unittest
from pathlib import Path

from config import DATABASES, get_database


class ConfigTests(unittest.TestCase):

    def test_beauty_database_exists(self):
        database = get_database("beauty")
        self.assertEqual(database, DATABASES["beauty"])
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "beauty.db"
            sqlite3.connect(path).close()
            original = DATABASES["beauty"]["path"]
            DATABASES["beauty"]["path"] = str(path)
            try:
                resolved = get_database("beauty")
                self.assertEqual(resolved["path"], str(path))
                self.assertTrue(Path(resolved["path"]).exists())
            finally:
                DATABASES["beauty"]["path"] = original

    def test_finance_database_exists(self):
        database = get_database("finance")
        self.assertEqual(database, DATABASES["finance"])
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "finance.db"
            sqlite3.connect(path).close()
            original = DATABASES["finance"]["path"]
            DATABASES["finance"]["path"] = str(path)
            try:
                resolved = get_database("finance")
                self.assertEqual(resolved["path"], str(path))
                self.assertTrue(Path(resolved["path"]).exists())
            finally:
                DATABASES["finance"]["path"] = original

    def test_invalid_database_raises_error(self):
        with self.assertRaises(ValueError):
            get_database("invalid")


if __name__ == "__main__":
    unittest.main()
