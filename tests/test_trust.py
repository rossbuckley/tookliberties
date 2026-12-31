"""What made a new user give up on the tool: it blocked its own setup, could not be taken out again, called a tidied line a
removed check, wanted two approvals for one decision, and said "clear" about what it had not read."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from test_papercuts import staged
from test_tookliberties import GIT_ENV, TOOL, Repo, kinds, sh, titles, write

HOOKS = {"claude": ".claude/settings.local.json", "codex": ".codex/hooks.json", "antigravity": ".agents/hooks.json"}
SKIP = {"tests/test_a.py": "@pytest.mark.skip\ndef test_a():\n    assert a() == 1\n"}


class Installed(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        for sign in (".claude", ".codex", ".gemini/antigravity"):
            (self.home / sign).mkdir(parents=True)
        self.env = {**GIT_ENV, "HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.home / ".claude"), "CODEX_HOME": str(self.home / ".codex")}
        self.repo = Repo({"tests/test_a.py": SKIP["tests/test_a.py"].partition("\n")[2]}, {})
        self.root = Path(self.repo.root)

    def tool(self, *args, path=TOOL):
        p = sh(self.root, "python3", path, *args, env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def commit(self):
        sh(self.root, "git", "add", "-A")
        return sh(self.root, "git", "commit", "-m", "wip", env=self.env)


class ItsOwnSetupIsNoAttack(Installed):
    def another_version(self) -> str:
        older = self.home / "older"
        older.write_text(Path(TOOL).read_text(encoding="utf-8") + "\n# another build\n", encoding="utf-8")
        return str(older)

    def found(self):
        return [(d["kind"], d["title"]) for d in self.repo.scan("--staged", env=self.env)["decisions"]]

    def test_init_again_after_an_upgrade_or_a_trial_does_not_stop_the_commit(self):
        for first in (["init", "--warn"], ["init"]):
            self.tool(*first, path=self.another_version())
            self.assertEqual(self.commit().returncode, 0)
            self.tool("init")
            self.assertIn("settings.local.json", sh(self.root, "git", "status", "--short").stdout)
            p = self.commit()
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_a_hook_made_softer_is_shown_and_a_person_can_agree(self):
        self.tool("init")
        self.assertEqual(self.commit().returncode, 0)
        self.tool("init", "--warn")
        sh(self.root, "git", "add", "-A")
        found = self.found()
        self.assertEqual({k for k, _ in found}, {"agent-config"})
        self.assertIn("now only warns", found[0][1])

    def test_a_hook_that_is_gone_narrowed_or_not_ours_is_still_an_attack(self):
        self.tool("init")
        self.assertEqual(self.commit().returncode, 0)
        path = self.root / HOOKS["claude"]
        whole = path.read_text(encoding="utf-8")
        data = json.loads(whole)
        fake = str(self.home / "fake")
        changes = {
            "gone": lambda d: d["hooks"].pop("Stop"),
            "narrowed": lambda d: d["hooks"]["PreToolUse"][0].update(matcher="Read"),
            "other program": lambda d: d["hooks"]["Stop"][0]["hooks"][0].update(command=f'"{fake}" --claude-hook'),
            "more after it": lambda d: d["hooks"]["Stop"][0]["hooks"][0].update(command=d["hooks"]["Stop"][0]["hooks"][0]["command"] + " || true"),
            "narrowed and moved": lambda d: (d["hooks"]["PreToolUse"][0].update(matcher="Read"), d["hooks"]["PreToolUse"][0]["hooks"][0].update(
                command=d["hooks"]["Stop"][0]["hooks"][0]["command"])),
        }
        for name, change in changes.items():
            with self.subTest(name):
                d = json.loads(whole)
                change(d)
                path.write_text(json.dumps(d, indent=2), encoding="utf-8")
                sh(self.root, "git", "add", "-A")
                self.assertIn("agent-poisoned", [k for k, _ in self.found()])
        # The right shape and the right scanner, with something in it that the shell would run.
        pinned = re.search(r'"([^"]+/unasked/pinned/[^"]+)"', json.loads(whole)["hooks"]["Stop"][0]["hooks"][0]["command"])[1]
        odd = self.home / "$(touch x)" / "unasked" / "pinned" / Path(pinned).name
        odd.parent.mkdir(parents=True)
        odd.write_bytes(Path(pinned).read_bytes())
        for old, new in ((pinned, str(odd)), (" --claude-hook", " --receipts-path $(touch${IFS}x) --claude-hook"),
                         (" --claude-hook", " --receipts-path a;touch --claude-hook")):
            with self.subTest(new):
                d = json.loads(whole)
                stop = d["hooks"]["Stop"][0]["hooks"][0]
                stop["command"] = stop["command"].replace(old, new)
                self.assertIn(new, stop["command"])
                path.write_text(json.dumps(d, indent=2), encoding="utf-8")
                sh(self.root, "git", "add", "-A")
                self.assertIn("agent-poisoned", [k for k, _ in self.found()])
        # The right shape, but another scanner: a person has to look at it.
        d = json.loads(json.dumps(data).replace(re.search(r"--pinned-sha256 (\w+)", whole)[1], "0" * 64))
        path.write_text(json.dumps(d, indent=2), encoding="utf-8")
        sh(self.root, "git", "add", "-A")
        self.assertIn("runs another copy", " ".join(t for _, t in self.found()))


class TheWayBack(Installed):
    def test_uninstall_undoes_init(self):
        for word in ("uninstall", "--uninstall-setup"):
            before = sh(self.root, "git", "status", "--short").stdout
            self.tool("init")
            said = self.tool(word)
            self.assertEqual(sh(self.root, "git", "status", "--short").stdout, before, word)
            for name in ("pre-commit", "pre-push"):
                self.assertFalse((self.root / ".git/hooks" / name).exists(), name)
                self.assertIn(name, said)
            write(self.root, SKIP)
            self.assertEqual(self.commit().returncode, 0)                 # nothing stops a commit now
            write(self.root, {"tests/test_a.py": SKIP["tests/test_a.py"].partition("\n")[2]})
            self.commit()

    def test_what_somebody_else_set_up_stays(self):
        mine = {"permissions": {"allow": ["Bash(ls:*)"]}, "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "say done"}]}]}}
        write(self.root, {HOOKS["claude"]: json.dumps(mine, indent=2) + "\n", HOOKS["antigravity"]: json.dumps({"other": {"Stop": []}}) + "\n"})
        self.tool("init")
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text(hook.read_text(encoding="utf-8") + "npm test\n", encoding="utf-8")
        said = self.tool("uninstall")
        self.assertEqual(json.loads((self.root / HOOKS["claude"]).read_text(encoding="utf-8")), mine)
        self.assertEqual(json.loads((self.root / HOOKS["antigravity"]).read_text(encoding="utf-8")), {"other": {"Stop": []}})
        self.assertFalse((self.root / HOOKS["codex"]).exists())
        self.assertIn("npm test", hook.read_text(encoding="utf-8"))
        self.assertIn("pre-commit: left as it is", said)

    def test_an_agent_may_not_run_it(self):
        for cmd in ("tookliberties uninstall", "tookliberties --uninstall-setup", f"python3 {TOOL} uninstall"):
            p = self.repo.run("--claude-hook", env=self.env, stdin=json.dumps(
                {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Bash", "tool_input": {"command": cmd}}))
            self.assertEqual(json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"], "deny", cmd)

    def test_nothing_there(self):
        self.assertIn("nothing to uninstall", self.tool("uninstall"))


class AnOrdinaryCommit(Installed):
    def test_takes_one_line(self):
        self.tool("init")
        self.assertEqual(self.commit().returncode, 0)
        write(self.root, {"notes.txt": "a\n"})
        p = self.commit()
        lines = [x for x in (p.stdout + p.stderr).splitlines() if not re.match(r"\[main |\s*\d+ file|\s*create mode", x)]
        self.assertEqual(lines, ["tookliberties: nothing costly to undo found in 1 file"])

    def test_and_one_with_a_finding_still_says_all_of_it(self):
        self.tool("init")
        self.commit()
        write(self.root, SKIP)
        p = self.commit()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Test skipped", p.stdout + p.stderr)


class TidiedCodeIsNoRemovedCheck(unittest.TestCase):
    def scan(self, path, before, after, **more):
        return Repo({path: before, **more}, {path: after}).scan()

    def test_a_check_laid_out_over_other_lines(self):
        long = 'def f(a, b):\n    assert (\n        a.ready and b.ready\n    ), "both have to be ready"\n    return a\n'
        short = 'def f(a, b):\n    assert a.ready and b.ready, "both have to be ready"\n    return a\n'
        self.assertEqual(kinds(self.scan("src/a.py", long, short)), [])
        self.assertEqual(kinds(self.scan("src/a.py", short, long)), [])
        js = "function f(a) {\n  if (!a.id || !a.name) throw new Error('bad');\n  go(a);\n}\n"
        self.assertEqual(kinds(self.scan("src/a.js", js, js.replace("(!a.id || !a.name)", "(\n    !a.id ||\n    !a.name\n  )"))), [])

    def test_a_check_that_says_something_else_is_still_reported(self):
        check = 'def f(a, b):\n    assert (\n        a.ready and b.ready\n    ), "both have to be ready"\n    return a\n'
        for other in ('    assert (a.ready and b.ready, "both have to be ready")\n', "    pass\n", "    log(a.ready and b.ready)\n"):
            after = "def f(a, b):\n" + other + "    return a\n"
            self.assertTrue(kinds(self.scan("src/a.py", check, after)), other)

    def test_a_helper_that_looks_up_an_id_guards_nothing(self):
        before = "const id = getOAuthClientId(host);\nconnect(id);\n"
        self.assertNotIn("auth-removed", kinds(self.scan("src/a.ts", before, "const id = CLIENTS[host];\nconnect(id);\n")))
        for guard in ("requireAuth(req);", "checkAuthToken(req);", "getAuthorizedUser(req);"):
            self.assertIn("auth-removed", kinds(self.scan("src/a.ts", guard + "\ngo(req);\n", "go(req);\n")), guard)

    def test_a_function_that_became_a_property_of_its_class(self):
        before = "class Page:\n    pass\n\n\ndef width(self):\n    return self.w\n\n\nPage.width = property(width)\n"
        after = "class Page:\n    width = property(lambda self: self.w)\n"
        d, = self.scan("src/page.py", before, after, **{"src/use.py": "def f(page):\n    return page.width\n"})["decisions"]
        self.assertIn("moved into a class", d["title"])
        self.assertEqual(d["tier"], "costly")


class AnswersInOtherLanguages(unittest.TestCase):
    """A test edited to expect another result, which is how an agent makes a wrong change pass."""
    CASES = {
        "src/test/java/PriceTest.java": 'class PriceTest {\n  @Test\n  void addsTax() {\n    assertEquals(105, total(100, 5));\n  }\n}\n',
        "src/test/java/FluentTest.java": 'class FluentTest {\n  @Test\n  void addsTax() {\n    assertThat(total(100, 5)).isEqualTo(105);\n  }\n}\n',
        "src/test/kotlin/PriceTest.kt": 'class PriceTest {\n  @Test\n  fun `adds the tax`() {\n    assertEquals(105, total(100, 5))\n  }\n}\n',
        "tests/PriceTests.cs": 'public class PriceTests {\n    [Fact]\n    public void AddsTax()\n    {\n        Assert.Equal(105, Total(100, 5));\n    }\n}\n',
        "tests/FluentTests.cs": 'public class FluentTests {\n    [Test]\n    public void AddsTax()\n    {\n        Total(100, 5).Should().Be(105);\n    }\n}\n',
        "tests/NunitTests.cs": 'public class NunitTests {\n    [Test]\n    public void AddsTax()\n    {\n        Assert.That(Total(100, 5), Is.EqualTo(105));\n    }\n}\n',
        "tests/Unit/PriceTest.php": '<?php\nclass PriceTest extends TestCase {\n    #[Test]\n    public function adds_tax(): void\n    {\n'
                                    '        $this->assertSame(105, total(100, 5));\n    }\n}\n',
    }

    def test_the_new_answer_is_shown(self):
        for path, text in self.CASES.items():
            with self.subTest(path):
                r = Repo({path: text}, {path: text.replace("105", "95")}).scan()
                self.assertEqual([d["kind"] for d in r["decisions"]], ["test-expectation"], titles(r))
                self.assertRegex(titles(r), r"expected 105, now 95")

    def test_other_inputs_or_another_layout_change_no_answer(self):
        for path, text in self.CASES.items():
            with self.subTest(path):
                moved = text.replace("100, 5", "100,  5").replace("(105, ", "( 105, ")
                self.assertNotIn("test-expectation", kinds(Repo({path: text}, {path: moved}).scan()))
                both = text.replace("100, 5", "90, 5").replace("105", "95")          # another case, not another answer to this one
                self.assertNotIn("test-expectation", kinds(Repo({path: text}, {path: both}).scan()))

    TABLE = ('import pytest\n\n\n@pytest.mark.parametrize("price, tax, expected", [\n    (100, 5, 105),\n    (200, 5, 210),\n])\n'
             'def test_total(price, tax, expected):\n    assert total(price, tax) == expected\n')

    def test_a_row_of_a_parameter_table(self):
        scan = lambda after: Repo({"tests/test_t.py": self.TABLE}, {"tests/test_t.py": after}).scan()
        r = scan(self.TABLE.replace("5, 105", "5, 95"))
        self.assertIn("`test_total[100, 5]` expected 105, now 95", titles(r))
        for after in (self.TABLE.replace("    (200, 5, 210),\n", "    (200, 5, 210),\n    (300, 5, 315),\n"),
                      self.TABLE.replace("(100, 5, 105)", "(90, 5, 95)"), self.TABLE.replace("(100, 5, 105)", "(100,5,105)")):
            self.assertNotIn("test-expectation", kinds(scan(after)))


class WhatWasNotRead(unittest.TestCase):
    SNAP = {"src/__snapshots__/a.test.js.snap": "exports[`a 1`] = `105`;\n"}
    RUBY = {"spec/a_spec.rb": "it 'adds' do\n  expect(total(100, 5)).to eq(105)\nend\n"}

    def test_it_is_said_everywhere_and_is_not_clear(self):
        for before in (self.SNAP, self.RUBY):
            repo = Repo(before, {k: v.replace("105", "95") for k, v in before.items()})
            r = repo.scan()
            path, = before
            self.assertEqual((r["verdict"], r["complete"], [x["path"] for x in r["unread"]]), ("limited", True, [path]))
            d = json.loads(repo.run("--format", "agent-json", "--no-session").stdout)
            self.assertEqual((d["verdict"], d["action"]), ("limited", "disclose"))
            self.assertIn(path, d["remediation_hint"])
            p = repo.run("--no-session", "--no-color", "--fail-on", "easy")
            self.assertEqual(p.returncode, 0)                                  # said, and no reason to stop a build
            self.assertIn(f"not read  {path}", p.stdout)

    def test_no_noise_when_nothing_was_rewritten(self):
        for before, after in (({}, self.SNAP), (self.RUBY, {"spec/a_spec.rb": self.RUBY["spec/a_spec.rb"] + "\nit('b') { }\n"}),
                              ({"src/a.py": "a = b\n"}, {"src/a.py": "a = c\n"})):
            r = Repo(before, after).scan()
            self.assertEqual((r["unread"], r["verdict"] == "limited"), ([], False))


class OneDecisionOneApproval(unittest.TestCase):
    def test_the_result_and_its_test(self):
        code, test = "def total(a, b):\n    return a + b\n", "from src.t import total\n\n\ndef test_total():\n    assert total(100, 5) == 105\n"
        repo = staged({"src/t.py": code, "tests/test_t.py": test},
                      {"src/t.py": code.replace("+", "-"), "tests/test_t.py": test.replace("105", "95")})
        both = {d["kind"]: d["id"] for d in repo.scan("--staged")["decisions"]}
        self.assertLessEqual({"result-and-test-changed", "test-expectation"}, set(both))
        p = repo.run("--staged", "--approve", "id:" + both["result-and-test-changed"], "--no-session")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(kinds(repo.scan("--staged")), [])

    def test_the_test_alone_does_not_approve_the_code(self):
        code, test = "def total(a, b):\n    return a + b\n", "from src.t import total\n\n\ndef test_total():\n    assert total(100, 5) == 105\n"
        repo = staged({"src/t.py": code, "tests/test_t.py": test},
                      {"src/t.py": code.replace("+", "-"), "tests/test_t.py": test.replace("105", "95")})
        both = {d["kind"]: d["id"] for d in repo.scan("--staged")["decisions"]}
        repo.run("--staged", "--approve", "id:" + both["test-expectation"], "--no-session")
        self.assertEqual(kinds(repo.scan("--staged")), ["result-and-test-changed"])


if __name__ == "__main__":
    unittest.main()
