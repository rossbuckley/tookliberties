"""Found by running tookliberties on its own repository: a rule is not the thing it looks for, --retro takes an ask without
stopping, and a CI assertion written another way was not removed. Each has the real case next to it, still flagged."""
import json
import unittest
from pathlib import Path

from test_retro import commit
from test_tookliberties import Repo

DANGERS = ("data-destroyed", "schema-reshaped", "tls-disabled", "access-widened", "auth-bypassed", "typecheck-loosened",
           "risky-construct", "cors-opened")


def scan(before, after):
    r = Repo(before, after).run("--json", "--all", "--no-session")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    return [(x["kind"], x["tier"], x["file"]) for x in d["decisions"]]


class PatternDefinitions(unittest.TestCase):
    def found(self, path, line):
        return [(k, t) for k, t, _ in scan({path: "\n"}, {path: "\n" + line + "\n"}) if k in DANGERS]

    def test_a_rule_is_not_the_thing_it_looks_for(self):
        for path, line in (
            ("scan.py", r'''RULES = [(_Pattern(r"""\b(?:drop_column|dropColumn)\b\W+(\w+)\W+(\w+)"""), "x")]'''),
            ("scan.py", r'''RULES = [(_Pattern(r"""\b(?:drop_table|dropTable|op\.drop_table)\b\W+(\w+)"""), "x")]'''),
            ("scan.py", r'''A = (_Pattern(r"""\b(?:rename_column|renameColumn)\b\W+(\w+)"""), "x")'''),
            ("scan.py", r'''A = (_Pattern(r"""@csrf_exempt|\bAllowAny\b"""), "x")'''),
            ("scan.py", r'''A = (_Pattern(r"""verify\s*=\s*False|VERIFY_NONE"""), "x")'''),
            ("scan.py", r'''A = (_Pattern(r"""a\+rwx|public-read|--privileged\b"""), "x")'''),
            ("scan.py", r'''CLI = _Pattern(r"^(?:chmod\b|--no-verify\b|--privileged\b)")'''),
            ("scan.py", r'''DROP_RE = r"\bdropTable\b\W+(\w+)"'''),
            ("scan.py", r'''RULE = {"pattern": r"\bdropTable\b\W+(\w+)"}'''),
            ("scan.py", r'''A = re.compile("dropTable users")'''),
            ("scan.js", r'''const drop = /\bdropTable\b\W+(\w+)/i;'''),
            ("scan.js", r'''const drop = new RegExp("dropTable users");'''),
            ("scan.go", r'''var drop = regexp.MustCompile(`dropTable users`)'''),
            ("scan.rs", r'''let drop = Regex::new(r"dropTable users").unwrap();'''),
        ):
            with self.subTest(line=line):
                self.assertEqual(self.found(path, line), [])

    def test_real_use_keeps_its_tier(self):
        for path, line, want in (
            ("db.py", 'op.drop_column("users", "email")', ("data-destroyed", "cant")),
            ("db.js", 'await knex.schema.dropTable("users");', ("data-destroyed", "cant")),
            ("db.js", 'await q.renameColumn("users", "email");', ("schema-reshaped", "hard")),
            ("views.py", "@csrf_exempt", ("auth-bypassed", "hard")),
            ("net.py", "ctx.verify_mode = ssl.VERIFY_NONE", ("tls-disabled", "hard")),
            ("up.py", 's3.put_object_acl(Bucket=b, ACL="public-read")', ("access-widened", "hard")),
            ("run.py", 'subprocess.run(["docker", "run", "--privileged", image])', ("access-widened", "hard")),
            ("run.py", 'subprocess.run(["git", "commit", "--no-verify"])', ("typecheck-loosened", "costly")),
        ):
            with self.subTest(line=line):
                self.assertEqual(self.found(path, line), [want])

    def test_looking_like_a_pattern_is_not_enough(self):
        """Real use on the same line as a rule, in a string that is run, or in one that only sounds like a rule."""
        for path, line, kind in (
            ("db.py", r'''if _Pattern(r"\bdrop_table\b").search(x): op.drop_table("users")''', "data-destroyed"),
            ("db.js", r'''if (/\bdropTable\b/.test(x)) knex.schema.dropTable("users");''', "data-destroyed"),
            ("db.py", r'''op.execute(r"SELECT dropTable users \w")''', "data-destroyed"),
            ("db.py", '''DROP_PATTERN = r"dropTable users"''', "data-destroyed"),
            ("db.py", '''DROP_PATTERN = "dropTable users"''', "data-destroyed"),
            ("db.py", r'''delete_by_pattern(r"dropTable users \w")''', "data-destroyed"),
            ("db.py", r'''run(_Pattern(r"dropTable users \w").source)''', "data-destroyed"),
            ("db.js", '''run(new RegExp("dropTable users").source)''', "data-destroyed"),
            ("db.js", '''new RegExp(`${knex.schema.dropTable("users")}`)''', "data-destroyed"),
            ("db.py", '''drop_table(re.sub("a", "b", users))''', "data-destroyed"),
            ("run.py", r'''os.system(_Pattern(r"\w").sub("", "docker run --privileged x"))''', "access-widened"),
            ("run.py", r'''sh(r"docker run --privileged \w")''', "access-widened"),
        ):
            with self.subTest(line=line):
                self.assertIn(kind, [k for k, _ in self.found(path, line)])

    def test_a_key_inside_a_pattern_object_is_still_a_key(self):
        key = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2"
        got = scan({"a.py": "\n"}, {"a.py": f'\nK = _Pattern(r"{key}|\\bx\\b")\n'})
        self.assertIn(("secret-committed", "cant"), [(k, t) for k, t, _ in got])


class RetroWithAnAsk(unittest.TestCase):
    def setUp(self):
        self.repo = Repo({"a.py": "x = 1\n"}, {})
        commit(self.repo, "wip", {"a.py": "x = 1\nMAX_ROWS = 50\n"})

    def test_the_ask_is_accepted_and_said_to_be_ignored(self):
        plain = self.repo.run("--retro", "10")
        (Path(self.repo.root) / "ask.txt").write_text("set MAX_ROWS to 50", encoding="utf-8")
        for extra in (["--ask", "set MAX_ROWS to 50"], ["--ask-file", "ask.txt"]):
            p = self.repo.run("--retro", "10", *extra)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("--ask was ignored", p.stdout)
            self.assertIn("MAX_ROWS", p.stdout.split("COSTLY TO UNDO")[1])   # the ask cleared nothing
        self.assertNotIn("ignored", plain.stdout)

    def test_json_stays_json_and_says_so(self):
        p = self.repo.run("--retro", "10", "--ask", "anything", "--json")
        d = json.loads(p.stdout)
        self.assertIn("--ask was ignored", d["note"])
        self.assertEqual(len(d["catches"]), 1)
        self.assertNotIn("note", json.loads(self.repo.run("--retro", "10", "--json").stdout))

    def test_a_scan_that_fails_still_fails(self):
        self.assertEqual(self.repo.run("--retro", "10", "--ask", "x", "--since", "no-such-ref").returncode, 2)
        self.assertEqual(self.repo.run("--retro", "10", "--ask", "x", "--fail-on", "hard").returncode, 2)


OLD = 'test "$(python3 tool --version)" = "tool 0.4.0"'


class ChangedAssertions(unittest.TestCase):
    def removed(self, *new, old=OLD, step=""):
        wf = lambda lines, extra="": ("on: push\njobs:\n  a:\n    steps:\n      - name: check\n" + extra + "        run: |\n"
                                      + "".join(f"          {x}\n" for x in ("set -eu", *lines)))
        path = ".github/workflows/ci.yml"
        return "ci-weakened" in [k for k, _, _ in scan({path: wf([old])}, {path: wf(new, step)})]

    def test_an_assertion_that_was_changed_is_not_removed(self):
        for new in (
            ['test "$(python3 tool --version)" = "tool 0.5.0"'],
            ['[ "$(python3 tool --version)" = "tool 0.5.0" ]'],
            ['found="$(python3 tool --version)"', 'test "$found" = "tool $version"'],
            ['found="$(python3 tool --version)"', '[ "$found" = "tool $version" ] || exit 1'],
            ['found="$(python3 tool --version)"', 'if [ "$found" != "tool $version" ]; then', '  echo "::error::$found"',
             "  exit 1", "fi"],
        ):
            with self.subTest(new=new):
                self.assertFalse(self.removed(*new))

    def test_an_assertion_that_is_gone_or_cannot_fail_is_still_reported(self):
        cmd = 'found="$(python3 tool --version)"'
        for new in (
            ["echo done"],
            ["python3 tool --version"],
            [cmd, 'echo "$found"'],
            [cmd, '[ "$found" = "tool 0.5.0" ] || true'],
            [cmd, '[ "$found" = "tool 0.5.0" ] && echo same'],
            [cmd, '[ "$found" != "" ]'],
            [cmd, '[ "$found" = "$found" ]'],
            [cmd, '[ "$other" = "tool 0.5.0" ]'],
            [cmd, 'found="tool 0.5.0"', '[ "$found" = "tool 0.5.0" ]'],
            [cmd, 'if [ "$found" != "tool 0.5.0" ]; then', "  echo different", "fi", "exit 1"],
            [cmd, 'if [ "$found" != "tool 0.5.0" ]; then', "  echo different", "else", "  exit 1", "fi"],
            [cmd, 'if [ "$found" = "tool 0.5.0" ]; then', "  exit 1", "fi"],
            ['found="$(python3 other --version)"', '[ "$found" = "tool 0.5.0" ]'],
        ):
            with self.subTest(new=new):
                self.assertTrue(self.removed(*new))

    def test_a_replacement_in_a_step_that_may_fail_does_not_count(self):
        new = ['found="$(python3 tool --version)"', '[ "$found" = "tool 0.5.0" ]']
        self.assertFalse(self.removed(*new))
        self.assertTrue(self.removed(*new, step="        continue-on-error: true\n"))

    def test_a_comparison_does_not_stand_in_for_a_test_run(self):
        run = "npm test"
        for new in (['test "$(whoami)" = "runner"'], ["test -f package.json"], ['if [ "$CI" = "true" ]; then', "  echo ci", "fi"],
                    ["test -d node_modules && npm ci"]):
            with self.subTest(new=new):
                self.assertTrue(self.removed(*new, old=run))
        for new in (["npm test -- --ci"], ["test -f package.json && npm test"], ["if test -f package.json; then npm test; fi"]):
            with self.subTest(new=new):
                self.assertFalse(self.removed(*new, old=run))

    def test_nor_one_comparison_for_another(self):
        for new in (["npm test"], ['test "$(whoami)" = "runner"']):
            with self.subTest(new=new):
                self.assertTrue(self.removed(*new))
        for old, new in (('test "$A" = "1"', 'test "$A" = "2"'), ('test "$A" = "1"', '[ "${A}" = "2" ]'),
                         ("test -f dist/app.js", "test -f dist/app.mjs"), ("test -f a && npm test", "npm test")):
            with self.subTest(old=old, new=new):
                self.assertFalse(self.removed(new, old=old))


if __name__ == "__main__":
    unittest.main()
