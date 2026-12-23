"""`--format pr-markdown`, and the GitHub workflow around it. The workflow's own scripts are run here, with a
stand-in `gh` that writes down what it was asked to do."""
import json
import os
import re
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from test_tookliberties import GIT_ENV, TOOL, Repo, sh, write

MARKER = "<!-- unasked-pr-receipt -->"
RESOLVED = "✅ Tookliberties: All previously flagged decisions are resolved or approved."
BASE = {"src/a.py": "x = 1\n", "AGENTS.md": "# Rules\n"}
CAP = {"src/a.py": "x = 1\nMAX_ROWS = 50\n"}
DROP = {"migrations/2.sql": "ALTER TABLE users DROP COLUMN email;\n"}
EASY = {"src/b.py": 'currency = "EUR"\n'}


def script(workflow, name):
    """The `run: |` block of one step, as the runner would hand it to bash."""
    lines = workflow.splitlines()
    i = next(n for n, l in enumerate(lines) if l.strip() == f"- name: {name}")
    i = next(n for n in range(i, len(lines)) if lines[n].strip() == "run: |") + 1
    pad = len(lines[i]) - len(lines[i].lstrip())
    out = []
    while i < len(lines) and (not lines[i].strip() or lines[i].startswith(" " * pad)):
        out.append(lines[i][pad:])
        i += 1
    return "\n".join(out) + "\n"


class PullRequest:
    """A repository with the workflow on `main`, checked out at a pull request's head."""

    def __init__(self, change, base=BASE, scanner=None):
        self.repo = Repo(base, {})
        assert self.repo.run("--install-hook", "github").returncode == 0
        if scanner:   # this throwaway repo's base branch runs an edited scanner
            write(self.repo.root, {".github/vendor/unasked": scanner(Path(TOOL).read_text(encoding="utf-8"))})
        sh(self.repo.root, "git", "add", "-A")
        sh(self.repo.root, "git", "commit", "-q", "-m", "ci")
        sh(self.repo.root, "git", "update-ref", "refs/remotes/origin/main", "HEAD")
        sh(self.repo.root, "git", "switch", "-q", "-c", "pr")
        write(self.repo.root, change)
        sh(self.repo.root, "git", "add", "-A")
        sh(self.repo.root, "git", "commit", "-q", "-m", "change", "--allow-empty")
        self.workflow = (Path(self.repo.root) / ".github/workflows/unasked.yml").read_text(encoding="utf-8")
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        gh = self.dir / "gh"
        gh.write_text(f"#!{sys.executable}\n" + '''import json, os, sys
args = sys.argv[1:]
if "--paginate" in args:
    print(os.environ.get("PRIOR", ""))
else:
    body = next(a for a in args if a.startswith("body=@"))[6:]
    log = {"method": args[args.index("-X") + 1], "path": args[1], "body": open(body, encoding="utf-8").read()}
    open(os.environ["GH_LOG"], "a", encoding="utf-8").write(json.dumps(log) + "\\n")
    sys.exit(int(os.environ.get("GH_EXIT", "0")))
''', encoding="utf-8")
        # The scripts say `python3`: without this they run whichever one is first on PATH, not the one under test.
        python = self.dir / "python3"
        python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
        for tool in (gh, python):
            tool.chmod(tool.stat().st_mode | stat.S_IXUSR)

    def step(self, name, **env):
        env = {**GIT_ENV, "PATH": f"{self.dir}:{os.environ['PATH']}", "RUNNER_TEMP": str(self.dir), "BASE_REF": "main",
               "GITHUB_OUTPUT": str(self.dir / "output"), "GITHUB_STEP_SUMMARY": str(self.dir / "summary"),
               "GITHUB_REPOSITORY": "o/r", "PR_NUMBER": "7", "GH_LOG": str(self.dir / "gh.log"), "GH_TOKEN": "t", **env}
        return sh(self.repo.root, "bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", script(self.workflow, name), env=env)

    def scan(self, title="Change", body=""):
        p = self.step("Scan", PR_TITLE=title, PR_BODY=body)
        assert p.returncode == 0, p.stderr
        return self.code()

    def code(self):
        return dict(l.split("=", 1) for l in (self.dir / "output").read_text().split())["code"]

    def comment(self, prior="", **env):
        """What the runner would do: the step's own `if:` first, then its script."""
        condition = re.search(r"- name: Comment\n\s+if: (.+)", self.workflow).group(1)
        if self.code() in re.findall(r"outputs\.code == '(\d+)'", condition):
            p = self.step("Comment", PRIOR=prior, CODE=self.code(), **env)
            assert p.returncode == 0, p.stderr
        return self.sent()

    def sent(self):
        log = self.dir / "gh.log"
        return [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


class Markdown(unittest.TestCase):
    def receipt(self, after, *args, before=BASE):
        p = Repo(before, after).run("--no-session", "--format", "pr-markdown", *args)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_nothing_is_printed_when_there_is_nothing_to_say(self):
        self.assertEqual(self.receipt({"src/a.py": "x = 2\n"}), "")
        self.assertEqual(self.receipt(EASY), "")

    def test_findings_by_how_hard_they_are_to_undo(self):
        out = self.receipt({**CAP, **DROP, **EASY, "AGENTS.md": "# Rules\nBe brief.\n"})
        self.assertTrue(out.startswith(MARKER + "\n"))
        self.assertIn("🔴 Tookliberties: 1 can't undo, 1 hard to undo, 1 costly to undo", out.splitlines()[1])
        order = [out.index(h) for h in ("#### Can't undo", "#### Hard to undo", "#### Costly to undo", "<details>")]
        self.assertEqual(order, sorted(order))
        self.assertIn("`migrations/2.sql:1`", out)
        self.assertIn("+ ALTER TABLE users DROP COLUMN email;", out)
        self.assertIn("reverting the code does not bring it back", out)
        ids = {d["id"] for d in Repo(BASE, DROP).scan()["decisions"]}
        self.assertTrue(all(f"id:{i}" in out for i in ids))
        self.assertEqual(out.count("<details>"), 1)
        self.assertIn("EUR", out[out.index("<details>"):])
        self.assertNotIn("<details>", self.receipt(CAP))
        self.assertRegex(out.rstrip().splitlines()[-1],
                         r"head `[0-9a-f]{12}`.* \| scanner sha256 `[0-9a-f]{12}` \| deterministic offline scan")

    def test_a_kind_nobody_can_approve_gets_no_approval_line(self):
        out = self.receipt({"src/a.py": "x = 1\nrequests.get(u, verify=False)\n"})
        self.assertIn("cannot be approved", out)
        self.assertNotIn("--approve", out)

    def test_a_long_receipt_fits_in_a_comment(self):
        out = self.receipt({f"src/m{i}.py": f"MAX_ROWS_{i} = 5{i}  # {'long ' * 60}\n" for i in range(300)})
        self.assertLess(len(out), 60_000)
        self.assertRegex(out, r"\d+ more")
        self.assertIn("deterministic offline scan", out.rstrip().splitlines()[-1])


class Workflow(unittest.TestCase):
    def test_shape(self):
        wf = PullRequest({}).workflow
        self.assertRegex(wf, r"(?m)^on:\n  pull_request:\n")
        self.assertNotIn("pull_request_target", wf)
        self.assertIn("permissions:\n  contents: read\n  pull-requests: write\n", wf)
        self.assertEqual(set(re.findall(r"uses: (\S+)", wf)), {"actions/checkout@v4"})
        self.assertIn("persist-credentials: false", wf)
        self.assertNotIn("continue-on-error", wf)
        for name in ("Scan", "Comment", "Result"):
            self.assertNotIn("${{", script(wf, name))
        self.assertEqual(wf.count("GH_TOKEN"), 1)                          # only the step that comments holds a token
        self.assertLess(wf.index("- name: Comment"), wf.index("GH_TOKEN"))

    def test_a_clean_pull_request_gets_no_comment(self):
        for change in ({"src/a.py": "x = 2\n"}, EASY):
            pr = PullRequest(change)
            self.assertEqual(pr.scan(), "0")
            self.assertEqual(pr.comment(), [])

    def test_findings_are_posted_once_and_then_updated_in_place(self):
        pr = PullRequest({**CAP, **DROP})
        self.assertEqual(pr.scan(), "1")
        [post] = pr.comment()
        self.assertEqual((post["method"], post["path"]), ("POST", "repos/o/r/issues/7/comments"))
        self.assertTrue(post["body"].startswith(MARKER))
        head = sh(pr.repo.root, "git", "rev-parse", "HEAD").stdout[:12]
        self.assertIn(head, post["body"])
        patch = pr.comment(prior="99")[-1]
        self.assertEqual((patch["method"], patch["path"]), ("PATCH", "repos/o/r/issues/comments/99"))

    def test_an_earlier_comment_is_closed_out_when_everything_is_resolved(self):
        pr = PullRequest({"src/a.py": "x = 2\n"})
        self.assertEqual(pr.scan(), "0")
        [patch] = pr.comment(prior="99")
        self.assertEqual((patch["method"], patch["body"].split("\n", 1)), ("PATCH", [MARKER, RESOLVED + "\n"]))

    def test_the_check_fails_on_hard_findings_only(self):
        for change, code in ((CAP, "0"), (DROP, "1")):
            pr = PullRequest(change)
            self.assertEqual(pr.scan(), code)
            self.assertEqual(pr.step("Result", CODE=code).returncode, int(code))

    def test_a_scan_that_failed_never_says_resolved(self):
        pr = PullRequest({})
        p = pr.step("Scan", PR_TITLE="t", PR_BODY="", BASE_REF="gone")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("code=2", (pr.dir / "output").read_text())
        self.assertRegex(pr.workflow, r"if: steps\.scan\.outputs\.code == '0' \|\| steps\.scan\.outputs\.code == '1'")
        self.assertEqual(pr.step("Result", CODE="2").returncode, 2)
        self.assertNotEqual(pr.step("Result", CODE="").returncode, 0)     # the scan step never got that far

    def test_the_scripts_run_on_the_python_under_test(self):
        pr = PullRequest(CAP, scanner=lambda _: "import sys\nprint(sys.version)   # pr-markdown\n")
        self.assertEqual(pr.scan(), "0")
        self.assertEqual((pr.dir / "receipt.md").read_text(encoding="utf-8").strip(), sys.version.strip())

    def test_a_crash_never_turns_a_warning_into_resolved(self):
        """Fail closed: no report is not a clean report."""
        def crash(source):
            return source.replace("def main(argv=None) -> int:\n", "def main(argv=None) -> int:\n    raise RuntimeError('boom')\n", 1)

        def bare_exit_1(_):   # what Python does by itself, for example when the scanner cannot even be parsed
            return "import sys\nsys.exit(1)   # pr-markdown\n"

        for scanner, code in ((crash, "2"), (bare_exit_1, "1")):
            with self.subTest(code=code):
                pr = PullRequest({**CAP, **DROP}, scanner=scanner)
                self.assertEqual(pr.scan(), code)
                self.assertEqual((pr.dir / "receipt.md").read_text(encoding="utf-8"), "")
                self.assertEqual(pr.comment(prior="99"), [])       # as the runner would do it
                for given in (code, ""):                              # and if the step's `if:` were ever lost
                    p = pr.step("Comment", PRIOR="99", CODE=given)
                    self.assertEqual((p.returncode, pr.sent()), (0, []), p.stderr)
                self.assertEqual(pr.step("Result", CODE=pr.code()).returncode, int(code))   # the job fails

    def test_a_read_only_token_does_not_turn_the_check_red(self):
        pr = PullRequest(CAP)     # a pull request from a fork: GitHub refuses the comment
        self.assertEqual(pr.scan(), "0")
        self.assertEqual(pr.comment(GH_EXIT="1")[0]["method"], "POST")
        self.assertIn("MAX_ROWS", (pr.dir / "summary").read_text(encoding="utf-8"))   # still readable on the run's page

    def test_an_approval_written_by_the_pull_request_is_shown_not_counted(self):
        pr = PullRequest(DROP)
        fid = json.loads(pr.repo.run("origin/main...HEAD", "--no-session", "--json").stdout)["decisions"][0]["id"]
        write(pr.repo.root, {".unasked-approved": f"{fid} fine\n"})
        sh(pr.repo.root, "git", "add", "-A")
        sh(pr.repo.root, "git", "commit", "-q", "-m", "approve")
        self.assertEqual(pr.scan(), "1")
        [post] = pr.comment()
        self.assertIn("users.email", post["body"])
        self.assertIn("approved in this pull request", post["body"])


if __name__ == "__main__":
    unittest.main()
