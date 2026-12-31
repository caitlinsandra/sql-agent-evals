import unittest
from config import DATABASES, get_database


class ConfigTests(unittest.TestCase):

    def test_beauty_database_exists(self):
        database = get_database("beauty")
        self.assertEqual(database, DATABASES["beauty"])

    def test_finance_database_exists(self):
        database = get_database("finance")
        self.assertEqual(database, DATABASES["finance"])

    def test_invalid_database_raises_error(self):
        with self.assertRaises(ValueError):
            get_database("invalid")


if __name__ == "__main__":
    unittest.main()