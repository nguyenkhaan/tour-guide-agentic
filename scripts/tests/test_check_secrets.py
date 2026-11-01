import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "check-secrets.sh"


class SecretScannerTestCase(unittest.TestCase):
    def run_scanner(self, files: dict[str, str]) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            for relative_path, content in files.items():
                path = root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")

            return subprocess.run(
                ["bash", str(SCRIPT), str(root)],
                capture_output=True,
                text=True,
                check=False,
            )

    def test_accepts_blank_example_environment_file(self) -> None:
        result = self.run_scanner(
            {".env.example": "API_KEY=\nDATABASE_URL=\n", "app.py": "print('safe')\n"}
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_rejects_environment_file(self) -> None:
        result = self.run_scanner({".env": ""})

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(".env", result.stdout)

    def test_rejects_credential_file(self) -> None:
        result = self.run_scanner({"credentials.json": "{}\n"})

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("credentials.json", result.stdout)

    def test_rejects_secret_literal_without_printing_it(self) -> None:
        secret = "1234567890abcdef"
        result = self.run_scanner({"config.py": f'API_KEY = "{secret}"\n'})

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("config.py", result.stdout)
        self.assertNotIn(secret, result.stdout + result.stderr)

    def test_rejects_generic_token_literal(self) -> None:
        secret = "1234567890abcdef"
        result = self.run_scanner({"config.py": f'GITHUB_TOKEN = "{secret}"\n'})

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("config.py", result.stdout)

    def test_rejects_secret_staged_before_safe_worktree_edit(self) -> None:
        secret = "1234567890abcdef"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            config_path = root / "config.py"
            config_path.write_text(f'API_KEY = "{secret}"\n', encoding="utf-8")
            subprocess.run(["git", "add", "config.py"], cwd=root, check=True)
            config_path.write_text("API_KEY = ''\n", encoding="utf-8")

            result = subprocess.run(
                ["bash", str(SCRIPT), str(root)],
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("config.py", result.stdout)
        self.assertNotIn(secret, result.stdout + result.stderr)

    def test_rejects_private_key_header(self) -> None:
        private_key_header = f'{"-" * 5}BEGIN PRIVATE KEY{"-" * 5}'
        result = self.run_scanner(
            {"fixture.txt": f"{private_key_header}\nnot-a-real-key\n"}
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fixture.txt", result.stdout)


if __name__ == "__main__":
    unittest.main()
