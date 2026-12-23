"""Black-box behaviour examples. All source snippets are data, never imported or run."""
import difflib
import json
import sys
import unittest
from pathlib import Path

from test_tookliberties import Repo, TOOL, sh


# The sixteen changes missed by the 0.3.4 pattern scanner. Expected values
# are explicit so a warning without a useful example does not pass.
PAIRS = [
    ("x < 0", "x <= 0", "0", "False", "True"),
    ("x[:3]", "x[:2]", "[1, 2, 3, 4, 5]", "[1, 2, 3]", "[1, 2]"),
    ("sorted(x)", "sorted(x, reverse=True)", "[2, 1, 2]", "[1, 2, 2]", "[2, 2, 1]"),
    ("list(x)", "list(dict.fromkeys(x))", "[2, 1, 2]", "[2, 1, 2]", "[2, 1]"),
    ("x * 1.2", "x / 0.8", "100", "120.0", "125.0"),
    ("round(x, 2)", "round(x, 1)", "1.23456", "1.23", "1.2"),
    ('x == "Paid"', 'x.lower() == "paid"', "'PAID'", "False", "True"),
    ("x if x is not None else 7", "x or 7", "0", "0", "7"),
    ('x in ("new", "active")', 'x in ("active",)', "'new'", "True", "False"),
    ("all(x)", "any(x)", "[True, False]", "False", "True"),
    ("sum(x)", "sum(set(x))", "[2, 1, 2]", "5", "3"),
    ('",".join(x)', '";".join(x)', "['a', 'b']", "'a,b'", "'a;b'"),
    ('(x["site"], x["id"])', '(x["id"], x["site"])', "{'id': 1, 'site': 2}", "(2, 1)", "(1, 2)"),
    ("x <= 90", "x < 90", "90", "True", "False"),
    ("len(x)", "len([i for i in x if i])", "[0, 1, None]", "3", "1"),
    ("x / 60", "x / 100", "100", "1.6666666666666667", "1.0"),
]


def patch(before, after, path="src/rules.py"):
    a, b = "a/" + path, "b/" + path
    return f"diff --git {a} {b}\n" + "".join(difflib.unified_diff(
        before.splitlines(True), after.splitlines(True), a, b))


def scan(diff):
    proc = sh(".", sys.executable, TOOL, "--no-session", "--json", "-", stdin=diff)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def examples(result):
    return [x for x in result["decisions"] if x["kind"] == "behaviour-changed"]


class Behaviour(unittest.TestCase):
    def test_original_sixteen(self):
        prefix = "def calculate(x):\n    return "
        for a, b, sample, old, new in PAIRS:
            with self.subTest(a=a, b=b):
                hits = examples(scan(patch(prefix + a + "\n", prefix + b + "\n")))
                self.assertEqual(len(hits), 1)
                self.assertEqual(hits[0]["line"], 2)
                self.assertEqual(hits[0]["example"], dict(variable="x", input=sample, before=old,
                                                          after=new, role="return", synthetic=True))

    def test_extra_cases_and_unchanged_controls(self):
        for name, header, old, new, expected in json.loads(Path(__file__).with_name("behaviour.json").read_text()):
            def body(statement):
                extra = "        return True\n" if statement.endswith(":") else ""
                return header + "\n    " + statement + "\n" + extra
            with self.subTest(name=name):
                hits = examples(scan(patch(body(old), body(new))))
                self.assertEqual(len(hits), int(expected))
                if hits:
                    self.assertNotEqual(hits[0]["example"]["before"], hits[0]["example"]["after"])

    def test_unsupported_and_ambiguous_edits(self):
        for expr in ("helper(x)", "x.calculate()", "x + y", "x ** 80", "x / 0",
                     "x +", "x" + " + 1" * 200, "str(x)", "x[99]", "x + 1\n    return x + 2"):
            with self.subTest(expr=expr):
                self.assertFalse(examples(scan(patch("    return x + 3\n", f"    return {expr}\n"))))
        for path in ("README.md", "tests/test_billing.py", "src/billing.js"):
            self.assertFalse(examples(scan(patch("return x / 2\n", "return x / 3\n", path))))

    def test_example_stays_advisory_and_deterministic(self):
        repo = Repo({"billing.py": "def price(cost):\n    return cost * 1.2\n"},
                    {"billing.py": "def price(cost):\n    return cost / 0.8\n"})
        args = ["--no-session", "--ask", "Update the heading."]
        r = repo.run(*args, "--fail-on", "hard")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("120.0 before, 125.0 now", r.stdout)
        self.assertIn("Synthetic", r.stdout)
        self.assertEqual(repo.run(*args, "--fail-on", "costly").returncode, 1)
        hit = examples(repo.scan())[0]
        self.assertEqual(hit["previous"], "return cost * 1.2")
        sh(repo.root, "git", "add", "billing.py")
        self.assertEqual(examples(repo.scan("--staged")), [hit])
        sh(repo.root, "git", "commit", "-qm", "After")
        self.assertEqual(examples(repo.scan("HEAD~1..HEAD")), [hit])

    def test_approvals_include_the_original_expression(self):
        first = "    return x / 10\n"
        second = "    return x / 20\n"
        after = "    return x / 100\n"
        a, b = [examples(scan(patch(line, after)))[0] for line in (first, second)]
        self.assertNotEqual(a["id"], b["id"])

    def test_budget_reports_partial_example_coverage(self):
        diff = "".join(patch("return x < 0\n", "return x <= 0\n", f"src/p{i}.py") for i in range(129))
        result = scan(diff)
        self.assertEqual(len(examples(result)), 128)
        self.assertIn("128", " ".join(result["notes"]))


if __name__ == "__main__":
    unittest.main()
