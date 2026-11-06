import unittest
from scripts.setup_test_db import derive_test_database_url


class SetupTestDbTestCase(unittest.TestCase):
    def test_derive_test_database_url_pooler_mode(self) -> None:
        raw_url = "postgresql://postgres.myproject:mypassword@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
        test_url = derive_test_database_url(raw_url, "test_password_123")
        self.assertIn("app_test_role.myproject:test_password_123@", test_url)
        self.assertIn(":5432/postgres", test_url)

    def test_derive_test_database_url_standard_mode(self) -> None:
        raw_url = "postgresql://postgres:mypassword@localhost:5432/postgres"
        test_url = derive_test_database_url(raw_url, "test_password_123")
        self.assertIn("app_test_role:test_password_123@", test_url)
        self.assertIn(":5432/postgres", test_url)


if __name__ == "__main__":
    unittest.main()
