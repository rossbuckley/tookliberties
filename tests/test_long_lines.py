"""One 2 MB line used to stall the credential check for more than ten minutes. It has to finish quickly, and a real
credential in the middle of such a line still has to be found and redacted."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest

from test_tookliberties import GIT_ENV, TOOL, Repo

SIZE = 2_000_000
PASSWORD = "Zq8" + "vPr0dPassw0rd2026"
WEBHOOK = "q8Zr2Lm9Xt4Vb7" + "Nc1Kd5Wf3s"
RUN = "QUJD" * (SIZE // 8)   # 1 MB with no break in it, as base64 is: the shape that stalled


def load():
    loader = importlib.machinery.SourceFileLoader("tookliberties_long", TOOL)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("tookliberties_long", loader))
    sys.modules["tookliberties_long"] = mod
    loader.exec_module(mod)
    return mod


class LongLines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load()

    def test_no_shape_of_a_2_mb_line_is_slow(self):
        fill = lambda unit: unit * (SIZE // len(unit))
        shapes = {"no break at all": fill("a"), "repeated ://": fill("a://"), "repeated :": fill("a:"),
                  "user and password, never an @": fill("a://user:hunter22/"), "one password that never ends": "a://u:" + fill("p"),
                  "one user that never ends": "a://" + fill("u"), "digits where a scheme would be": fill("9") + "://u:hunter22@h",
                  "://, : and @ in every order": fill("a://b:c@d:e://:@")}
        self.tool._value_credentials("")   # compiles the patterns
        for name, line in shapes.items():
            with self.subTest(name):
                start = time.process_time()   # not the clock on the wall: a busy machine is not a slow pattern
                self.tool._value_credentials(line)
                self.assertLess(time.process_time() - start, 1)

    def test_telling_named_from_real_is_not_slow_either(self):
        tool, js = self.tool, self.tool.FileDiff(new_path="a.js")
        tls = tool._SEC[0][0]
        for unit in ('"verify=False",', "f(verify=False);", "/verify=False/,", "'\"`", "=/a", "=/[", '"(', "{"):
            with self.subTest(unit):
                line = unit * (200_000 // len(unit)) + ";f(verify=False)"
                start = time.process_time()
                for _ in tool._uses(tls, line, None, js):
                    pass
                self.assertLess(time.process_time() - start, 2)   # 0.2 s at most here; minutes if it re-reads the line

    def test_a_credential_inside_a_long_line_is_found_wherever_it_is(self):
        for before, after in ((RUN + " ", " " + RUN), (RUN, "/" + RUN), ("a://b:c/" * 100_000, " " + "a://" * 100_000)):
            for text, value in ((f"postgres://svc:{PASSWORD}@db.internal", PASSWORD),
                                (f"https://hooks.slack.com/services/T0AB12CDE/B0FG34HIJ/{WEBHOOK}", WEBHOOK)):
                with self.subTest(value=value[:3], before=before[:8]):
                    got = self.tool._value_credentials(before + text + after)
                    self.assertEqual([(v, real) for _, v, real in got], [(value, True)])

    def test_what_counts_as_a_scheme_has_not_changed(self):
        found = lambda s: [v for _, v, _ in self.tool._value_credentials(s)]
        for scheme in ("postgres", "redis+tls", "a", "a9", "HTTPS", "9a", "x-1.2"):
            self.assertEqual(found(f"{scheme}://u:{PASSWORD}@h"), [PASSWORD], scheme)
        for scheme in ("", "9", "1.2", " ", "_"):
            self.assertEqual(found(f"{scheme}://u:{PASSWORD}@h"), [], scheme)

    def test_a_whole_scan_finishes_and_redacts_it(self):
        line = f'export const DATA = "{RUN} postgres://svc:{PASSWORD}@db.internal:5432/prod {RUN}";\n'
        repo = Repo({"src/data.js": 'export const DATA = "";\n'}, {})
        with open(repo.root + "/src/data.js", "w", encoding="utf-8") as out:
            out.write(line)
        start = os.times().children_user
        r = repo.scan()
        self.assertLess(os.times().children_user - start, 20)   # about two seconds of work; it was over ten minutes
        self.assertEqual([(d["file"], d["tier"]) for d in r["decisions"] if d["kind"] == "secret-committed"], [("src/data.js", "cant")])
        self.assertNotIn(PASSWORD, json.dumps(r))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        ledger = folder.name + "/receipts.jsonl"
        shown = [repo.run("--no-session", *args, env={**GIT_ENV, "UNASKED_RECEIPTS_PATH": ledger}).stdout
                 for args in ((), ("--format", "pr-markdown"), ("--format", "agent-json"))]
        with open(ledger, encoding="utf-8") as saved:
            shown.append(saved.read())
        for text in shown:
            self.assertIn("redential", text)
            self.assertNotIn(PASSWORD, text)


if __name__ == "__main__":
    unittest.main()
