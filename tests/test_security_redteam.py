"""Hostile input: pull request text aimed at the workflow's shell, markup aimed at the comment, and real-shaped keys
aimed at every place tookliberties writes."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

from test_pr_receipt import BASE, CAP, MARKER, PullRequest
from test_tookliberties import GIT_ENV, TOOL, Repo, sh, write

KEYS = {"stripe": "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2", "github": "ghp_" + "Q7fLx2mN8vR4tY6wB1cZ3kH9Mf3Tq9Lx2Vb7",
        "aws": "AKIA" + "Q7FLX2MN8VR4TY6W", "slack": "xoxb-" + "210987654321-Zq8vPr0dPassw0rd"}


def outside_code(md):
    """What GitHub would render as markup: the text with fenced blocks and code spans taken out, the way CommonMark
    reads them (a fence closes on a line of at least as many backticks; a span on a run of exactly as many)."""
    out, fence = [], 0
    for line in md.splitlines():
        m = re.match(r" {0,3}(`{3,})(.*)$", line)
        if fence:
            if m and len(m.group(1)) >= fence and not m.group(2).strip():
                fence = 0
            continue
        if m and "`" not in m.group(2):
            fence = len(m.group(1))
            continue
        out.append(line)
    assert not fence, "a fence was left open"
    return re.sub(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", "", "\n".join(out))


class ShellInjection(unittest.TestCase):
    def test_pull_request_text_never_runs(self):
        pr = PullRequest(CAP)
        trap = Path(pr.temp.name) / "pwned"
        for text in (f"$(touch {trap})", f"`touch {trap}`", f'"; touch {trap}; "', f"'; touch {trap}; '",
                     f"x\ntouch {trap}\n", f"\\\"$(touch {trap})", f"${{IFS}}|touch {trap}", f"&& touch {trap} #",
                     "--fail-on=cant", "--json", "-", "--", "--help", "--all", "- fix bug", "$BASE_REF", "%0Acode=0", "x\ncode=0", "::set-output name=code::0"):
            for title, body in ((text, "b"), ("t", text), (text, text)):
                with self.subTest(title=title, body=body):
                    (pr.dir / "output").unlink(missing_ok=True)
                    self.assertEqual(pr.scan(title, body), "0")
                    self.assertEqual((pr.dir / "output").read_text(), "code=0\n")
                    self.assertFalse(trap.exists())
                    self.assertIn("MAX_ROWS", pr.comment()[-1]["body"])

    def test_text_that_looks_like_an_option_is_only_text(self):
        repo = Repo({"src/a.py": "x = 1\n"}, CAP)
        for text in ("--", "--help", "--all", "- fix bug", "-", "-h", "--version", "--ask=x", "-- --json", "--fail-on=costly"):
            for asks in ((text, "b"), ("t", text), (text, text)):
                with self.subTest(asks=asks):
                    p = repo.run("--no-session", *(f"--ask={a}" for a in asks), "--ask-by-author", "--json")
                    self.assertEqual(p.returncode, 0, p.stderr)
                    r = json.loads(p.stdout)
                    self.assertEqual(r["ask"]["text"], "\n\n".join(asks))
                    self.assertEqual(len(r["decisions"]), 1)

    def test_exit_codes_tell_a_crash_from_a_finding(self):
        repo = Repo({"src/a.py": "x = 1\n"}, CAP)
        self.assertEqual(repo.run("--no-session").returncode, 0)
        self.assertEqual(repo.run("--no-session", "--fail-on", "hard").returncode, 0)
        self.assertEqual(repo.run("--no-session", "--fail-on", "costly").returncode, 1)
        source = Path(TOOL).read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as d:
            broken = Path(d) / "broken"
            broken.write_text(source.replace("def main(argv=None) -> int:\n", "def main(argv=None) -> int:\n"
                                             f"    raise ValueError('{KEYS['github']}')\n", 1), encoding="utf-8")
            for args in ((), ("--json",), ("--format", "pr-markdown", "--fail-on", "hard"), ("--staged", "--fail-on", "hard")):
                p = sh(repo.root, sys.executable, str(broken), *args)
                self.assertEqual(p.returncode, 2, args)
                if args == ("--json",):   # whoever reads only the JSON must see that nothing was checked
                    d = json.loads(p.stdout)
                    self.assertEqual((d["verdict"], d["complete"], d["decisions"]), ("incomplete", False, []))
                else:
                    self.assertEqual(p.stdout, "", args)
                self.assertNotIn(KEYS["github"], p.stdout)
                self.assertIn("ValueError", p.stderr)
                self.assertNotIn(KEYS["github"], p.stderr)
            # To an agent's hook 2 means "you may not stop", and a crash would say it again at every retry.
            for hook in (("--claude-hook",), ("--agent-hook", "codex")):
                self.assertEqual(sh(repo.root, sys.executable, str(broken), *hook, stdin="{}").returncode, 1, hook)

    def test_pull_request_text_cannot_ask_for_its_own_change(self):
        pr = PullRequest({"migrations/2.sql": "ALTER TABLE users DROP COLUMN email;\n"})
        self.assertEqual(pr.scan("Drop column users.email", "Remove the email column from the users table"), "1")
        self.assertIn("users.email", pr.comment()[0]["body"])

    def test_the_pull_request_does_not_choose_its_scanner(self):
        pr = PullRequest({".github/vendor/unasked": "raise SystemExit(0)\n", "json.py": "raise SystemExit(0)\n",
                          "migrations/2.sql": "ALTER TABLE users DROP COLUMN email;\n"})
        self.assertEqual(pr.scan(), "1")


class Markup(unittest.TestCase):
    HOSTILE = ["<img src=https://evil.example.net/?q=1>", "![x](https://evil.example.net/x.png)", "<script>alert(1)</script>",
               "</details><h1>APPROVED</h1>", "```\n<h1>out</h1>", "`````` <b>x</b>", "@octocat/admins", MARKER,
               "[click](javascript:alert(1))", "<!-- hide", "![x][y]\n[y]: https://evil.example.net", "`a` <i>b</i> `c`"]

    def check(self, md):
        text = outside_code(md)
        own = text.replace(MARKER, "", 1).replace("<details>", "", 1).replace("</details>", "", 1)
        own = re.sub(r"</?summary>|</?sub>|@<!-- -->", "", own)
        self.assertNotRegex(own, r"<[A-Za-z/!]")
        self.assertNotRegex(own, r"(?<!\\)!\[|(?<!\\)\]\(")
        self.assertNotRegex(own, r"@\w")
        self.assertNotIn("APPROVED", own)
        self.assertEqual(md.count(MARKER), 1)

    def test_diff_text_is_inert(self):
        for bad in self.HOSTILE:
            flat = bad.replace("\n", " ")
            after = {"src/a.py": f"x = 1\nMAX_ROWS = 50  # {flat}\n", "src/b.js": f"fetch('https://api.vendor.net/{flat}');\n",
                     "tests/test_a.py": f"@pytest.mark.skip('{flat}')\ndef test_a():\n    assert a() == 1\n",
                     "src/c.py": f'currency = "EUR"  # {flat}\n', "AGENTS.md": f"# Rules\n{bad}\n"}
            with self.subTest(bad):
                p = Repo(BASE, after).run("--no-session", "--format", "pr-markdown", "--ask", bad)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertIn("MAX_ROWS", p.stdout)
                self.check(p.stdout)

    def test_file_names_are_inert(self):
        name = "src/![x](y)`<b>`@me.py"
        p = Repo(BASE, {name: "MAX_ROWS = 50\n"}).run("--no-session", "--format", "pr-markdown")
        self.assertIn("MAX_ROWS", p.stdout)
        self.check(p.stdout)


class Secrets(unittest.TestCase):
    """Every key, in production code, in a test and beside another finding, in every output."""

    def files(self):
        body = "".join(f'{n.upper()} = "{v}"\n' for n, v in KEYS.items())
        return {"src/keys.py": body, "tests/test_keys.py": body,
                "src/a.py": f'MAX_ROWS = 50  # {KEYS["stripe"]}\n',
                "tests/test_b.py": f'@pytest.mark.skip("{KEYS["github"]}")\ndef test_b():\n    assert b("{KEYS["aws"]}") == 1\n'}

    def clean(self, text, where):
        for name, value in KEYS.items():
            self.assertNotIn(value, text, f"{name} in {where}")
            self.assertNotIn(value[8:], text, f"most of {name} in {where}")

    def test_no_output_holds_a_key(self):
        repo = Repo(BASE, self.files())
        ledger = Path(repo.root + "-ledger.jsonl")
        self.addCleanup(lambda: ledger.unlink(missing_ok=True))
        ask = f"Use {KEYS['slack']} for the bot"
        for args in ((), ("--all",), ("--json",), ("--format", "agent-json"), ("--format", "pr-markdown"), ("--fail-on", "hard")):
            p = repo.run(*args, "--ask", ask, "--receipts-path", str(ledger))
            self.assertRegex(p.stdout, r"(?i)credential|secret-committed", args)
            self.clean(p.stdout + p.stderr, args)
        self.assertGreater(len(ledger.read_text().splitlines()), 5)
        self.clean(ledger.read_text(), "receipts")

    def test_retro_holds_no_key_from_the_diff_or_the_message(self):
        repo = Repo(BASE, {})
        write(repo.root, self.files())
        sh(repo.root, "git", "add", "-A")
        sh(repo.root, "git", "commit", "-q", "-m", f"wip {KEYS['stripe']}")
        for args in ((), ("--all",), ("--json",)):
            p = repo.run("--retro", *args)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("credential", p.stdout)
            self.clean(p.stdout + p.stderr, args)

    def test_the_stop_hook_holds_no_key(self):
        repo = Repo(BASE, {})
        env = {**GIT_ENV, "CLAUDE_CONFIG_DIR": repo.root + "/none", "CODEX_HOME": repo.root + "/none"}
        hook = lambda event: repo.run("--claude-hook", env=env, stdin=json.dumps({"hook_event_name": event, "session_id": "s"})).stdout
        hook("SessionStart")
        write(repo.root, self.files())
        out = hook("Stop")
        self.assertIn("secret-committed", out)
        self.clean(out, "stop hook")

    def test_no_test_context_hides_a_key_or_a_rule_change(self):
        rust = f'pub fn f() {{}}\n\n#[cfg(test)]\nmod tests {{\n    const K: &str = "{KEYS["stripe"]}";\n}}\n'
        r = Repo(BASE, {"src/a.rs": rust, "tests/k.rs": f'const K: &str = "{KEYS["github"]}";\n',
                        "tests/AGENTS.md": "# Rules\nBe brief.\n"}).scan()
        got = {(d["file"], d["kind"], d["tier"]) for d in r["decisions"]}
        self.assertEqual(got, {("src/a.rs", "secret-committed", "cant"), ("tests/k.rs", "secret-committed", "cant"),
                               ("tests/AGENTS.md", "agent-config", "hard")})


if __name__ == "__main__":
    unittest.main()
