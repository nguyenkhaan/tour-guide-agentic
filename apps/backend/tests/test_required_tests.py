import io
import unittest

from scripts.run_required_tests import RequiredTestRunner


class RequiredTestRunnerTests(unittest.TestCase):
    def run_case(self, method):
        class Case(unittest.TestCase):
            test_case = method

        return RequiredTestRunner(stream=io.StringIO()).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Case)
        )

    def test_passed_tests_succeed(self):
        self.assertTrue(self.run_case(lambda self: None).wasSuccessful())

    def test_skipped_tests_block_release(self):
        result = self.run_case(unittest.skip("missing dependency")(lambda self: None))
        self.assertFalse(result.wasSuccessful())

    def test_expected_failure_blocks_release(self):
        def failure(self):
            self.fail("required behaviour is broken")

        self.assertFalse(self.run_case(unittest.expectedFailure(failure)).wasSuccessful())

    def test_empty_suite_blocks_release(self):
        result = RequiredTestRunner(stream=io.StringIO()).run(unittest.TestSuite())
        self.assertFalse(result.wasSuccessful())

    def test_failure_blocks_release(self):
        def failure(self):
            self.fail("required behaviour is broken")

        self.assertFalse(self.run_case(failure).wasSuccessful())
