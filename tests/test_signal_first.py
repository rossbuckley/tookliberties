"""What the default report shows and hides, and the Python examples for a moved boundary."""
import json
import unittest

from test_tookliberties import Repo, kinds, titles

EASY = {"src/a.py": 'currency = "EUR"\nretry_timezone = "UTC"\n'}


class DefaultReport(unittest.TestCase):
    def test_easy_findings_become_one_line(self):
        repo = Repo({}, {**EASY, "src/b.js": "const app = require('express')();\napp.use(cors());\n"})
        n = sum(d["tier"] == "easy" for d in repo.scan()["decisions"])
        self.assertEqual(n, 2)
        out = repo.run("--no-session").stdout
        self.assertIn("CORS", out)
        self.assertNotIn("EASY TO UNDO", out)
        self.assertNotIn("EUR", out)
        self.assertIn("+2 easy-to-undo findings hidden · pass --all to view", out)
        for args in (("--all",), ("--fail-on", "easy")):
            out = repo.run("--no-session", *args).stdout
            self.assertIn("EASY TO UNDO", out, args)
            self.assertNotIn("hidden", out, args)

    def test_only_easy_findings_is_not_reported_as_none(self):
        repo = Repo({}, EASY)
        out = repo.run("--no-session").stdout
        self.assertNotIn("no open findings", out)
        self.assertIn("+2 easy-to-undo findings hidden", out)
        self.assertEqual(len(repo.scan()["decisions"]), 2)   # --json still has every one

    def test_row_numbers_match_approve(self):
        repo = Repo({}, {**EASY, "src/b.py": "MAX_ROWS = 50\n"})
        self.assertRegex(repo.run("--no-session").stdout, r"(?m)^ 1  .*MAX_ROWS")
        self.assertEqual(repo.run("--no-session", "--approve", "1").returncode, 0)
        self.assertNotIn("MAX_ROWS", titles(repo.scan()))

    def test_production_caps_and_env_fallbacks_are_costly(self):
        r = Repo({}, {"src/a.py": 'import os\nMAX_ROWS = 50\nport = os.environ.get("APP_PORT", "8000")\ncurrency = "EUR"\n'}).scan()
        self.assertEqual([(d["kind"], d["tier"]) for d in r["decisions"]],
                         [("default-guessed", "costly"), ("env-defaulted", "costly"), ("default-guessed", "easy")])


class OptionalImports(unittest.TestCase):
    def test_a_missing_optional_module_is_not_a_swallowed_error(self):
        for handler in ("except ImportError:\n    fcntl = None", "except ImportError:  # Windows\n    pass",
                        "except ModuleNotFoundError as e:\n    pass", "except (ImportError, ModuleNotFoundError):\n    pass",
                        "except ImportError: pass"):
            with self.subTest(handler):
                r = Repo({}, {"src/a.py": f"try:\n    import fcntl\n{handler}\n"}).scan()
                self.assertEqual(kinds(r), [])

    def test_anything_wider_still_is(self):
        for handler in ("except (ImportError, OSError):\n    pass", "except Exception:\n    pass", "except:\n    pass"):
            with self.subTest(handler):
                r = Repo({}, {"src/a.py": f"try:\n    import fcntl\n{handler}\n"}).scan()
                self.assertEqual(kinds(r), ["error-swallowed"])


class Boundaries(unittest.TestCase):
    def example(self, before, after):
        r = Repo({"src/a.py": before + "\n    go()\n"}, {"src/a.py": after + "\n    go()\n"}).scan()
        return next((d["example"] for d in r["decisions"] if d["kind"] == "behaviour-changed"), None)

    def test_a_moved_boundary_shows_the_input_that_tells_them_apart(self):
        for before, after, variable, value, was, now in [
            ("if age >= 18:", "if age > 18:", "age", "18", "True", "False"),
            ("if age < 18:", "if age <= 18:", "age", "18", "False", "True"),
            ("if score > 100:", "if score > 50:", "score", "100", "False", "True"),
            ("if len(name) > 20:", "if len(name) >= 20:", "name", repr("a" * 20), "False", "True"),
            ("if 1 <= n <= 5:", "if 1 <= n < 5:", "n", "5", "True", "False"),
            ("if n > 3 and n < 9:", "if n > 3 and n <= 9:", "n", "9", "False", "True"),
            ("while n >= 7:", "while n > 7:", "n", "7", "True", "False"),
            ("if tries >= max_tries:", "if tries > max_tries:", "tries and max_tries", "1", "True", "False"),
            ("if self.used < self.limit:", "if self.used <= self.limit:", "self.used and self.limit", "1", "False", "True"),
        ]:
            with self.subTest(after):
                e = self.example(before, after)
                self.assertIsNotNone(e)
                self.assertEqual((e["variable"], e["input"], e["before"], e["after"]), (variable, value, was, now))

    def test_no_example_without_certainty(self):
        for before, after in [("if n > 0:", "if n >= 1:"), ("if a >= b:", "if b <= a:"), ("if f() >= g():", "if f() > g():"),
                              ("if a >= b:", "if a >= c:"), ("if a[0] >= b[i]:", "if a[0] > b[i]:")]:
            with self.subTest(after):
                self.assertIsNone(self.example(before, after))


class WhatCountsAsACap(unittest.TestCase):
    """Found by replaying real repositories: each of these was rated costly, or worse, and is nobody's decision."""

    def tiers(self, files, before=None):
        r = json.loads(Repo(before or {}, files).run("--json").stdout)
        return [(d["kind"], d["tier"]) for d in r["decisions"]]

    def test_recorded_measurements_are_not_caps(self):
        body = '{"runs": [\n  {\n    "timeMs": 15022,\n    "wallMs": 18201,\n    "maxRssMb": 80,\n    "limit": 20\n  }\n]}\n'
        for path in ("results/report.json", "src/run-output.json"):
            self.assertNotIn("costly", [t for _, t in self.tiers({path: body})], path)
        self.assertNotIn("costly", [t for _, t in self.tiers({"src/a.py": "HOURS_PER_MONTH = 730\nport = 8080\n"})])

    def test_real_caps_still_are(self):
        for path, body in (("src/a.py", "MAX_ROWS = 500\n"), ("src/a.ts", "const requestTimeoutMs = 3000;\n"),
                           ("config/app.json", '{\n  "maxUploadSize": 4096\n}\n'), ("deploy/values.yaml", "replicas: 3\n")):
            self.assertIn(("default-guessed", "costly"), self.tiers({path: body}), path)

    def test_env_fallbacks_outside_the_product_are_easy(self):
        for path, body in (("scripts/setup.sh", 'PORT="${APP_PORT:-6432}"\n'), ("experiments/run.ts", 'const p = process.env.APP_PORT ?? "18082";\n')):
            self.assertEqual(self.tiers({path: body}), [("env-defaulted", "easy")], path)
        self.assertIn(("env-defaulted", "costly"), self.tiers({"src/run.ts": 'const p = process.env.APP_PORT ?? "18082";\n'}))

    def test_giving_a_child_process_a_variable_is_not_a_fallback(self):
        rust = 'fn go() {\n    Command::new("x").env("APP_URL", "http://localhost").spawn();\n}\n'
        self.assertEqual([k for k, _ in self.tiers({"src/run.rs": rust}) if k.startswith("env")], [])

    def test_a_key_header_alone_is_not_a_key_but_a_key_still_is(self):
        head = "-----BEGIN " + "PRIVATE KEY-----"
        for line in (f'for prefix in ("ghp_abc", "{head}"):\n    check(prefix)\n', f'if "{head}" in text:\n    refuse()\n'):
            self.assertEqual([k for k, _ in self.tiers({"tests/test_k.py": line, "src/k.py": line}) if "secret" in k], [], line)
        rows = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7"
        for body in (f'K = """{head}\n{rows}\n"""\n', f'K = "{head}\\n{rows}"\n', f'K = ["{head}", "{rows}"]\n',
                     f'K = ("{head}"\n     "{rows}")\n', f'K = [\n    "{head}",\n    "{rows}",\n]\n'):
            for path in ("tests/test_k.py", "src/k.py"):
                self.assertIn(("secret-committed", "cant"), self.tiers({path: body}), (path, body))


if __name__ == "__main__":
    unittest.main()
