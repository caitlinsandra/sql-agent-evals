"""Rebuild beauty.db into a temporary file and compare it with the original.

This check needs the Sephora CSV files. It never writes beauty.db or finance.db.
It is excluded from Jenkins `unittest discover` because that command only
collects test*.py files.
"""

import hashlib
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ORIGINAL_DB = PROJECT_ROOT / "beauty.db"
IMPORTER = PROJECT_ROOT / "import_beauty.py"
SOURCE_FILES = (
    "product_info.csv",
    "reviews_0-250.csv",
    "reviews_1250-end.csv",
    "reviews_750-1250.csv",
    "reviews_250-500.csv",
    "reviews_500-750.csv",
)


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _readonly(path):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _schema(conn):
    return list(
        conn.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master "
            "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
        )
    )


def _table_info(conn, table):
    return list(conn.execute(f"PRAGMA table_info({table})"))


def _index_list(conn, table):
    return list(conn.execute(f"PRAGMA index_list({table})"))


class ImportBeautyValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        missing = [name for name in SOURCE_FILES if not (PROJECT_ROOT / name).exists()]
        if missing:
            raise unittest.SkipTest("Missing source files: " + ", ".join(missing))
        if not ORIGINAL_DB.exists():
            raise unittest.SkipTest("beauty.db is required for comparison")

        cls.before = {
            "beauty": (_sha256(ORIGINAL_DB), ORIGINAL_DB.stat().st_mtime),
            "finance": (
                _sha256(PROJECT_ROOT / "finance.db"),
                (PROJECT_ROOT / "finance.db").stat().st_mtime,
            ),
        }
        cls.tmpdir = tempfile.mkdtemp(prefix="import-beauty-")
        for name in SOURCE_FILES:
            os.symlink(PROJECT_ROOT / name, Path(cls.tmpdir) / name)

        result = subprocess.run(
            [sys.executable, str(IMPORTER)],
            cwd=cls.tmpdir,
            check=False,
            capture_output=True,
            text=True,
        )
        cls.import_stdout = result.stdout
        cls.import_stderr = result.stderr
        cls.import_returncode = result.returncode
        cls.recreated = Path(cls.tmpdir) / "beauty.db"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def test_importer_succeeds_without_touching_original_databases(self):
        self.assertEqual(self.import_returncode, 0, self.import_stderr)
        self.assertTrue(self.recreated.exists())
        after = {
            "beauty": (_sha256(ORIGINAL_DB), ORIGINAL_DB.stat().st_mtime),
            "finance": (
                _sha256(PROJECT_ROOT / "finance.db"),
                (PROJECT_ROOT / "finance.db").stat().st_mtime,
            ),
        }
        self.assertEqual(self.before, after)

    def test_recreated_schema_matches_original(self):
        original = _readonly(ORIGINAL_DB)
        recreated = _readonly(self.recreated)
        try:
            self.assertEqual(_schema(recreated), _schema(original))
            for table in ("product_info", "reviews"):
                self.assertEqual(_table_info(recreated, table), _table_info(original, table))
                self.assertEqual(_index_list(recreated, table), _index_list(original, table))
                self.assertEqual(
                    list(recreated.execute(f"PRAGMA foreign_key_list({table})")),
                    list(original.execute(f"PRAGMA foreign_key_list({table})")),
                )
        finally:
            original.close()
            recreated.close()

    def test_recreated_counts_and_contents_match_original(self):
        original = _readonly(ORIGINAL_DB)
        recreated = _readonly(self.recreated)
        try:
            for table in ("product_info", "reviews"):
                original_count = original.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                recreated_count = recreated.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                self.assertEqual(recreated_count, original_count, table)

            original_products = original.execute(
                "SELECT * FROM product_info ORDER BY rowid"
            ).fetchall()
            recreated_products = recreated.execute(
                "SELECT * FROM product_info ORDER BY rowid"
            ).fetchall()
            self.assertEqual(recreated_products, original_products)

            original_reviews = original.execute(
                "SELECT * FROM reviews ORDER BY rowid"
            )
            recreated_reviews = recreated.execute(
                "SELECT * FROM reviews ORDER BY rowid"
            )
            compared = 0
            while True:
                left = original_reviews.fetchmany(5000)
                right = recreated_reviews.fetchmany(5000)
                self.assertEqual(right, left)
                compared += len(left)
                if not left:
                    break
            self.assertEqual(compared, 1094411)

            self.assertEqual(
                recreated.execute(
                    "SELECT COUNT(DISTINCT brand_name) FROM product_info"
                ).fetchone()[0],
                original.execute(
                    "SELECT COUNT(DISTINCT brand_name) FROM product_info"
                ).fetchone()[0],
            )
            self.assertEqual(
                recreated.execute(
                    "SELECT product_id, author_id, rating FROM reviews WHERE rowid IN (1, 602131, 1094411) ORDER BY rowid"
                ).fetchall(),
                original.execute(
                    "SELECT product_id, author_id, rating FROM reviews WHERE rowid IN (1, 602131, 1094411) ORDER BY rowid"
                ).fetchall(),
            )
        finally:
            original.close()
            recreated.close()


if __name__ == "__main__":
    unittest.main()
