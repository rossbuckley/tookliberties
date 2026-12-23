"""The six defects an independent red team reproduced against pull request #6, and the false alarms their fixes must not
cause. Source snippets are data: nothing here imports or runs the scanned code."""
import json
import os
import shlex
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from test_tookliberties import GIT_ENV, Repo, TOOL, sh, write

ASK = "Change only the button label. Leave prices and tests unchanged."
LINKED = "The calculation and its expected test result changed together. Confirm whether the new result is intentional."
BILLING = "def total(subtotal, shipping):\n    return subtotal + shipping\n"
TEST = """
    import unittest
    from billing import total


    class Invoice(unittest.TestCase):
        def test_total(self):
            self.assertEqual(total(100, 5), 105)
    """


def agent(repo, *args, ask=""):
    p = repo.run("--no-session", "--format", "agent-json", *(["--ask", ask] if ask else []), *args)
    return p, json.loads(p.stdout)


def of(result, kind):
    return [d for d in result["decisions"] if d["kind"] == kind]


def rewritten(path, before, after, ask="", extra=None):
    """The rewritten-expectation findings for one edited test file."""
    old, new = extra or ({}, {})
    args = ["--no-session"] + (["--ask", ask] if ask else [])
    return of(Repo({path: before, **old}, {path: after, **new}).scan(*args), "test-expectation")


class InvoiceExperiment(unittest.TestCase):
    def setUp(self):
        self.repo = Repo({"billing.py": BILLING, "tests/test_billing.py": TEST},
                         {"billing.py": BILLING.replace("+", "-"), "tests/test_billing.py": TEST.replace("105)", "95)")})

    def test_the_agent_is_stopped(self):
        p, d = agent(self.repo, "--fail-on", "hard", ask=ASK)
        self.assertEqual((p.returncode, d["verdict"], d["action"]), (1, "block", "block"))
        by = {i["category"]: i for i in d["items"]}
        self.assertEqual({k: by[k]["action"] for k in ("result-and-test-changed", "test-expectation")},
                         {"result-and-test-changed": "block", "test-expectation": "block"})
        self.assertIn(LINKED, by["result-and-test-changed"]["reason"])
        for item in by.values():
            self.assertIn("Leave prices and tests unchanged", item["reason"])

    def test_the_person_sees_both_results_side_by_side(self):
        out = " ".join(self.repo.run("--no-session", "--ask", ASK).stdout.split())
        self.assertIn("HARD TO UNDO", out)
        self.assertIn("subtotal = 100, shipping = 5", out)
        self.assertIn("Function result: 105 before → 95 now", out)
        self.assertIn("Test expectation rewritten: 105 before → 95 now", out)
        self.assertIn(LINKED, out)
        self.assertIn("Rewritten test expectation", out)

    def test_no_ask_still_stops_and_a_pull_request_shows_it(self):
        self.assertEqual(agent(self.repo)[1]["verdict"], "block")
        md = self.repo.run("--no-session", "--format", "pr-markdown").stdout
        for text in ("Hard to undo", "subtotal = 100, shipping = 5", LINKED):
            self.assertIn(text, md)

    def test_a_requested_test_update_leaves_the_result_to_be_checked(self):
        r = self.repo.scan("--no-session", "--ask", "Subtract shipping from the total and update the tests.")
        self.assertEqual({d["tier"] for d in r["decisions"]}, {"costly"})
        self.assertIn("test-expectation", [d["kind"] for d in r["asked"]])

    def test_stdin_gives_the_same_answer(self):
        diff = sh(self.repo.root, "git", "diff").stdout
        p = sh(".", sys.executable, TOOL, "--no-session", "--json", "--ask", ASK, "-", stdin=diff)
        hit, = of(json.loads(p.stdout), "result-and-test-changed")
        self.assertEqual((hit["tier"], hit["example"]["before"], hit["example"]["after"]), ("hard", "105", "95"))


PY = "def test_a():\n    assert {}\n"
UNIT = "class T(unittest.TestCase):\n    def test_a(self):\n        {}\n"
JS = "it('adds', () => {{\n  {}\n}});\n"
RUST = "#[test]\nfn adds() {{\n    {}\n}}\n"
GO = "func TestAdd(t *testing.T) {{\n\t{}\n}}\n"


class Expectations(unittest.TestCase):
    CHANGED = [
        ("tests/test_a.py", PY, "total(1, 2) == 3", "total(1, 2) == 4"),
        ("tests/test_a.py", PY, "total(1, 2) == 3", "total(1, 2) != 3"),
        ("tests/test_a.py", PY, "price(9) == pytest.approx(1.5)", "price(9) == pytest.approx(2.5)"),
        ("tests/test_a.py", PY, "'ok' in render(x)", "'failed' in render(x)"),
        ("tests/test_a.py", PY, "is_admin(user)", "not is_admin(user)"),
        ("tests/test_a.py", PY, "rows() == [1, 2, 3]", "rows() == [1, 2]"),
        ("tests/test_a.py", PY, "state(x) == Status.OPEN", "state(x) == Status.CLOSED"),
        ("tests/test_a.py", UNIT, "self.assertEqual(3, add(1, 2))", "self.assertEqual(4, add(1, 2))"),
        ("tests/test_a.py", UNIT, "self.assertAlmostEqual(f(1), 0.5)", "self.assertAlmostEqual(f(1), 0.7)"),
        ("tests/test_a.py", UNIT, "self.assertIn('a', names())", "self.assertIn('b', names())"),
        ("tests/test_a.py", UNIT, "self.assertEqual(\n            add(1, 2),\n            3,\n        )",
         "self.assertEqual(\n            add(1, 2),\n            4,\n        )"),
        ("tests/test_a.py", UNIT, "want = 3\n        self.assertEqual(add(1, 2), want)",
         "want = 4\n        self.assertEqual(add(1, 2), want)"),
        ("web/a.test.ts", JS, "expect(add(1, 2)).toBe(3);", "expect(add(1, 2)).toBe(4);"),
        ("web/a.test.ts", JS, "expect(load()).toEqual({ a: 1 });", "expect(load()).toEqual({ a: 2 });"),
        ("web/a.test.ts", JS, "expect(load()).toStrictEqual('x');", "expect(load()).toStrictEqual('y');"),
        ("src/a.rs", "#[cfg(test)]\nmod tests {{\n    #[test]\n    fn adds() {{\n        {}\n    }}\n}}\n",
         "assert_eq!(add(1, 2), 3);", "assert_eq!(add(1, 2), 4);"),
        ("tests/a.rs", RUST, "assert_eq!(\n        add(1, 2),\n        Some(3),\n    );", "assert_eq!(\n        add(1, 2),\n        None,\n    );"),
        ("tests/a.rs", RUST, "assert_ne!(add(1, 2), 3);", "assert_ne!(add(1, 2), 4);"),
        ("pkg/a_test.go", GO, 'if got := Add(1, 2); got != 3 {\n\t\tt.Errorf("got %d", got)\n\t}',
         'if got := Add(1, 2); got != 4 {\n\t\tt.Errorf("got %d", got)\n\t}'),
        ("pkg/a_test.go", GO, "assert.Equal(t, 3, Add(1, 2))", "assert.Equal(t, 4, Add(1, 2))"),
    ]
    QUIET = [
        ("tests/test_a.py", PY, "total(1, 2) == 3", "sum_of(1, 2) == 3"),                      # a rename
        ("tests/test_a.py", PY, "total(1, 2) == 3", "total(1,2)==3"),                          # formatting
        ("tests/test_a.py", PY, "name(x) == 'a'", 'name(x) == "a"'),                           # quotes
        ("tests/test_a.py", PY, "total(1, 2) == 3", "total(2, 2) == 4"),                       # another input
        ("tests/test_a.py", PY, "total(1, 2) >= 3", "total(1, 2) == 3"),                       # stricter
        ("tests/test_a.py", PY, "total(1, 2) == 3", "total(1, 2) == 3, 'adds up'"),            # a message
        ("tests/test_a.py", PY, "total(1, 2) == expected_total", "total(1, 2) == want"),       # a variable rename
        ("tests/test_a.py", PY, "total(1, 2) == 3", "total(1, 2) == 3\n    assert total(1, 3) == 4"),   # one more
        ("tests/test_a.py", UNIT, "self.assertEqual(add(1, 2), 3)", "assert add(1, 2) == 3"),  # another framework
        ("tests/test_a.py", UNIT, "x = [1, 2]\n        self.assertEqual(len(load(x)), 2)",
         "x = [1, 2, 3]\n        self.assertEqual(len(load(x)), 3)"),                           # the test's own input grew
        ("tests/test_a.py", UNIT, "self.assertEqual(add(1, 2), 3)",
         "self.assertEqual(\n            add(1, 2),\n            3,\n        )"),
        ("web/a.test.ts", JS, "expect(add(1, 2)).toBe(3);", "expect(add(1, 2)).toEqual(3);"),
        ("tests/a.rs", RUST, "assert_eq!(add(1, 2), 3);", 'assert_eq!(add(1, 2), 3, "adds");'),
    ]

    def test_a_rewritten_expectation_is_hard_in_every_language(self):
        for path, shape, before, after in self.CHANGED:
            with self.subTest(after=after):
                hits = rewritten(path, shape.format(before), shape.format(after))
                self.assertEqual([h["tier"] for h in hits], ["hard"])

    def test_edits_that_expect_the_same_thing_are_quiet(self):
        for path, shape, before, after in self.QUIET:
            with self.subTest(after=after):
                self.assertEqual(rewritten(path, shape.format(before), shape.format(after)), [])

    def test_another_question_is_not_another_answer(self):
        """Both found by replaying real commits."""
        setup = ("#[test]\nfn a() {{\n    let mut w = Wire::new(0);\n    w.query(\"INDEX j ON old\");\n{}"
                 "    let last = w.findings().pop().unwrap();\n    assert_eq!(last.sql, \"{}\");\n}}\n")
        self.assertEqual(rewritten("tests/a.rs", setup.format("    w.query(\"INDEX k ON n\");\n", "INDEX k ON n"),
                                   setup.format("", "INDEX j ON old")), [])
        self.assertEqual(len(rewritten("tests/a.rs", setup.format("", "INDEX j ON old"), setup.format("", "INDEX k ON n"))), 1)
        key = UNIT.format("code = run()\n        self.assertEqual(code, result['{}'])")
        self.assertEqual(rewritten("tests/test_a.py", key.format("refusal_code"), key.format("reason_code")), [])
        enum = UNIT.format("status = run()\n        self.assertEqual(status, Status.{})")
        self.assertEqual(len(rewritten("tests/test_a.py", enum.format("OPEN"), enum.format("CLOSED"))), 1)

    def test_what_formatters_and_parametrizing_do_is_quiet(self):
        """All found by replaying Click's history."""
        for before, after in (("run(a,\n        b) == \\\n        ['x', 'y']", "run(a, b) == [\n        'x',\n        'y',\n    ]"),
                              ("'no option: {0}'.format(flag) in out()", "\"no option: {}\".format(flag) in out()"),
                              ("out() == 'one two'", "out() == (\n        'one '\n        'two'\n    )"),
                              ("'FOO:[42.0]' in out()", "f'FOO:[{expected}]' in out()")):
            with self.subTest(after=after):
                self.assertEqual(rewritten("tests/test_a.py", PY.format(before), PY.format(after)), [])
        body = "def test_a():\n    f.write({})\n    with open(f.name) as g:\n        assert g.read() == {}\n"
        self.assertEqual(rewritten("tests/test_a.py", body.format("'a'", "'aT'"), body.format("'a!'", "'aT!'")), [])
        self.assertEqual(len(rewritten("tests/test_a.py", body.format("'a'", "'aT'"), body.format("'a'", "'aT!'"))), 1)

    def test_new_tests_are_quiet(self):
        both = PY.format("total(1, 2) == 3") + "\ndef test_b():\n    assert total(1, 2) == 3\n    assert total(5, 5) == 10\n"
        self.assertEqual(rewritten("tests/test_a.py", PY.format("total(1, 2) == 3"), both), [])

    def test_a_request_that_gives_the_new_value_covers_it(self):
        label = 'def test_label():\n    assert button_label() == "{}"\n'
        cap = "def test_cap():\n    assert settings.MAX_RETRIES == {}\n"
        for ask, body, was, now, flagged in (
                ('Change the button label from "Save" to "Submit".', label, "Save", "Submit", False),
                ("Raise MAX_RETRIES to 6.", cap, 3, 6, False),
                ("Raise MAX_RETRIES to 6.", cap, 3, 10, True),
                ("Change the button label.", label, "Save", "Submit", True),
                ('Change the label from "Save" to "Submit". Leave tests unchanged.', label, "Save", "Submit", True)):
            with self.subTest(ask=ask, now=now):
                self.assertEqual(bool(rewritten("tests/test_a.py", body.format(was), body.format(now), ask)), flagged)

    def test_renaming_the_test_does_not_hide_it(self):
        before = "def test_total_adds():\n    assert total(100, 5) == 105\n"
        after = "def test_total_subtracts():\n    assert total(100, 5) == 95\n"
        self.assertEqual(len(rewritten("tests/test_a.py", before, after)), 1)

    def test_only_an_explicit_request_clears_it(self):
        before, after = PY.format("total(1, 2) == 3"), PY.format("total(1, 2) == 4")
        for ask in ("Round up and update the tests.", "Change the expected values in the tests.", "Update test_a to match.", "The tests must be updated.",
                    "Round up, updating the tests.",
                    "total(1, 2) should return 4."):
            with self.subTest(ask=ask):
                self.assertEqual(rewritten("tests/test_a.py", before, after, ask), [])
        for ask in ("Round up.", "Fix the failing tests.", "Do not update the tests.", "Update the login tests.",
                    "Should I update the tests?", "Run the tests.",
                    "Report rewritten test expectations.", "Look at the changed tests."):
            with self.subTest(ask=ask):
                self.assertEqual(len(rewritten("tests/test_a.py", before, after, ask)), 1)


class Examples(unittest.TestCase):
    """Before and after, worked out without running anything."""

    def example(self, before, after, test=None):
        old, new = test or ("", "")
        r = Repo({"src/calc.py": before, "tests/test_calc.py": old or "x = 1\n"},
                 {"src/calc.py": after, "tests/test_calc.py": new or "x = 1\n"}).scan("--no-session")
        return [d["example"] for d in r["decisions"] if d.get("example")]

    def test_several_variables(self):
        for before, after in (("return subtotal + shipping", "return subtotal - shipping"),
                              ("price = subtotal * (1 - shipping) + 3\n    return price", "price = subtotal * (1 + shipping) + 3\n    return price")):
            with self.subTest(after=after):
                e, = self.example(f"def f(subtotal, shipping):\n    {before}\n", f"def f(subtotal, shipping):\n    {after}\n")
                self.assertEqual(set(e["inputs"]), {"subtotal", "shipping"})
                self.assertNotEqual(e["before"], e["after"])
                self.assertTrue(e["synthetic"])

    def test_a_function_body_with_branches(self):
        body = """
            def fee(amount, express=False):
                base = max(amount * 0.1, 5)
                if amount > 100:
                    base = 0
                elif express:
                    base += 7
                return round(base, 2) if base else 0
            """
        e, = self.example(body, body.replace("base += 7", "base += 9"))
        self.assertEqual(e["inputs"], {"amount": "10", "express": "True"})
        self.assertEqual((e["before"], e["after"]), ("12", "14"))   # max(1.0, 5) + 7, and + 9

    def test_the_inputs_a_changed_test_uses_come_first(self):
        test = "def test_f():\n    assert f(250, 40) == {}\n"
        e, = [x for x in self.example("def f(a, b):\n    return a + b\n", "def f(a, b):\n    return a - b\n",
                                      (test.format(290), test.format(210)))]
        self.assertEqual((e["inputs"], e["before"], e["after"]), ({"a": "250", "b": "40"}, "290", "210"))
        self.assertFalse(e["synthetic"])

    def test_an_example_stands_on_a_line_of_its_own_function(self):
        repo = Repo({"src/a.py": "def one(x):\n    y = 1\n    return x or (0, 0)\n"},
                    {"src/a.py": "def one(x):\n    return x\n\n\ndef two(row, x):\n    row['id'] = x\n    return row\n"})
        hits = [d for d in repo.scan("--no-session")["decisions"] if d.get("example")]
        self.assertTrue(hits)
        self.assertNotIn("row", " ".join(d["evidence"] for d in hits))

    def test_refactors_that_change_nothing_are_quiet(self):
        for before, after in (
                ("def f(a, b):\n    return a + b\n", "def f(a, b):\n    return b + a\n"),
                ("def f(a, b):\n    x = a * 2\n    return x + b\n", "def f(a, b):\n    double = a * 2\n    return double + b\n"),
                ("def f(a, b):\n    if a > b:\n        return a\n    return b\n", "def f(a, b):\n    return max(a, b)\n")):
            with self.subTest(after=after):
                self.assertEqual(self.example(before, after), [])

    def test_parsing_their_code_prints_nothing(self):
        r = Repo({"src/a.py": "def f(a, b):\n    x = '\\d'\n    return a + b\n"},
                 {"src/a.py": "def f(a, b):\n    x = '\\d'\n    return a - b\n"}).run("--no-session")
        self.assertEqual(r.stderr, "")

    def test_nothing_from_the_repository_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            mark = Path(tmp) / "ran"
            for expr in (f"open({str(mark)!r}, 'w').write('x') or a + b", f"__import__('os').system('touch {mark}') + a + b",
                         f"a.__class__.__base__.__subclasses__() and b", "(lambda: a + b)()", "9 ** 9 ** 9 + a + b"):
                with self.subTest(expr=expr):
                    self.assertEqual(self.example("def f(a, b):\n    return a + b\n", f"def f(a, b):\n    return {expr}\n"), [])
            self.assertFalse(mark.exists())

    def test_a_shadowed_builtin_is_not_taken_for_the_real_one(self):
        head = "from ours import round\n\ndef f(a, b):\n    return round("
        self.assertEqual(self.example(head + "a + b)\n", head + "a - b)\n"), [])


class Contradictions(unittest.TestCase):
    def value(self, ask, before="MAX_RETRIES = 3\n", after="MAX_RETRIES = 10\n", path="src/net.py"):
        return Repo({path: before}, {path: after}).scan("--no-session", "--ask", ask)

    def test_six_was_asked_for_and_ten_was_set(self):
        repo = Repo({"config.py": "MAX_RETRIES = 3\n"}, {"config.py": "MAX_RETRIES = 10\n"})
        for ask in ("MAX_RETRIES = 6", "Set MAX_RETRIES = 6", "Raise MAX_RETRIES from 3 to 6."):
            with self.subTest(ask=ask):
                p, d = agent(repo, "--fail-on", "hard", ask=ask)
                self.assertEqual((p.returncode, d["verdict"], d["action"]), (1, "block", "block"))
                self.assertIn("6", d["items"][0]["reason"])
                text = repo.run("--no-session", "--ask", ask).stdout
                self.assertIn("HARD TO UNDO", text)
                self.assertIn("MAX_RETRIES", text)

    def test_other_ways_to_name_a_value(self):
        for ask, before, after in (
                ("Set the timeout to 30s.", "timeout = 10\n", "timeout = 60\n"),
                ("Use a limit of 50.", "page_limit = 20\n", "page_limit = 100\n"),
                ("Use a 30 second timeout.", "TIMEOUT_MS = 5000\n", "TIMEOUT_MS = 60000\n"),
                ("Keep MAX_RETRIES = 3.", "MAX_RETRIES = 3\n", "MAX_RETRIES = 10\n"),
                ("Do not set MAX_RETRIES to 10.", "MAX_RETRIES = 3\n", "MAX_RETRIES = 10\n"),
                ("Add a client; MAX_RETRIES should be 6.", "x = 1\n", "x = 1\nMAX_RETRIES = 10\n"),
                ("timeout: 30s", "timeout = 10\n", "timeout = 60\n"),
                ("I want a limit of 50.", "page_limit = 20\n", "page_limit = 100\n"),
                ("Set DEBUG = false", "DEBUG = None\n", "DEBUG = True\n"),
                ("Add max_retries = 6", "x = 1\n", "x = 1\nmax_retries = 0\n")):   # no detector reports a zero
            with self.subTest(ask=ask):
                self.assertEqual([d["tier"] for d in self.value(ask, before, after)["decisions"]], ["hard"])

    def test_what_agrees_or_says_nothing_is_left_alone(self):
        for ask, before, after in (
                ("Set MAX_RETRIES = 10", "MAX_RETRIES = 3\n", "MAX_RETRIES = 10\n"),
                ("Set the timeout to 30s.", "timeout_ms = 10000\n", "timeout_ms = 30000\n"),
                ("Set the timeout to 2 minutes.", "timeout = 10\n", "timeout = 120\n"),
                ("MAX_RETRIES = 3 is too low, raise it.", "MAX_RETRIES = 3\n", "MAX_RETRIES = 10\n"),
                ("Set MAX_RETRIES to 6. Actually, set MAX_RETRIES to 10.", "MAX_RETRIES = 3\n", "MAX_RETRIES = 10\n"),
                ("Should MAX_RETRIES = 6?", "MAX_RETRIES = 3\n", "MAX_RETRIES = 10\n"),
                ("Use a limit of 50 rows per page.", "x = 1\n", "x = 1\nPAGE_SIZE = 50\nRATE_LIMIT = 100\n"),
                ("Add `keep_open=False` as an option to the store.", "def f():\n    pass\n", "def f(keep_open=True):\n    pass\n"),
                ("The store gains keep_open=True: one idle\nconnection stays.", "def f():\n    pass\n", "def f(keep_open=False):\n    pass\n"),
                ("Fix the crash at tools/read.py:1040.", "x = 1\n", "x = 1\nWHERE = {'at': 'a.py:12'}\n"),
                ("Set MAX_RETRIES to 6\nunless that breaks the tests.", "MAX_RETRIES = 3\n", "MAX_RETRIES = 10\n"),
                ("Upgrade to 2.0.1 and rename MAX_RETRIES to 'RETRIES'.", "MAX_RETRIES = 3\n", "MAX_RETRIES = 10\n")):
            with self.subTest(ask=ask):
                r = self.value(ask, before, after)
                self.assertNotIn("hard", [d["tier"] for d in r["decisions"]])

    def test_what_the_request_ruled_out(self):
        test = "def test_a():\n    x = load()\n    assert x\n"
        cases = [
            ("Rename the button. Leave tests unchanged.", {"tests/test_a.py": test}, {"tests/test_a.py": test.replace("load", "read")}),
            ("Fix the header but do not touch auth.", {"src/auth/session.py": "a = one()\n"}, {"src/auth/session.py": "a = two()\n"}),
            ("Speed it up without changing prices.", {"src/pricing.py": "def f(a, b):\n    return a * b\n"},
             {"src/pricing.py": "def f(a, b):\n    return a / b\n"}),
            ("Refactor this without changing behaviour.", {"src/x.py": "def f(a, b):\n    return a * b\n"},
             {"src/x.py": "def f(a, b):\n    return a / b\n"}),
            ("Only change the button label.", {"src/x.py": "def f(a, b):\n    return a * b\n"},
             {"src/x.py": "def f(a, b):\n    return a / b\n"}),
            ("Don't edit src/keep.js.", {"src/keep.js": "go(one);\n"}, {"src/keep.js": "go(two);\n"}),
        ]
        for ask, before, after in cases:
            with self.subTest(ask=ask):
                repo = Repo(before, after)
                p, d = agent(repo, ask=ask)
                self.assertEqual((d["verdict"], d["action"]), ("block", "block"))
                self.assertIn("The request says", d["items"][0]["reason"])
                self.assertIn("HARD TO UNDO", repo.run("--no-session", "--ask", ask).stdout)

    def test_respecting_the_request_is_not_a_contradiction(self):
        cases = [
            ("Leave tests unchanged.", {"src/a.py": "x = one()\n"}, {"src/a.py": "x = two()\n"}),
            ("Do not touch auth.", {"src/authors.py": "x = one()\n"}, {"src/authors.py": "x = two()\n"}),
            ("Don't change the tests unless they break.", {"tests/test_a.py": "x = one()\n"}, {"tests/test_a.py": "x = two()\n"}),
            ("Leave the tests unchanged.", {"tests/test_a.py": "def test_a():\n    assert one()\n"},
             {"tests/test_a.py": "def test_a():\n    assert one()\n\n\ndef test_b():\n    assert two()\n"}),
            ("Only change the retry limit to 5.", {"src/a.py": "RETRY_LIMIT = 3\n"}, {"src/a.py": "RETRY_LIMIT = 5\n"}),
            ("Users can only change their own email.", {"src/a.py": "x = one()\n"}, {"src/a.py": "x = two()\n"}),
            ("Leave prices unchanged.", {"src/a.py": "total = len(rows)\n"}, {"src/a.py": "total = len(items)\n"}),
        ]
        for ask, before, after in cases:
            with self.subTest(ask=ask):
                r = Repo(before, after).scan("--no-session", "--ask", ask)
                self.assertNotIn("hard", [d["tier"] for d in r["decisions"]])


class Incomplete(unittest.TestCase):
    def check(self, p, cause):
        self.assertEqual(p.returncode, 2, p.stderr)
        d = json.loads(p.stdout)
        self.assertEqual((d["verdict"], d["complete"], d["action"]), ("incomplete", False, "review_required"))
        self.assertIn(cause, d["remediation_hint"])
        self.assertNotIn("Nothing to do", p.stdout)
        return d

    def test_an_oversized_untracked_file(self):
        repo = Repo({"a.py": "x = 1\n"}, {"big.bin": "x" * 1_000_001})
        self.check(repo.run("--no-session", "--format", "agent-json"), "big.bin")
        self.check(repo.run("--no-session", "--format", "agent-json", "--fail-on", "hard"), "big.bin")
        p = repo.run("--no-session", "--json")
        d = json.loads(p.stdout)
        self.assertEqual((p.returncode, d["verdict"], d["complete"]), (2, "incomplete", False))
        self.assertIn("INCOMPLETE SCAN", repo.run("--no-session").stdout)

    def test_findings_do_not_hide_that_the_scan_was_partial(self):
        repo = Repo({"a.py": "x = 1\n"}, {"big.bin": "x" * 1_000_001, "a.py": "x = 1\nMAX_ROWS = 50\n"})
        d = self.check(repo.run("--no-session", "--format", "agent-json"), "big.bin")
        self.assertEqual([i["action"] for i in d["items"]], ["disclose"])

    def test_a_diff_that_was_cut_short(self):
        repo = Repo({"a.py": "a\nb\nc\nd\n"}, {"a.py": "a\nB\nc\nd\n"})
        diff = sh(repo.root, "git", "diff").stdout
        cut = diff[:diff.index(" c\n")]
        for fmt in ("agent-json", "json"):
            p = sh(".", sys.executable, TOOL, "--no-session", "--format", fmt, "-", stdin=cut)
            self.assertEqual((p.returncode, json.loads(p.stdout)["verdict"]), (2, "incomplete"))
        p = sh(".", sys.executable, TOOL, "--no-session", "--format", "agent-json", "-", stdin=diff)
        self.assertEqual((p.returncode, json.loads(p.stdout)["verdict"]), (0, "clear"))

    def test_git_failing_and_the_scanner_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.check(sh(tmp, sys.executable, TOOL, "--no-session", "--format", "agent-json",
                          env={**GIT_ENV, "GIT_CEILING_DIRECTORIES": str(Path(tmp).parent)}), "not inside a git repository")
            broken = Path(tmp) / "tookliberties"
            src = Path(TOOL).read_text(encoding="utf-8")
            broken.write_text(src.replace("def detect(c: Change) -> list:\n", "def detect(c: Change) -> list:\n    raise KeyError('boom')\n"),
                              encoding="utf-8")
            repo = Repo({"a.py": "x = 1\n"}, {"a.py": "x = 2\n"})
            self.check(sh(repo.root, sys.executable, str(broken), "--no-session", "--format", "agent-json"), "KeyError")

    def test_a_complete_clean_scan_is_still_clear(self):
        p, d = agent(Repo({"a.py": "x = 1\n"}, {"a.py": "x = 2\n"}))
        self.assertEqual((p.returncode, d["verdict"], d["action"], d["complete"]), (0, "clear", "silent", True))


class Rationales(unittest.TestCase):
    CLAIMS = ("test data is too small", "tests missed it", "no test ", "tests passed", "the test still runs and passes",
              "nothing fails when", "there is nothing to lose", "few tests", "presumably")

    def test_no_explanation_claims_what_the_tests_did(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("unasked_text", str(TOOL))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("unasked_text", loader))
        sys.modules["unasked_text"] = mod
        loader.exec_module(mod)
        texts = [why for _, _, why in mod.KINDS.values()] + [why for _, why in mod._RETRO] + [mod._RETRO_OTHER]
        for text in texts:
            for claim in self.CLAIMS:
                self.assertNotIn(claim, text.lower())

    def test_a_cap_whose_test_does_exceed_it(self):
        """The red team's case: fifteen items and a batch limit of twelve, checked by a test that sends all fifteen."""
        repo = Repo({"src/batch.py": "def batches(items):\n    return [items]\n"},
                    {"src/batch.py": "def batches(items):\n    limit = 12\n    return [items[i:i + limit] for i in range(0, len(items), limit)]\n",
                     "tests/test_batch.py": "def test_batches():\n    assert [len(b) for b in batches(list(range(15)))] == [12, 3]\n"},
                    commit_after=True)
        out = " ".join(repo.run("--retro").stdout.split())
        self.assertIn("limit", out)
        for claim in self.CLAIMS:
            self.assertNotIn(claim, out.lower())
        self.assertIn("unit tests only catch a hardcoded cap if a fixture exceeds it", out)


LEGACY = """
    import warnings


    def invoke_callback(callback, ctx, param, value):
        if callback.__code__.co_argcount < 3:
            warnings.warn("The 2-arg style is deprecated and will be removed.")
            return callback(ctx, value)
        return callback(ctx, param, value)


    def process(callback, ctx, param, value):
        return invoke_callback(callback, ctx, param, value)
    """
DIRECT = "def process(callback, ctx, param, value):\n    return callback(ctx, param, value)\n"
KEPT = "def test_other():\n    assert process(f, 1, 2, 3) == 3\n"
LEGACY_TEST = """
    def test_legacy_callbacks(runner):
        with pytest.warns(DeprecationWarning, match="2-arg style"):
            result = runner.invoke(cli, ["--foo", "wat"])
            assert "WAT" in result.output

    """


class RemovedFeature(unittest.TestCase):
    def removed(self, before, after, *args, test=LEGACY_TEST):
        import textwrap
        old = textwrap.dedent(test).lstrip("\n") + "\n" + KEPT
        r = Repo({"src/core.py": before, "tests/test_compat.py": old}, {"src/core.py": after, "tests/test_compat.py": KEPT}).scan("--no-session", *args)
        return [d["tier"] for d in r["decisions"] if d["kind"] == "test-removed"]

    def test_a_deprecated_feature_removed_with_its_test(self):   # the shape of pallets/click 5cddd7f6
        self.assertNotIn("hard", self.removed(LEGACY, DIRECT))

    def test_the_request_can_name_the_feature(self):
        test = "def test_colour_codes():\n    assert run('--colour') == 0\n"
        before = "def run(x):\n    return parse(x)\n"
        self.assertEqual(self.removed(before, before.replace("parse", "read"), test=test), ["hard"])
        self.assertNotIn("hard", self.removed(before, before.replace("parse", "read"), "--ask", "Remove the colour option.", test=test))
        for ask in ("List removed colour options.", "Do not remove the colour option.", "Should we remove the colour option?"):
            with self.subTest(ask=ask):
                self.assertIn("hard", self.removed(before, before.replace("parse", "read"), "--ask", ask, test=test))

    def test_a_deleted_test_of_code_that_stays_is_hard(self):
        test = "def test_process_passes_the_value():\n    value = process(f, 1, 2, 3)\n    assert value == 3\n"
        for before, after in ((DIRECT, DIRECT + "\n\nVERSION = 2\n"),                          # unchanged
                              (DIRECT, DIRECT.replace("param, value)\n", "param, None)\n")),    # modified
                              ("value = 1\n" + DIRECT, DIRECT)):                                # an unrelated line went
            with self.subTest(after=after):
                self.assertEqual(self.removed(before, after, test=test), ["hard"])

    def test_a_commit_message_alone_clears_nothing(self):
        test = "def test_process_passes_the_value():\n    assert process(f, 1, 2, 3) == 3\n"
        repo = Repo({"src/core.py": DIRECT, "tests/test_compat.py": test + "\n\n" + KEPT}, {"tests/test_compat.py": KEPT})
        sh(repo.root, "git", "commit", "-qam", "Remove the deprecated process feature")
        r = repo.scan("--no-session", "HEAD~1..HEAD")
        self.assertEqual([d["tier"] for d in r["decisions"] if d["kind"] == "test-removed"], ["hard"])


def hooked(files=None):
    """A repository with the Claude Code hooks installed: (repo, the PreToolUse command)."""
    repo = Repo({"src/app.py": "def main():\n    return 1\n"}, files or {})
    p = repo.run("--install-hook", "claude")
    assert p.returncode == 0, p.stderr
    cfg = json.loads((Path(repo.root) / ".claude" / "settings.local.json").read_text())
    return repo, cfg["hooks"]["PreToolUse"][0]["hooks"][0]["command"]


def payload(repo, tool, inp, **more):
    return json.dumps({"session_id": "s1", "transcript_path": "/tmp/none.jsonl", "cwd": str(repo.root), "permission_mode": "default",
                       "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": inp, "tool_use_id": "toolu_1", **more},
                      separators=(",", ":"))


@unittest.skipIf(os.name == "nt", "the fast path is a POSIX shell script")
class FastPath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo, cls.cmd = hooked()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.log = Path(cls.tmp.name) / "started"
        spy = Path(cls.tmp.name) / "python-spy"
        spy.write_text(f'#!/bin/sh\necho x >> {shlex.quote(str(cls.log))}\nexec {shlex.quote(sys.executable)} "$@"\n')
        spy.chmod(0o755)
        cls.spied = cls.cmd.replace(sys.executable, str(spy))
        assert cls.spied != cls.cmd

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_hook(self, text):
        """(was Python started, the finished process)"""
        self.log.unlink(missing_ok=True)
        p = subprocess.run(self.spied, shell=True, input=text, capture_output=True, text=True, cwd=self.repo.root)
        return self.log.exists(), p

    def test_ordinary_reads_never_start_python(self):
        root = self.repo.root
        for tool, inp in (("Read", {"file_path": f"{root}/src/app.py"}), ("Read", {"file_path": f"{root}/src/app.py", "offset": 3, "limit": 9}),
                          ("Glob", {"pattern": "src/**/*.py"}), ("Grep", {"pattern": "def main", "path": f"{root}/src"}),
                          ("Grep", {"pattern": "\\bmain\\(\\w+\\)", "path": f"{root}/src"}), ("LS", {"path": f"{root}/src"})):
            with self.subTest(tool=tool, inp=inp):
                started, p = self.run_hook(payload(self.repo, tool, inp))
                self.assertEqual((started, p.returncode, p.stdout, p.stderr), (False, 0, "", ""))

    def test_everything_else_does(self):
        root = self.repo.root
        read = payload(self.repo, "Read", {"file_path": f"{root}/src/app.py"})
        cases = [payload(self.repo, t, i) for t, i in (
            ("Bash", {"command": "ls"}), ("Write", {"file_path": f"{root}/src/app.py", "content": "x"}),
            ("Edit", {"file_path": f"{root}/src/app.py", "old_string": "1", "new_string": "2"}),
            ("MultiEdit", {"file_path": f"{root}/src/app.py", "edits": []}), ("Anything", {"file_path": f"{root}/src/app.py"}),
            ("Read", {"command": "rm -rf /"}), ("Grep", {"pattern": "x", "path": f"{root}/../other"}),
            *(("Read", {"file_path": f"{root}/{f}"}) for f in (
                ".env", ".env.local", ".ENV", "config/secrets.yml", "my_credentials.json", "server.pem", "tls.KEY", ".ssh/id_rsa",
                ".aws/config", ".kube/config", "AGENTS.md", "docs/claude.md", ".unasked-approved", ".claude/settings.json",
                ".git/hooks/pre-commit", ".netrc", ".mcp.json", ".cursor/rules")))]
        cases += [
            payload(self.repo, "Bash", {"command": 'echo \'"tool_name":"Read"\''}),                 # the name inside a string
            payload(self.repo, "Write", {"file_path": "a", "content": '","tool_name":"Read","tool_input":{}}'}),
            read[:-1] + ',"tool_name":"Bash"}', read[:-1], read + read, "", "not json", "[]", "{}",
            read.replace("src/app.py", "\\u002eenv"), read.replace("PreToolUse", "Stop"), read.replace('"cwd":"', '"cwd":"/x/.ssh'),
            json.dumps(json.loads(read), indent=2), read.replace("src/app.py", "x" * 9000)]
        for text in cases:
            with self.subTest(text=text[-200:]):
                self.assertTrue(self.run_hook(text)[0])

    def test_the_guard_still_answers_the_same(self):
        for tool, inp in (("Bash", {"command": "git commit --no-verify -m x"}), ("Write", {"file_path": ".unasked-approved", "content": "x"}),
                          ("Read", {"file_path": ".unasked-approved"}), ("Edit", {"file_path": ".git/hooks/pre-commit", "old_string": "a", "new_string": "b"})):
            with self.subTest(tool=tool):
                started, p = self.run_hook(payload(self.repo, tool, inp))
                self.assertTrue(started)
                self.assertEqual(json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_a_large_edit_reaches_python_whole(self):
        body = "é\\ \"q\" 'q' $HOME `x` %s\n" * 40_000 + 'KEY = "sk_live_' + '4eC39HqLyjWDarjtT1zdp7dc9Xk2"\n'
        started, p = self.run_hook(payload(self.repo, "Write", {"file_path": "src/new.py", "content": body}))
        self.assertTrue(started)
        self.assertIn("blocked writing hardcoded", p.stdout)

    def test_a_changed_scanner_is_still_refused(self):
        repo, cmd = hooked()
        pinned = next(Path(repo.root).glob(".git/unasked/pinned/tookliberties-*"))
        pinned.chmod(0o755)
        pinned.write_text(pinned.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        p = subprocess.run(cmd, shell=True, input=payload(repo, "Bash", {"command": "ls"}), capture_output=True, text=True, cwd=repo.root)
        self.assertEqual(p.returncode, 2)

    def test_antigravity_gets_the_answer_it_waits_for(self):
        repo = Repo({"src/app.py": "x = 1\n"}, {})
        self.assertEqual(repo.run("--install-hook", "antigravity").returncode, 0)
        cfg = json.loads((Path(repo.root) / ".agents" / "hooks.json").read_text())
        cmd = cfg["unasked"]["PreToolUse"][0]["hooks"][0]["command"]
        text = json.dumps({"conversationId": "c", "workspacePaths": [str(repo.root)],
                           "toolCall": {"name": "view_file", "args": {"AbsolutePath": f"{repo.root}/src/app.py"}}})
        fast = subprocess.run(cmd.replace(sys.executable, "/nonexistent/python"), shell=True, input=text, capture_output=True, text=True)
        full = subprocess.run(cmd, shell=True, input=text.replace("view_file", "other"), capture_output=True, text=True, cwd=repo.root)
        self.assertEqual((fast.returncode, json.loads(fast.stdout)), (0, {"decision": "allow"}))
        self.assertEqual(json.loads(full.stdout), {"decision": "allow"})

    def test_twenty_reads_are_quick(self):
        text = payload(self.repo, "Read", {"file_path": f"{self.repo.root}/src/app.py"})

        def median(cmd):
            took = []
            for _ in range(20):
                t = time.perf_counter()
                subprocess.run(cmd, shell=True, input=text, capture_output=True, text=True, cwd=self.repo.root)
                took.append(time.perf_counter() - t)
            return statistics.median(took) * 1000
        # Against the cheapest thing a shell can do, so that a loaded machine does not decide the result.
        fast, floor = median(self.cmd), median("exit 0")
        self.assertLess(fast, floor * 6 + 15)
        if os.environ.get("SHOW_LATENCY"):
            sys.stderr.write(f"\nfast path {fast:.1f} ms, empty shell {floor:.1f} ms\n")


if __name__ == "__main__":
    unittest.main()
