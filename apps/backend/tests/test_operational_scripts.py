import subprocess
import sys
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


class OperationalScriptImportTests(unittest.TestCase):
    def test_scripts_can_start_from_backend_root(self) -> None:
        scripts = (
            "smoke_narration.py",
            "retrieve_knowledge.py",
            "prepare_corpus.py",
            "upload_corpus_qdrant.py",
        )

        for script in scripts:
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, f"scripts/{script}", "--help"],
                    cwd=BACKEND_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=30,
                )

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout)


if __name__ == "__main__":
    unittest.main()
