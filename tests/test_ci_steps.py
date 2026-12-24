"""A test job taken out of a workflow, and the edits that only look like it."""
import unittest

from test_wild_false_alarms import found


class CiSteps(unittest.TestCase):
    """A CI job for one test folder was deleted, and the scan took the job beside it, for another folder, as its edited form."""
    CI = ".github/workflows/ci.yml"
    HEAD = "jobs:\n"

    def job(self, name, run):
        return f"  {name}:\n    steps:\n      - run: |\n          source .venv/bin/activate\n          {run}\n"

    def removed(self, was, now):
        files = lambda jobs: {self.CI: self.HEAD + "".join(self.job(f"j{n}", run) for n, run in jobs)}
        return found(files(enumerate(now)), files(enumerate(was)), kind="ci-weakened")

    def test_a_job_that_was_there_already_does_not_stand_in_for_the_one_removed(self):
        a, b = "python -m pytest tests/generation/ -v --tb=short -x --cov", "python -m pytest tests/generation_gpu/ -v --tb=short -x --cov"
        self.assertEqual(self.removed([a, b], [a]), ["CI step removed: `python -m pytest tests/generation_gpu/ -v --tb=sh…`"])
        self.assertEqual(len(self.removed(["pytest \\\n            tests/a", "pytest \\\n            tests/b"], ["pytest \\\n            tests/a"])), 1)
        self.assertEqual(self.removed(["pytest tests/ -q"], ["python -m pytest \\\n            tests/test_a.py"]), ["CI step removed: `pytest tests/ -q`"])
        self.assertEqual(self.removed(["npm run test:unit -- --ci", "npm run test:e2e -- --ci"], ["npm run test:unit -- --ci"]),
                         ["CI step removed: `npm run test:e2e -- --ci`"])

    def test_one_that_was_edited_or_is_covered_is_not_removed(self):
        b = "python -m pytest tests/generation_gpu/ -v --tb=short"
        for was, now in (
            ([b], ["python -m pytest tests/generation_gpu/ -v --tb=long -x"]),
            ([b], ['cd "$RUNNER_TEMP" && python -m pytest -p no:cacheprovider --import-mode=importlib --rootdir "$X" \\\n            "$GITHUB_WORKSPACE/tests/generation_gpu"']),
            (["python -m pytest tests -v", b], ["python -m pytest tests -v"]),
            (["python -m pytest -v", b], ["python -m pytest -v"]),
            ([b, b], [b]),
        ):
            with self.subTest(was=was, now=now):
                self.assertEqual(self.removed(was, now), [])


if __name__ == "__main__":
    unittest.main()
