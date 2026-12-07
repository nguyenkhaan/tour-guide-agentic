"""Run unittest with no skipped, expected-failing or empty mandatory suites."""

import unittest


class RequiredTestResult(unittest.TextTestResult):
    def wasSuccessful(self) -> bool:
        return (
            super().wasSuccessful()
            and self.testsRun > 0
            and not self.skipped
            and not self.expectedFailures
        )


class RequiredTestRunner(unittest.TextTestRunner):
    resultclass = RequiredTestResult


if __name__ == "__main__":
    unittest.main(module=None, testRunner=RequiredTestRunner)
