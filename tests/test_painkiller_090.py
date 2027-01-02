"""Tests for v0.9.0 painkiller upgrades:
1. First-run precision (test-fixture secrets, backwards-compatible optional params, --recent additive migrations,
   Rust/TS/Go alpha-renamed helper extraction + adversarial fail-closed checks).
2. Sparse causal proof traces (PROVEN_REFUSAL_PRESERVED, PROVEN_GUARD_BYPASSED, UNPROVABLE_INDIRECTION, CausalSlice).
3. Zero-ceremony UX & adversarial security boundaries (zero-arg clean/dirty TTY, interactive `tookliberties approve`,
   PR-native `/tookliberties approve` in `action.yml`, and `tookliberties self update` with SHA-256 verification).
"""
import atexit
import hashlib
import json
import os
import pty
import re
import select
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import importlib.machinery
import importlib.util
from test_pr_receipt import BASE as PR_BASE, DROP as PR_DROP, MARKER, RESOLVED, script
from test_tookliberties import GIT_ENV, TOOL, Repo, sh, write

_loader = importlib.machinery.SourceFileLoader("tookliberties_mod", TOOL)
_spec = importlib.util.spec_from_loader("tookliberties_mod", _loader)
mod = importlib.util.module_from_spec(_spec)
sys.modules["tookliberties_mod"] = mod
_loader.exec_module(mod)

ROOT = Path(TOOL).parent
ACTION = (ROOT / "action.yml").read_text(encoding="utf-8")


def _run_in_pty(cwd: str, argv: list, keystrokes: bytes = b"", env: dict = None, timeout: float = 15.0):
    """Run `[sys.executable, *argv]` attached to a real pseudo-terminal (stdin & stdout are TTYs)."""
    master_fd, slave_fd = pty.openpty()
    run_env = {**os.environ, **GIT_ENV, **(env or {})}
    proc = subprocess.Popen(
        [sys.executable, *argv],
        cwd=cwd,
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        env=run_env,
        close_fds=True,
    )
    os.close(slave_fd)
    out = bytearray()
    sent = False
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            rlist, _, _ = select.select([master_fd], [], [], 0.05)
            if rlist:
                try:
                    chunk = os.read(master_fd, 4096)
                except OSError:
                    chunk = b""
                if chunk:
                    out.extend(chunk)
                    if keystrokes and not sent and (b"[y] approve" in out or b"quit:" in out):
                        os.write(master_fd, keystrokes)
                        sent = True
            if proc.poll() is not None:
                # Drain remaining PTY output
                while True:
                    r2, _, _ = select.select([master_fd], [], [], 0.02)
                    if not r2:
                        break
                    try:
                        c2 = os.read(master_fd, 4096)
                    except OSError:
                        break
                    if not c2:
                        break
                    out.extend(c2)
                break
        else:
            proc.kill()
            proc.wait()
            raise AssertionError(f"PTY process timed out. Output so far:\n{out.decode('utf-8', 'replace')}")
    finally:
        try:
            os.close(master_fd)
        except OSError:
            pass
    return proc.returncode, out.decode("utf-8", "replace")


class TestFirstRunPrecision(unittest.TestCase):
    def test_dummy_test_fixture_secrets_silent_while_real_keys_fire(self):
        dummy_jwt = (
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
            "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIn0."
            "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
        )
        repo = Repo(
            {"src/app.py": "x = 1\n"},
            {
                "tests/test_docs_grep.py": (
                    'def test_redaction():\n'
                    '    raw = "escrow key AKIAABCDEFGHIJKLMNOP"\n'
                    '    assert "[REDACTED]" in scrub(raw)\n'
                ),
                "tests/test_jwt_fixture.py": f'JWT = "{dummy_jwt}"\n',
                "tests/test_pem_redaction.py": (
                    'def test_pem_scrub():\n'
                    '    sample = "-----BEGIN RSA PRIVATE KEY-----\\nMIIBOgIBAAJBA...\\n"\n'
                    '    assert "REDACTED" in redact_pem(sample)\n'
                ),
            },
        )
        decisions = repo.scan()["decisions"]
        self.assertEqual([d for d in decisions if d["tier"] in ("cant", "hard")], [])

        # High-entropy live-shaped key in tests WITHOUT redaction assertion MUST still fire CAN'T UNDO
        live_in_test = Repo(
            {},
            {"tests/test_pay.py": 'STRIPE = "sk_live_' + "4eC39HqLyjWDarjtT1zdp7dc9Xk2" + '"\n'},
        ).scan()["decisions"]
        self.assertTrue(any(d["kind"] == "secret-committed" and d["tier"] == "cant" for d in live_in_test), live_in_test)

        # Even sequential AWS key outside test files MUST still fire CAN'T UNDO
        prod_seq = Repo({}, {"src/config.py": 'AWS_KEY = "AKIAABCDEFGHIJKLMNOP"\n'}).scan()["decisions"]
        self.assertTrue(any(d["kind"] == "secret-committed" and d["tier"] == "cant" for d in prod_seq), prod_seq)

    def test_backwards_compatible_optional_signature_additions(self):
        before = {
            "src/runner.py": (
                "def run_tool(cmd: list[str], timeout: int) -> str:\n"
                "    return ''\n\n"
                "def break_me(a: int, b: int) -> int:\n"
                "    return a + b\n"
            ),
            "src/client.ts": (
                "export function fetchItems(url: string, limit: number): Promise<void> {\n"
                "  return Promise.resolve();\n"
                "}\n"
            ),
            "src/caller.py": (
                "from runner import run_tool, break_me\n"
                "run_tool(['ls'], 5)\n"
                "break_me(1, 2)\n"
            ),
        }
        after_safe = {
            "src/runner.py": (
                "def run_tool(\n"
                "    cmd: list[str],\n"
                "    timeout: int,\n"
                "    env: dict[str, str] | None = None,\n"
                "     extra_headers: tuple[str, ...] = (),\n"
                ") -> str:\n"
                "    return ''\n\n"
                "def break_me(a: int, b: int) -> int:\n"
                "    return a + b\n"
            ),
            "src/client.ts": (
                "export function fetchItems(url: string, limit: number, signal: AbortSignal | null = null): Promise<void> {\n"
                "  return Promise.resolve();\n"
                "}\n"
            ),
            "src/caller.py": before["src/caller.py"],
        }
        safe_res = Repo(before, after_safe).scan()["decisions"]
        sig_safe = [d for d in safe_res if d["kind"] == "signature-changed"]
        self.assertTrue(all(d["tier"] == "costly" for d in sig_safe), sig_safe)

        # Breaking edits (removed param, reordered params, appended required param without default) MUST stay HARD
        for bad_line in (
            "def break_me(b: int) -> int:\n",
            "def break_me(b: int, a: int) -> int:\n",
            "def break_me(a: int, b: int, c: int) -> int:\n",
        ):
            with self.subTest(bad_line=bad_line.strip()):
                after_bad = {
                    **before,
                    "src/runner.py": before["src/runner.py"].replace("def break_me(a: int, b: int) -> int:\n", bad_line),
                }
                decs = Repo(before, after_bad).scan()["decisions"]
                self.assertTrue(
                    any(d["kind"] == "signature-changed" and d["tier"] == "hard" for d in decs),
                    decs,
                )

    def test_additive_vs_destructive_migrations_in_recent(self):
        repo = Repo({"src/app.py": "x = 1\n"}, {})
        # Commit 1: routine additive CREATE TABLE + nullable ADD COLUMN + NOT NULL DEFAULT
        write(
            repo.root,
            {
                "migrations/001_init.sql": (
                    "CREATE TABLE widgets (id BIGSERIAL PRIMARY KEY, title TEXT);\n"
                    "ALTER TABLE widgets ADD COLUMN summary TEXT;\n"
                    "ALTER TABLE widgets ADD COLUMN enabled BOOLEAN NOT NULL DEFAULT true;\n"
                )
            },
        )
        sh(repo.root, "git", "add", "-A")
        sh(repo.root, "git", "commit", "-q", "-m", "feat: add widgets schema")

        p1 = repo.run("--recent", "5", "--json")
        self.assertEqual(p1.returncode, 0, p1.stderr)
        rec1 = json.loads(p1.stdout)
        self.assertEqual(rec1["commits_with_decisions"], 0, rec1)

        # Commit 2: NOT NULL column WITHOUT default -> breaking migration, MUST show in --recent
        write(
            repo.root,
            {"migrations/002_strict.sql": "ALTER TABLE widgets ADD COLUMN owner_id BIGINT NOT NULL;\n"},
        )
        sh(repo.root, "git", "add", "-A")
        sh(repo.root, "git", "commit", "-q", "-m", "update widgets")

        # Commit 3: DROP COLUMN -> destructive, MUST show in --recent as CAN'T UNDO
        write(
            repo.root,
            {"migrations/003_drop.sql": "ALTER TABLE widgets DROP COLUMN summary;\n"},
        )
        sh(repo.root, "git", "add", "-A")
        sh(repo.root, "git", "commit", "-q", "-m", "cleanup")

        rec2 = json.loads(repo.run("--recent", "5", "--json").stdout)
        kinds = [(d["kind"], d["tier"]) for c in rec2["commits"] for d in c["decisions"]]
        self.assertIn(("data-destroyed", "cant"), kinds)
        self.assertIn(("schema-added", "hard"), kinds)
        self.assertEqual(rec2["commits_with_decisions"], 2)

    def test_rust_helper_extraction_with_alpha_renaming_and_adversarial_fail_closed(self):
        filler = "\n".join(f"fn keep_{i}() -> usize {{ {i} }}" for i in range(8))
        before = f"""
const MAGIC: u32 = 0x0403_4b50;

{filler}

pub fn extract(entry: &Entry, buffer: &[u8], out: &mut dyn Write) -> Result<()> {{
    if buffer.len() < 30 || le32(&buffer, 0) != MAGIC {{
        return Err(Error::Malformed);
    }}
    if le16(&buffer, 8) != entry.method {{
        return Err(Error::MethodMismatch);
    }}
    let payload = Vec::with_capacity(entry.size);
    out.write_all(&buffer[30..])?;
    Ok(())
}}
"""
        safe_after = f"""
const LOCAL_HEADER: usize = 30;
const MAGIC: u32 = 0x0403_4b50;

fn local_header(data: &[u8], item: &Entry) -> Result<usize> {{
    if data.len() < LOCAL_HEADER || le32(data, 0) != MAGIC {{
        return Err(Error::Malformed);
    }}
    if le16(data, 8) != item.method {{
        return Err(Error::MethodMismatch);
    }}
    Ok(LOCAL_HEADER)
}}

{filler}

pub fn extract(entry: &Entry, buffer: &[u8], out: &mut dyn Write) -> Result<()> {{
    let start = local_header(&buffer, entry)?;
    let payload = Vec::with_capacity(entry.size);
    out.write_all(&buffer[start..])?;
    Ok(())
}}
"""
        decs = Repo({"src/extract.rs": before}, {"src/extract.rs": safe_after}).scan()["decisions"]
        self.assertEqual(len(decs), 2)
        self.assertTrue(all(d["tier"] == "costly" for d in decs), decs)
        self.assertTrue(all(d["causal_proof"]["verdict"] == "PROVEN_REFUSAL_PRESERVED" for d in decs), decs)

        # Adversarial 1: Weakened comparator (`< LOCAL_HEADER` -> `<= 28`)
        weak_cmp = safe_after.replace("data.len() < LOCAL_HEADER", "data.len() <= 28")
        d_cmp = Repo({"src/extract.rs": before}, {"src/extract.rs": weak_cmp}).scan()["decisions"]
        self.assertTrue(any(d["tier"] == "hard" and d["kind"] == "validation-removed" for d in d_cmp), d_cmp)

        # Adversarial 2: Dropped error return at call site (`let _ = local_header(...)`)
        drop_err = safe_after.replace("let start = local_header(&buffer, entry)?;", "let _ = local_header(&buffer, entry);\n    let start = 30;")
        d_err = Repo({"src/extract.rs": before}, {"src/extract.rs": drop_err}).scan()["decisions"]
        self.assertTrue(all(d["tier"] == "hard" for d in d_err if d["kind"] == "validation-removed"), d_err)

        # Adversarial 3: Guard moved AFTER untrusted allocation / write
        reordered = safe_after.replace(
            "    let start = local_header(&buffer, entry)?;\n    let payload = Vec::with_capacity(entry.size);\n    out.write_all(&buffer[start..])?;",
            "    let payload = Vec::with_capacity(entry.size);\n    out.write_all(&buffer[30..])?;\n    let _start = local_header(&buffer, entry)?;",
        )
        d_ord = Repo({"src/extract.rs": before}, {"src/extract.rs": reordered}).scan()["decisions"]
        self.assertTrue(all(d["tier"] == "hard" for d in d_ord if d["kind"] == "validation-removed"), d_ord)


class TestSparseCausalProofs(unittest.TestCase):
    def test_route_table_proof_and_causal_slice_hashes(self):
        before = """
class Api:
    def _may(self):
        return bool(self.token)

    def _static(self):
        return self.serve()

    def dispatch(self, path):
        if path == "/static":
            if not self._may():
                raise PermissionError(401, "missing key")
            if self._static():
                return
        self.reply_not_found()
"""
        after = """
OPEN, KEY = 0, 1

class Api:
    def _guard(self, need):
        if need >= KEY and not self._may():
            raise PermissionError(401, "missing key")

    def _may(self):
        return bool(self.token)

    def _static(self):
        return self.serve()

    def dispatch(self, path):
        for pat, level, route_fn in ROUTES:
            if pat == path:
                self._guard(level)
                if route_fn(self):
                    return
        self.reply_not_found()

ROUTES = (("/static", KEY, Api._static),)
"""
        repo = Repo({"bin/api.py": before}, {"bin/api.py": after})
        # Inspect internal CausalSlice objects directly via module API as well as JSON
        p = repo.run("--no-session", "--json")
        decs = json.loads(p.stdout)["decisions"]
        auth = [d for d in decs if d["kind"] == "auth-removed"]
        self.assertEqual(len(auth), 1)
        self.assertEqual(auth[0]["tier"], "costly")
        self.assertEqual(auth[0]["causal_proof"]["verdict"], "PROVEN_REFUSAL_PRESERVED")
        self.assertIn("_guard(KEY=1)", auth[0]["causal_proof"]["trace"])

        # Verify CausalSlice structure & sha256 integrity
        old_cwd = os.getcwd()
        try:
            os.chdir(repo.root)
            ch, _ = mod.change_from_git("")
            findings = [f for f in mod.detect(ch) if f.kind == "auth-removed"]
        finally:
            os.chdir(old_cwd)
        self.assertEqual(len(findings), 1)
        proof = findings[0].causal_proof
        self.assertIsNotNone(proof)
        self.assertGreaterEqual(len(proof.slices), 1)
        raw_file = (Path(repo.root) / "bin/api.py").read_bytes()
        for sl in proof.slices:
            self.assertEqual(sl.path, "bin/api.py")
            self.assertLess(sl.start_byte, sl.end_byte)
            self.assertLessEqual(sl.start_line, sl.end_line)
            self.assertTrue(sl.symbol)
            chunk = raw_file[sl.start_byte:sl.end_byte]
            self.assertEqual(hashlib.sha256(chunk).hexdigest(), sl.sha256)

    def test_direct_call_guard_open_silent_bypass_caught(self):
        before = """
class Handler:
    def _handle(self):
        if not self._may():
            raise PermissionError(401)
        return self.work()
"""
        after = """
OPEN = 0
KEY = 1

class Handler:
    def _guard(self, need):
        if need >= KEY and not self._may():
            raise PermissionError(401)

    def _handle(self):
        self._guard(OPEN)
        return self.work()
"""
        decs = Repo({"api.py": before}, {"api.py": after}).scan()["decisions"]
        auth = [d for d in decs if d["kind"] == "auth-removed"]
        self.assertEqual(len(auth), 1)
        self.assertEqual(auth[0]["tier"], "hard")
        self.assertEqual(auth[0]["causal_proof"]["verdict"], "PROVEN_GUARD_BYPASSED")
        self.assertIn("need >= KEY false (0 vs 1)", auth[0]["causal_proof"]["trace"])

    def test_cross_file_safe_weakened_and_hop_budget_fail_closed(self):
        api_before = """
def get_admin_report(request):
    if request.user.role != "admin":
        raise PermissionError(403, "admin required")
    return build_report(request)
"""
        guards_py = """
OPEN = 0
ADMIN = 10

def require_role(req, level):
    if level >= ADMIN and req.user.role != "admin":
        raise PermissionError(403, "admin required")
"""
        api_safe = """
from security.guards import require_role, ADMIN

def get_admin_report(request):
    require_role(request, ADMIN)
    return build_report(request)
"""
        api_weak = """
from security.guards import require_role, OPEN

def get_admin_report(request):
    require_role(request, OPEN)
    return build_report(request)
"""
        d_safe = Repo({"api.py": api_before}, {"api.py": api_safe, "security/guards.py": guards_py}).scan()["decisions"]
        self.assertEqual(d_safe[0]["tier"], "costly")
        self.assertEqual(d_safe[0]["causal_proof"]["verdict"], "PROVEN_REFUSAL_PRESERVED")

        d_weak = Repo({"api.py": api_before}, {"api.py": api_weak, "security/guards.py": guards_py}).scan()["decisions"]
        self.assertEqual(d_weak[0]["tier"], "hard")
        self.assertEqual(d_weak[0]["causal_proof"]["verdict"], "PROVEN_GUARD_BYPASSED")

        # Exceeding max 3 hops (`get_admin_report -> hop1 -> hop2 -> hop3 -> require_role`) MUST fail closed as HARD!
        deep_chain = """
from security.guards import require_role, ADMIN

def hop3(req):
    return require_role(req, ADMIN)

def hop2(req):
    return hop3(req)

def hop1(req):
    return hop2(req)

def get_admin_report(request):
    hop1(request)
    return build_report(request)
"""
        d_deep = Repo({"api.py": api_before}, {"api.py": deep_chain, "security/guards.py": guards_py}).scan()["decisions"]
        self.assertEqual(d_deep[0]["tier"], "hard")
        self.assertEqual(d_deep[0]["causal_proof"]["verdict"], "UNPROVABLE_INDIRECTION")


class ActionWithComments:
    """Harness running `action.yml` steps against a mock `gh` supporting PR comments, collaborator permissions, and `issue_comment`."""

    def __init__(self, change, base=PR_BASE):
        self.temp = tempfile.TemporaryDirectory()
        atexit.register(self.temp.cleanup)
        self.dir = Path(self.temp.name).resolve()
        self.server = self.dir / "server"
        self.repo = self.server / "o" / "r.git"
        self.repo.mkdir(parents=True)
        git = lambda *a: sh(str(self.repo), "git", *a)
        git("init", "-q", "-b", "main")
        git("config", "uploadpack.allowAnySHA1InWant", "true")
        write(str(self.repo), base)
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        self.base = git("rev-parse", "HEAD").stdout.strip()
        git("switch", "-q", "-c", "pr")
        write(str(self.repo), change)
        git("add", "-A")
        git("commit", "-q", "--allow-empty", "-m", "change")
        self.head = git("rev-parse", "HEAD").stdout.strip()

        self.state_file = self.dir / "gh_state.json"
        self.comments, self.clock, self.into = [], 0, "main"
        self.permissions = {}   # login -> {"permission": ..., "user": {"type": ...}}
        self._save_state()

        self.bin = self.dir / "bin"
        self.bin.mkdir()
        gh_code = f"""#!{sys.executable}
import json, os, subprocess, sys
args = sys.argv[1:]
state = json.loads(open({str(self.state_file)!r}, encoding="utf-8").read())
path = next((a for a in args[1:] if not a.startswith("-") and "/" in a), "")
if "/compare/" in path:
    print(state["merge_base"])
elif path.endswith("/pulls/7"):
    print(json.dumps({{"number": 7, "title": "PR", "body": "", "base": {{"sha": state["base"], "ref": state["into"]}}, "head": {{"sha": state["head"]}}}}))
elif "/collaborators/" in path and path.endswith("/permission"):
    login = path.split("/collaborators/")[1].split("/")[0]
    if login not in state["permissions"]:
        sys.exit(1)
    print(json.dumps(state["permissions"][login]))
elif "--paginate" in args:
    jq_idx = args.index("--jq") + 1 if "--jq" in args else 0
    if jq_idx:
        # Locate prior github-actions[bot] receipt comment ID
        ids = [str(c["id"]) for c in state["comments"]
               if (c.get("user") or {{}}).get("login") == "github-actions[bot]"
               and str(c.get("body") or "").startswith("<!-- unasked-pr-receipt -->")]
        print("\\n".join(ids))
    else:
        print(json.dumps(state["comments"]))
else:
    state["clock"] += 1
    now = "2026-12-30T12:%02d:%02dZ" % divmod(state["clock"], 60)
    method = args[args.index("-X") + 1] if "-X" in args else "POST"
    body_arg = next(a for a in args if a.startswith("body=@"))[6:]
    body_txt = open(body_arg, encoding="utf-8").read()
    if method == "PATCH":
        cid = int(path.rsplit("/", 1)[1])
        for c in state["comments"]:
            if int(c["id"]) == cid:
                c["body"], c["updated_at"] = body_txt, now
    else:
        cid = max([int(c["id"]) for c in state["comments"]] or [90]) + 1
        state["comments"].append({{"id": cid, "user": {{"login": "github-actions[bot]", "type": "Bot"}},
                                   "body": body_txt, "created_at": now, "updated_at": now}})
    open({str(self.state_file)!r}, "w", encoding="utf-8").write(json.dumps(state))
"""
        write(str(self.bin), {"gh": gh_code, "python3": f'#!/bin/sh\nexec "{sys.executable}" "$@"\n'})
        for tool in self.bin.iterdir():
            tool.chmod(tool.stat().st_mode | stat.S_IXUSR)
        (self.dir / "tmp").mkdir()

    def _save_state(self):
        self.state_file.write_text(
            json.dumps(
                {
                    "base": self.base,
                    "head": self.head,
                    "merge_base": self.base,
                    "comments": self.comments,
                    "permissions": self.permissions,
                    "clock": self.clock,
                    "into": self.into,
                }
            ),
            encoding="utf-8",
        )

    def _reload_state(self):
        st = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.comments, self.clock = st["comments"], st["clock"]

    def push_commit(self, files, message="next", commit_date=None):
        write(str(self.repo), files)
        sh(str(self.repo), "git", "add", "-A")
        env = dict(GIT_ENV)
        if commit_date:
            env["GIT_AUTHOR_DATE"] = commit_date
            env["GIT_COMMITTER_DATE"] = commit_date
        sh(str(self.repo), "git", "commit", "-q", "--allow-empty", "-m", message, env=env)
        self.head = sh(str(self.repo), "git", "rev-parse", "HEAD").stdout.strip()
        self._save_state()

    def add_comment(self, login, body, utype="User", assoc="MEMBER"):
        self.clock += 1
        now = "2026-12-30T12:%02d:%02dZ" % divmod(self.clock, 60)
        cid = max([int(c["id"]) for c in self.comments] or [100]) + 1
        c = {
            "id": cid,
            "user": {"login": login, "type": utype},
            "author_association": assoc,
            "body": body,
            "created_at": now,
            "updated_at": now,
        }
        self.comments.append(c)
        self._save_state()
        return c

    def run_action(self, event, fail_on="hard", is_issue_comment=False):
        self._save_state()
        ev_file = self.dir / "event.json"
        ev_file.write_text(json.dumps(event), encoding="utf-8")
        out_data = {}

        def run_step(name, **extra_env):
            out_file = self.dir / "output"
            out_file.write_text("", encoding="utf-8")
            env = {
                **GIT_ENV,
                "PATH": f"{self.bin}:{os.environ['PATH']}",
                "RUNNER_TEMP": str(self.dir / "tmp"),
                "GITHUB_OUTPUT": str(out_file),
                "GITHUB_STEP_SUMMARY": str(self.dir / "summary"),
                "GITHUB_REPOSITORY": "o/r",
                "GITHUB_SERVER_URL": f"file://{self.server}",
                "GITHUB_ACTION_PATH": str(ROOT),
                "GITHUB_EVENT_PATH": str(ev_file),
                "GIT_CONFIG_GLOBAL": os.devnull,
                **extra_env,
            }
            p = sh(str(self.dir), "bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", script(ACTION, name), env=env)
            for ln in out_file.read_text(encoding="utf-8").splitlines():
                if "=" in ln:
                    k, v = ln.split("=", 1)
                    out_data[k] = v
            return p

        pr_num = "" if is_issue_comment else "7"
        b_sha = "" if is_issue_comment else self.base
        h_sha = "" if is_issue_comment else self.head
        p_fetch = run_step("Fetch", GH_TOKEN="t0ken", PR_NUMBER=pr_num, BASE_SHA=b_sha, HEAD_SHA=h_sha)
        assert p_fetch.returncode == 0, p_fetch.stderr
        eff_pr = out_data.get("pr_number") or pr_num
        if eff_pr:
            p_scan = run_step(
                "Scan",
                DIR=out_data.get("dir", ""),
                RANGE=out_data.get("range", ""),
                PR_APPROVALS=out_data.get("pr_approvals", ""),
                COMMENT_ON="hard",
                FAIL_ON=fail_on,
            )
            assert p_scan.returncode == 0, p_scan.stderr
            if out_data.get("code") in ("0", "1"):
                p_c = run_step(
                    "Comment",
                    GH_TOKEN="t0ken",
                    PR_NUMBER=eff_pr,
                    CODE=out_data["code"],
                    APPROVAL_STATE=out_data.get("approval_state", ""),
                )
                assert p_c.returncode == 0, p_c.stderr
            if fail_on:
                p_res = run_step("Result", CODE=out_data.get("code", "2"))
                self._reload_state()
                return p_res.returncode == 0, out_data
        self._reload_state()
        return True, out_data


class TestZeroCeremonyUX(unittest.TestCase):
    def test_zero_arg_clean_vs_dirty_pty_and_non_tty_preserved(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {})
        # Clean repo in an interactive PTY -> runs `--recent 10` with crisp header
        rc_clean, out_clean = _run_in_pty(repo.root, [TOOL])
        self.assertEqual(rc_clean, 0, out_clean)
        self.assertIn("working tree clean — auditing last 10 commits", out_clean)
        self.assertIn("scanned 1 commit", out_clean)

        # Non-interactive clean repo -> preserves exact v0.8.0 behavior (`the last commit (nothing uncommitted)`)
        p_non_tty = repo.run("--no-color")
        self.assertEqual(p_non_tty.returncode, 0)
        self.assertNotIn("working tree clean — auditing last 10 commits", p_non_tty.stdout)
        self.assertIn("the last commit (nothing uncommitted)", p_non_tty.stdout)

        # Dirty repo in an interactive PTY -> scans uncommitted changes immediately
        write(repo.root, {"src/a.py": "x = 1\nMAX_ITEMS = 250\n"})
        rc_dirty, out_dirty = _run_in_pty(repo.root, [TOOL])
        self.assertEqual(rc_dirty, 0, out_dirty)
        self.assertNotIn("working tree clean — auditing last 10 commits", out_dirty)
        self.assertIn("uncommitted changes", out_dirty)
        self.assertIn("MAX_ITEMS", out_dirty)

    def test_interactive_approve_tty_requirement_and_pty_flow(self):
        repo = Repo({"src/a.py": "x = 1\n"}, {"migrations/02_drop.sql": "ALTER TABLE accounts DROP COLUMN legacy_code;\n"})

        # Adversarial: piped stdin (`echo y | tookliberties approve`) MUST fail closed immediately!
        p_piped = subprocess.run(
            [sys.executable, TOOL, "approve"],
            cwd=repo.root,
            input="y\nlgtm\n",
            capture_output=True,
            text=True,
            env={**os.environ, **GIT_ENV},
        )
        self.assertNotEqual(p_piped.returncode, 0)
        self.assertIn("an agent cannot approve its own changes", p_piped.stderr)
        self.assertFalse((Path(repo.root) / ".unasked-approved").exists())

        # Even if stdin IS a PTY, piped stdout (`tookliberties approve | cat`) MUST also fail closed!
        m_fd, s_fd = pty.openpty()
        try:
            p_half = subprocess.run(
                [sys.executable, TOOL, "approve"],
                cwd=repo.root,
                stdin=s_fd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env={**os.environ, **GIT_ENV},
            )
            self.assertNotEqual(p_half.returncode, 0)
            self.assertIn("an agent cannot approve its own changes", p_half.stderr)
        finally:
            os.close(s_fd)
            os.close(m_fd)

        # Real interactive PTY: 1-keystroke `y` + plain-English reason records approval & prints trailer workflow
        rc_ok, out_ok = _run_in_pty(repo.root, [TOOL, "approve"], keystrokes=b"ybackfilled in #412\n")
        self.assertEqual(rc_ok, 0, out_ok)
        self.assertIn("DROP COLUMN legacy_code", out_ok)
        self.assertIn("Unasked-Approved:", out_ok)
        self.assertTrue((Path(repo.root) / ".unasked-approved").is_file())
        self.assertIn("backfilled in #412", (Path(repo.root) / ".unasked-approved").read_text(encoding="utf-8"))
        # Gate `--fail-on hard` now passes because the human TTY approval also ratified locally
        self.assertEqual(repo.run("--no-session", "--fail-on", "hard").returncode, 0)

    def test_pretooluse_blocks_agent_approve_and_self_update(self):
        # Verify the removed production env-var escape hatch does not exist anywhere in tookliberties
        self.assertNotIn("RELEASE_BASE_URL", Path(TOOL).read_text(encoding="utf-8"))
        for cmd in (
            "tookliberties approve",
            "python3 ./tookliberties approve --staged",
            "tookliberties self update",
            "./tookliberties self update --version-target v0.9.0",
        ):
            with self.subTest(cmd=cmd):
                reason = mod._pre_tool_block_reason(
                    {"tool_name": "Bash", "tool_input": {"command": cmd}},
                    ROOT.as_posix(),
                    lambda: None,
                )
                self.assertTrue(reason, f"Expected PreToolUse to block: {cmd}")

    def test_pr_comment_approvals_fail_closed_and_invalidate_on_new_push(self):
        harness = ActionWithComments(PR_DROP)
        harness.permissions = {
            "alice": {"permission": "write", "user": {"type": "User"}},
            "bob-read": {"permission": "read", "user": {"type": "User"}},
            "ci-helper": {"permission": "write", "user": {"type": "Bot"}},
        }
        pr_event = {
            "pull_request": {
                "number": 7,
                "title": "Cleanup",
                "body": "",
                "base": {"sha": harness.base, "ref": "main"},
                "head": {"sha": harness.head},
            }
        }
        # Initial PR run fails `--fail-on hard` and posts receipt with finding ID
        green, _ = harness.run_action(pr_event, fail_on="hard")
        self.assertFalse(green)
        bot_body = harness.comments[-1]["body"]
        fid = re.search(r"id:([0-9a-f]+)", bot_body).group(1)

        # Adversarial 1: Bot account with write permission comments `/tookliberties approve all ok` -> MUST fail closed
        c_bot = harness.add_comment("ci-helper", "/tookliberties approve all automated ok", utype="Bot", assoc="COLLABORATOR")
        ic_bot = {"action": "created", "issue": {"number": 7, "title": "Cleanup", "body": "", "pull_request": {"url": "x"}}, "comment": c_bot}
        green_bot, _ = harness.run_action(ic_bot, fail_on="hard", is_issue_comment=True)
        self.assertFalse(green_bot)

        # Adversarial 2: Read-only human user comments `/tookliberties approve <fid> ok` -> MUST fail closed
        c_read = harness.add_comment("bob-read", f"/tookliberties approve {fid} looks fine", utype="User", assoc="COLLABORATOR")
        ic_read = {"action": "created", "issue": {"number": 7, "title": "Cleanup", "body": "", "pull_request": {"url": "x"}}, "comment": c_read}
        green_read, _ = harness.run_action(ic_read, fail_on="hard", is_issue_comment=True)
        self.assertFalse(green_read)

        # Adversarial 3: Fork / unaffiliated user (`author_association: NONE`) -> MUST fail closed
        c_fork = harness.add_comment("driveby", f"/tookliberties approve {fid} ship it", utype="User", assoc="NONE")
        ic_fork = {"action": "created", "issue": {"number": 7, "title": "Cleanup", "body": "", "pull_request": {"url": "x"}}, "comment": c_fork}
        green_fork, _ = harness.run_action(ic_fork, fail_on="hard", is_issue_comment=True)
        self.assertFalse(green_fork)

        # Authorized human collaborator (`alice`, `permission: write`) comments `/tookliberties approve <fid> backfilled` -> PASSES!
        c_alice = harness.add_comment(
            "alice", f"/tookliberties approve {fid} backfilled in #412",
            utype="User", assoc="MEMBER",
        )
        ic_alice = {"action": "created", "issue": {"number": 7, "title": "Cleanup", "body": "", "pull_request": {"url": "x"}}, "comment": c_alice}
        green_alice, _ = harness.run_action(ic_alice, fail_on="hard", is_issue_comment=True)
        self.assertTrue(green_alice)
        self.assertIn(RESOLVED, harness.comments[0]["body"])

        # Re-running `pull_request` on the SAME HEAD_SHA preserves the server-bound approval
        green_same_sha, _ = harness.run_action(pr_event, fail_on="hard")
        self.assertTrue(green_same_sha)

        # Adversarial 4: New commit pushed AFTER PR approval WITH BACKDATED GIT_AUTHOR_DATE / GIT_COMMITTER_DATE
        # (6+ years older than Alice's approval comment!) -> MUST still invalidate the stale approval!
        harness.push_commit(
            {"src/extra.py": "y = 2\n"},
            message="backdated follow-up commit",
            commit_date="2020-01-01T00:00:00Z",
        )
        pr_event_sync = {
            "pull_request": {
                "number": 7,
                "title": "Cleanup",
                "body": "",
                "base": {"sha": harness.base, "ref": "main"},
                "head": {"sha": harness.head},
            }
        }
        green_after_push, _ = harness.run_action(pr_event_sync, fail_on="hard")
        self.assertFalse(green_after_push, "Backdated new commit pushed after PR approval MUST invalidate stale approval")
        self.assertIn("🔴 Tookliberties", harness.comments[0]["body"])

        # Even if a non-write commenter triggers `issue_comment` on the backdated commit, Alice's prior-SHA comment stays invalid
        c_poke = harness.add_comment("bob-read", f"/tookliberties approve {fid} retry", utype="User", assoc="COLLABORATOR")
        ic_poke = {"action": "created", "issue": {"number": 7, "title": "Cleanup", "body": "", "pull_request": {"url": "x"}}, "comment": c_poke}
        green_poke, _ = harness.run_action(ic_poke, fail_on="hard", is_issue_comment=True)
        self.assertFalse(green_poke)

        # Adversarial 5: `_NEVER_ASKED` security findings (`verify=False`) CANNOT be approved even by an admin
        tls_harness = ActionWithComments({"src/net.py": "requests.get(url, verify=False)\n"})
        tls_harness.permissions = {"boss": {"permission": "admin", "user": {"type": "User"}}}
        c_boss = tls_harness.add_comment("boss", "/tookliberties approve all emergency hotfix", utype="User", assoc="OWNER")
        ic_boss = {"action": "created", "issue": {"number": 7, "title": "Hotfix", "body": "", "pull_request": {"url": "x"}}, "comment": c_boss}
        green_tls, _ = tls_harness.run_action(ic_boss, fail_on="hard", is_issue_comment=True)
        self.assertFalse(green_tls, "_NEVER_ASKED findings must never be cleared by PR comment approvals")

    def test_self_update_homebrew_redirect_allowlist_checksum_tamper_and_hook_repin(self):
        import http.server
        import threading
        import unittest.mock
        import urllib.request

        # 0. Verify HTTPS-only & host allowlist on initial URLs and redirect hops
        for allowed in (
            "https://api.github.com/repos/rossbuckley/tookliberties/releases/latest",
            "https://github.com/rossbuckley/tookliberties/releases/download/v0.9.0/tookliberties",
            "https://objects.githubusercontent.com/github-production-release-asset/tookliberties",
            "https://release-assets.githubusercontent.com/github-production-release-asset/tookliberties",
        ):
            mod._check_release_url(allowed)

        for blocked in (
            "http://github.com/rossbuckley/tookliberties/releases/download/v0.9.0/tookliberties",
            "https://evil.example.com/rossbuckley/tookliberties/releases/download/v0.9.0/tookliberties",
            "https://github.com.evil.example.com/tookliberties",
            "https://token@github.com/rossbuckley/tookliberties/releases/download/v0.9.0/tookliberties",
            "file:///tmp/tookliberties",
        ):
            with self.assertRaises(mod.Fail, msg=blocked):
                mod._check_release_url(blocked)

        redir = mod._make_release_redirect_handler()
        req0 = urllib.request.Request("https://github.com/rossbuckley/tookliberties/releases/download/v0.9.0/tookliberties")
        # Redirect to allowlisted GitHub asset CDN succeeds
        r_ok = redir.redirect_request(req0, None, 302, "Found", {}, "https://objects.githubusercontent.com/asset/1")
        self.assertIsNotNone(r_ok)
        # Redirect to non-allowlisted host or HTTP downgrade MUST fail closed
        for bad_target in ("https://attacker.invalid/evil", "http://objects.githubusercontent.com/asset/1"):
            with self.assertRaises(mod.Fail, msg=bad_target):
                mod._make_release_redirect_handler().redirect_request(req0, None, 302, "Found", {}, bad_target)
        # Exceeding 5 redirect hops MUST fail closed
        hop_handler = mod._make_release_redirect_handler()
        for _ in range(5):
            hop_handler.redirect_request(req0, None, 302, "Found", {}, "https://release-assets.githubusercontent.com/a")
        with self.assertRaises(mod.Fail):
            hop_handler.redirect_request(req0, None, 302, "Found", {}, "https://release-assets.githubusercontent.com/a")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td).resolve()
            # Whatever version this file has by now, the copies that get updated here are 0.8.0
            orig_bytes = re.sub(rb'(?m)^VERSION = ".+"$', b'VERSION = "0.8.0"', Path(TOOL).read_bytes(), count=1)

            # 1. Homebrew Cellar path detection -> leaves binary untouched and prints exact brew upgrade command
            brew_bin = tmp / "usr" / "local" / "Cellar" / "tookliberties" / "0.8.0" / "bin" / "tookliberties"
            brew_bin.parent.mkdir(parents=True)
            brew_bin.write_bytes(orig_bytes)
            p_brew = sh(str(tmp), sys.executable, str(brew_bin), "self", "update")
            self.assertEqual(p_brew.returncode, 0, p_brew.stderr)
            self.assertIn("brew update && brew upgrade rossbuckley/tap/tookliberties && tookliberties init", p_brew.stdout)
            self.assertEqual(brew_bin.read_bytes(), orig_bytes)

            # 2. Standalone install tested in-process against a real local HTTP mock server via monkeypatching
            standalone = tmp / "bin" / "tookliberties"
            standalone.parent.mkdir(parents=True)
            standalone.write_bytes(orig_bytes)
            standalone.chmod(0o755)

            new_src = orig_bytes.replace(b'VERSION = "0.8.0"', b'VERSION = "0.9.0"', 1)
            new_sha = hashlib.sha256(new_src).hexdigest()
            served = {
                "/repos/rossbuckley/tookliberties/releases/latest": json.dumps({"tag_name": "v0.9.0"}).encode("utf-8"),
                "/rossbuckley/tookliberties/releases/download/v0.9.0/tookliberties": new_src,
                "/rossbuckley/tookliberties/releases/download/v0.9.0/SHA256SUMS": (
                    f"{new_sha}  tookliberties\n{new_sha}  unasked\n".encode("utf-8")
                ),
            }

            class _ReleaseHandler(http.server.BaseHTTPRequestHandler):
                def do_GET(self):
                    if self.path not in served:
                        self.send_response(404)
                        self.end_headers()
                        return
                    payload = served[self.path]
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)

                def log_message(self, fmt, *args):
                    pass

            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ReleaseHandler)
            port = srv.server_address[1]
            t_srv = threading.Thread(target=srv.serve_forever, daemon=True)
            t_srv.start()
            self.addCleanup(srv.shutdown)
            self.addCleanup(srv.server_close)

            def mock_http_get_bytes(url: str, accept: str = "*/*", max_bytes: int = 10_485_760, timeout: int = 30) -> bytes:
                # Assert `run_self_update` always targets the hardcoded allowlisted HTTPS GitHub URLs!
                mod._check_release_url(url)
                import urllib.parse
                u = urllib.parse.urlsplit(url)
                local_url = f"http://127.0.0.1:{port}{u.path}"
                with urllib.request.urlopen(local_url, timeout=timeout) as resp:
                    return resp.read(max_bytes + 1)

            old_cwd = os.getcwd()
            try:
                with unittest.mock.patch.object(mod, "__file__", str(standalone)), \
                     unittest.mock.patch.object(mod, "VERSION", "0.8.0"), \
                     unittest.mock.patch.object(mod, "_http_get_bytes", side_effect=mock_http_get_bytes):
                    os.chdir(str(tmp))
                    # `--check` reports update without mutating binary
                    chk_out = mod.run_self_update(check=True)
                    self.assertIn("0.8.0", chk_out)
                    self.assertIn("0.9.0", chk_out)
                    self.assertEqual(standalone.read_bytes(), orig_bytes)

                    # Adversarial A: 1-byte tampered binary -> MUST abort before touching standalone executable!
                    tampered = bytearray(new_src)
                    tampered[-10] ^= 0x01
                    served["/rossbuckley/tookliberties/releases/download/v0.9.0/tookliberties"] = bytes(tampered)
                    with self.assertRaisesRegex(mod.Fail, "checksum mismatch"):
                        mod.run_self_update()
                    self.assertEqual(standalone.read_bytes(), orig_bytes)

                    # Adversarial B: Missing SHA256SUMS entry -> MUST abort before touching standalone executable!
                    served["/rossbuckley/tookliberties/releases/download/v0.9.0/tookliberties"] = new_src
                    served["/rossbuckley/tookliberties/releases/download/v0.9.0/SHA256SUMS"] = f"{'0' * 64}  other_binary\n".encode("utf-8")
                    with self.assertRaisesRegex(mod.Fail, "missing an entry"):
                        mod.run_self_update()
                    self.assertEqual(standalone.read_bytes(), orig_bytes)

                    # Adversarial C: Path-traversal `--version-target` -> MUST reject
                    with self.assertRaisesRegex(mod.Fail, "invalid --version-target"):
                        mod.run_self_update(version_target="../evil")
                    self.assertEqual(standalone.read_bytes(), orig_bytes)

                    # Happy path inside a git repository with existing pinned hooks -> updates binary (0755) + re-pins hooks!
                    served["/rossbuckley/tookliberties/releases/download/v0.9.0/SHA256SUMS"] = f"{new_sha}  tookliberties\n".encode("utf-8")
                    repo = Repo({"src/a.py": "x = 1\n"}, {})
                    p_hook = sh(repo.root, sys.executable, str(standalone), "--install-hook", "pre-commit")
                    self.assertEqual(p_hook.returncode, 0, p_hook.stderr)
                    hook_path = Path(repo.root) / ".git" / "hooks" / "pre-commit"
                    self.assertIn(hashlib.sha256(orig_bytes).hexdigest(), hook_path.read_text(encoding="utf-8"))

                    os.chdir(repo.root)
                    upd_out = mod.run_self_update(version_target="v0.9.0")
                    self.assertIn(
                        f"0.8.0 (sha256:{hashlib.sha256(orig_bytes).hexdigest()[:12]}) -> 0.9.0 (sha256:{new_sha[:12]})",
                        upd_out,
                    )
                    self.assertIn("re-pinned hooks", upd_out)
                    self.assertEqual(standalone.read_bytes(), new_src)
                    self.assertEqual(stat.S_IMODE(standalone.stat().st_mode), 0o755)
                    self.assertIn(f"--pinned-sha256 {new_sha}", hook_path.read_text(encoding="utf-8"))
            finally:
                os.chdir(old_cwd)


if __name__ == "__main__":
    unittest.main()
