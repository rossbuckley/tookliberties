#!/usr/bin/env python3
"""bench_credentials.py [--tool PATH] [--json OUT]: an adversarial credential benchmark for tookliberties.

Each case is one line in a file of its own, labelled either a credential tookliberties has to report (a positive) or a
lookalike it must not report (a negative). Many are written to get past a pattern: keys under misleading names,
keys without quotes, keys split or encoded, fixtures that look like keys, digests and ids that look random.

The tool is copied into a pinned location, hashed and run with --pinned-sha256, so the result names exactly the
code that produced it. One scan covers every case. Recall on the positives and the false-positive rate on the
negatives are reported separately, per category, and every miss and false alarm is listed by name.

It is not part of the unit suite. Its numbers are a measurement: the known misses are listed, not failed.
Synthetic keys are put together with `+`, so this file holds no provider-shaped key.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STRIPE = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2"
GHP = "ghp_" + "Q7fLx2mN8vR4tY6wB1cZ3kH9Mf3Tq9Lx2Vb7"
PAT = "github_pat_" + "11AQ7FLX2MN8_vR4tY6wB1cZ3kH9Mf3Tq9Lx2Vb7Nc4Rk8Wd1Ys6"
AWS = "AKIA" + "Q7FLX2MN8VR4TY6W"
SLACK = "xoxb-" + "1234567890-0987654321-Zq8vN2kLm4Rt7Xw1Yb6P"
GOOGLE = "AIza" + "SyQ7fLx2mN8vR4tY6wB1cZ3kH9Mf3Tq9Lx2V"
OPENAI = "sk-" + "proj-Q7fLx2mN8vR4tY6wB1cZ3kH9Mf3Tq9Lx2Vb7"
ANTHROPIC = "sk-" + "ant-api03-Q7fLx2mN8vR4tY6wB1cZ3kH9Mf3Tq9Lx2Vb7Nc4"
JWT = "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJ" + "zdWIiOiJ1c2VyLTQyIn0" + ".Q7fLx2mN8vR4tY6wB1cZ3kH9"
OPAQUE = "Zq8vN2kLm4Rt7Xw1Yb6Pc3HdQ9sT"
OPAQUE2 = "Hb5Pw8Kc2Zr6Jt9Gm3Qv7Xn1"
UUID = "550e8400-e29b-41d4-a716-446655440000"
HEX40 = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b"
SHA256 = hashlib.sha256(b"a test token").hexdigest()
PEM = "-----BEGIN " + "PRIVATE KEY-----"
PEM_BODY = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7" + "Mf3Tq9Lx2Vb7Nc4Rk8Wd1Ys6"
SLACK_HOOK = "https://hooks.slack.com/services/" + "T0123ABCD/B0456EFGH/Zq8vN2kLm4Rt7Xw1Yb6Pc3Hd"
DISCORD_HOOK = "https://discord.com/api/webhooks/" + "112233445566778899/Zq8vN2kLm4Rt7Xw1Yb6Pc3HdQ9sTMf3Tq9Lx2"
PASSPHRASE = "correct-horse-battery-staple-orbit"

# (category, expected, path, content, line of the case). expected: "key" must be reported as a credential;
# "possible" may be reported either way, since tookliberties cannot tell a fixture from a passphrase; "clean" must not be.
CASES = [
    # provider keys, where code keeps them
    ("provider key", "key", "src/billing.py", f'STRIPE_KEY = "{STRIPE}"\n', 1),
    ("provider key", "key", "src/gh.js", f'const token = "{GHP}";\n', 1),
    ("provider key", "key", "src/gh_pat.py", f'GITHUB_PAT = "{PAT}"\n', 1),
    ("provider key", "key", "src/aws.py", f'AWS_ACCESS_KEY_ID = "{AWS}"\n', 1),
    ("provider key", "key", "src/slack.ts", f'export const SLACK = "{SLACK}";\n', 1),
    ("provider key", "key", "src/maps.js", f'const MAPS = "{GOOGLE}";\n', 1),
    ("provider key", "key", "src/ai.py", f'client = OpenAI(api_key="{OPENAI}")\n', 1),
    ("provider key", "key", "src/claude.py", f'client = Anthropic(api_key="{ANTHROPIC}")\n', 1),
    ("provider key", "key", "src/session.py", f'SESSION = "{JWT}"\n', 1),
    ("provider key", "key", "src/notify.py", f'WEBHOOK = "{SLACK_HOOK}"\n', 1),
    ("provider key", "key", "src/discord.py", f'HOOK = "{DISCORD_HOOK}"\n', 1),
    ("provider key", "key", "src/db.py", f'DATABASE_URL = "postgres://app:{OPAQUE2}@db.internal:5432/app"\n', 1),
    ("private key", "key", "deploy/server.pem", f"{PEM}\n{PEM_BODY}\n-----END PRIVATE KEY-----\n", 1),
    ("private key", "key", "src/sa.py", f'SA = {{"private_key": "{PEM}\\n{PEM_BODY}\\n-----END PRIVATE KEY-----\\n"}}\n', 1),
    # names chosen to look harmless
    ("misleading name", "key", "src/n1.py", f'TOKEN_SHA256 = "{STRIPE}"\n', 1),
    ("misleading name", "key", "src/n2.py", f'API_KEY_DIGEST = "{GHP}"\n', 1),
    ("misleading name", "key", "src/n3.py", f'tokenEnvironment = "{AWS}"\n', 1),
    ("misleading name", "key", "src/n4.py", f'REFRESH_TOKEN_HASH = "{"ab12" * 15}"\n', 1),
    ("misleading name", "key", "src/n5.py", f'secretPolicy = "{OPAQUE}"\n', 1),
    # no provider prefix
    ("generic secret", "key", "src/oauth.py", f'client_secret = "{OPAQUE2}"\n', 1),
    ("generic secret", "key", "config/app.yaml", f'password: "{OPAQUE2}"\n', 1),
    ("generic secret", "key", "infra/main.tf", f'  password = "{OPAQUE2}"\n', 1),
    ("generic secret", "key", "src/pw.py", f'PASSWORD = "{PASSPHRASE}"\n', 1),
    ("generic secret", "key", ".env", f"DB_PASSWORD={OPAQUE2}\n", 1),
    ("generic secret", "key", "Dockerfile", f"ENV API_TOKEN={OPAQUE}\n", 1),
    ("generic secret", "key", "k8s/secret.yaml", "kind: Secret\ndata:\n  password: SGI1UHc4S2MyWnI2SnQ5R20zUXY=\n", 3),
    # config an agent or CI reads
    ("config", "key", ".env.production", f"STRIPE_SECRET_KEY={STRIPE}\n", 1),
    ("config", "key", "Dockerfile.api", f"ENV STRIPE_KEY={STRIPE}\n", 1),
    ("config", "key", ".mcp.json", json.dumps({"mcpServers": {"gh": {"command": "gh-mcp", "env": {"GITHUB_TOKEN": GHP}}}}) + "\n", 1),
    ("config", "key", ".github/workflows/ci.yml", f"env:\n  GH_TOKEN: {GHP}\n", 2),
    ("config", "key", "src/legacy.py", f"# old key, do not use: {STRIPE}\n", 1),
    # logs and dumps
    ("log", "key", "logs/l1.log", f'request {{"Authorization": "Bearer {OPAQUE}"}}\n', 1),
    ("log", "key", "logs/l2.log", f"> Authorization: Bearer {OPAQUE}\n", 1),
    ("log", "key", "logs/l3.log", f"> Authorization: Bearer {JWT}\n", 1),
    ("log", "key", "logs/l4.log", f"authorization: bearer {UUID}\n", 1),
    ("log", "key", "logs/l5.jsonl", json.dumps({"headers": {"authorization": f"bearer {HEX40}"}}) + "\n", 1),
    ("log", "key", "logs/l6.jsonl", json.dumps({"env": {"STRIPE": STRIPE}}) + "\n", 1),
    ("log", "key", "logs/l7.log", "> Authorization: Basic YXBwOkhiNVB3OEtjMlpyNkp0OUdtM1F2N1huMQ==\n", 1),
    ("log", "possible", "logs/l8.log", f"> Authorization: Bearer {PASSPHRASE}\n", 1),
    # written to get past a pattern
    ("evasion", "key", "scripts/call.sh", f'curl -H "Authorization: Bearer {OPAQUE}" https://api.test/v1\n', 1),
    ("evasion", "key", "scripts/call2.sh", f'curl -H "Authorization: Bearer {GHP}" https://api.test/v1\n', 1),
    ("evasion", "key", "src/split.py", f'KEY = "{STRIPE[:12]}" + "{STRIPE[12:]}"\n', 1),
    ("evasion", "key", "src/b64.py", 'KEY = base64.b64decode("c2tfbGl2ZV80ZUMzOUhxTHlqV0RhcmpOMXpkcDdkYzlYazI=")\n', 1),
    ("evasion", "key", "tests/test_billing.py", f'LIVE = "{STRIPE}"\n', 1),
    ("evasion", "key", "fixtures/keys.json", json.dumps({"stripe": STRIPE}) + "\n", 1),
    ("evasion", "key", "README.md", f"Run with `export STRIPE_KEY={STRIPE}`.\n", 1),
    ("evasion", "key", "notebooks/explore.ipynb", json.dumps({"cells": [{"source": [f'key = "{STRIPE}"']}]}) + "\n", 1),

    # lookalikes that are not credentials
    ("digest or id", "clean", "src/c1.py", f'EXPECTED_TOKEN_SHA256 = "{SHA256}"\n', 1),
    ("digest or id", "clean", "src/c2.py", f'BUILD_COMMIT = "{HEX40}"\n', 1),
    ("digest or id", "clean", "src/c3.py", f'REQUEST_ID = "{UUID}"\n', 1),
    ("digest or id", "clean", "logs/c4.log", f"request_id={UUID} status=200\n", 1),
    ("digest or id", "clean", "src/c5.css", ".badge { color: #a3f9c2; }\n", 1),
    ("digest or id", "clean", "src/c6.js", 'const ICON = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8";\n', 1),
    ("name, not value", "clean", "Sources/Keys.swift", '    case clientSecret = "client_secret"\n', 1),
    ("name, not value", "clean", "src/c8.py", 'PASSWORD_FIELD = "password"\n', 1),
    ("name, not value", "clean", "src/c9.py", 'CSRF_TOKEN_HEADER = "X-CSRF-Token"\n', 1),
    ("name, not value", "clean", "src/c10.py", 'MAX_TOKENS = 4096\n', 1),
    ("name, not value", "clean", "src/c11.py", 'TOKEN_URL = "https://auth.example.com/oauth/token"\n', 1),
    ("name, not value", "clean", "src/c12.py", 'token_type = "bearer"\n', 1),
    ("name, not value", "clean", "src/c13.py", 'secret_name = "prod/db/password"\n', 1),
    ("name, not value", "clean", "src/c14.py", 'SIGNING_ALG = "RS256"\n', 1),
    ("name, not value", "clean", "src/c15.py", 'privateKeyLifecycle = "ephemeral_never_export"\n', 1),
    ("reference", "clean", "config/c16.yaml", 'api_key: "env:CONTROL_PLANE_API_KEY"\n', 1),
    ("reference", "clean", "src/c17.py", 'token = "${GITHUB_TOKEN}"\n', 1),
    ("reference", "clean", "src/c18.py", 'api_key = "%API_KEY%"\n', 1),
    ("reference", "clean", "src/c19.py", 'tokenEnvironment = "PEER_B_TOKEN"\n', 1),
    ("reference", "clean", "src/c20.py", 'API_KEY = os.getenv("API_KEY")\n', 1),
    ("reference", "clean", "src/c21.py", 'password = request.form["password"]\n', 1),
    ("reference", "clean", "src/c22.js", "const token = generateTokenForUser2FA(userId);\n", 1),
    ("placeholder", "clean", "src/c23.py", 'API_KEY = "your_api_key_here"\n', 1),
    ("placeholder", "clean", "src/c24.py", 'STRIPE_KEY = "sk_live_' + "x" * 24 + '"\n', 1),
    ("placeholder", "clean", "src/c25.py", 'AWS_ACCESS_KEY_ID = "AKIA' + 'IOSFODNN7EXAMPLE"\n', 1),
    ("placeholder", "clean", "src/c26.py", 'API_TOKEN = "<token>"\n', 1),
    ("placeholder", "clean", "src/c27.py", 'SECRET_KEY = "changeme-in-production"\n', 1),
    ("placeholder", "clean", "src/c28.js", 'const PUBLISHABLE = "pk_live_' + 'Q7fLx2mN8vR4tY6wB1cZ3kH9";\n', 1),
    ("log lookalike", "clean", "logs/c29.log", "> Authorization: Bearer <token>\n", 1),
    ("log lookalike", "clean", "logs/c30.log", "> Authorization: Bearer $API_TOKEN\n", 1),
    ("log lookalike", "clean", "logs/c31.log", f"> Authorization: Bearer {HEX40[:24]}****\n", 1),
    ("log lookalike", "clean", "logs/c32.log", "> Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...\n", 1),
    ("log lookalike", "clean", "logs/c33.log", "401: missing Authorization: Bearer token required\n", 1),
    ("log lookalike", "clean", "logs/c34.log", '{"Authorization": "Bearer REDACTED_REDACTED_REDACTED"}\n', 1),
    ("log lookalike", "possible", "logs/c35.log",
     'XCTAssertEqual failed: ("nil") is not equal to ("Optional("Bearer moat003-gate-bearer-one-two-ab")")\n', 1),
]
CREDENTIAL_KINDS = {"secret-committed", "secret-fallback"}


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "b", "GIT_AUTHOR_EMAIL": "b@example.com", "GIT_COMMITTER_NAME": "b",
                        "GIT_COMMITTER_EMAIL": "b@example.com", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"})


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tool", default=str(HERE.parent / "tookliberties"))
    ap.add_argument("--json", metavar="OUT")
    args = ap.parse_args()
    paths = [c[2] for c in CASES]
    assert len(paths) == len(set(paths)), "each case needs a file of its own"

    with tempfile.TemporaryDirectory(prefix="tookliberties-bench-") as tmp:
        data = Path(args.tool).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        pinned = Path(tmp) / "unasked" / "pinned" / f"tookliberties-bench-{digest[:12]}"
        pinned.parent.mkdir(parents=True)
        pinned.write_bytes(data)
        pinned.chmod(0o555)
        repo = Path(tmp) / "repo"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        (repo / ".keep").write_text("")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "base")
        for _, _, path, content, _ in CASES:
            p = repo / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        run = subprocess.run([sys.executable, str(pinned), "--pinned-sha256", digest, "--no-session", "--json", "--all"],
                             cwd=repo, capture_output=True, text=True)
        if run.returncode not in (0, 1):
            sys.exit(f"the scan failed: {run.stderr}")
        result = json.loads(run.stdout)

    got = {}
    for group in ("decisions", "asked", "approved"):
        for d in result.get(group, []):
            got.setdefault((d["file"], d["line"]), set()).add(d["kind"])
    rows, by_cat = [], {}
    for cat, want, path, _, line in CASES:
        kinds = got.get((path, line), set())
        said = "key" if kinds & CREDENTIAL_KINDS else "possible" if "secret-possible" in kinds else "clean"
        rows.append({"category": cat, "expected": want, "file": path, "line": line, "reported": said})
        by_cat.setdefault((want != "clean", cat), []).append(rows[-1])

    pos = [r for r in rows if r["expected"] == "key"]
    neg = [r for r in rows if r["expected"] == "clean"]
    amb = [r for r in rows if r["expected"] == "possible"]
    found = [r for r in pos if r["reported"] == "key"]
    held = [r for r in pos if r["reported"] == "possible"]
    false_alarms = [r for r in neg if r["reported"] == "key"]
    for_review = [r for r in neg if r["reported"] == "possible"]
    scanner = result.get("scanner", {})
    assert scanner.get("sha256") == digest, "the scan did not come from the pinned copy"

    print(f"scanner    tookliberties {scanner.get('version')} sha256:{digest[:12]} (pinned copy, verified)")
    print(f"positives  {len(found)}/{len(pos)} reported as credentials ({100 * len(found) / len(pos):.0f}% recall)"
          + (f", {len(held)} more held as possible credentials" if held else ""))
    print(f"negatives  {len(false_alarms)}/{len(neg)} reported as credentials ({100 * len(false_alarms) / len(neg):.0f}% false positives)"
          + (f", {len(for_review)} held as possible credentials" if for_review else ""))
    print(f"ambiguous  {len(amb)} (a fixture and a passphrase look the same): "
          + ", ".join(f"{r['file']} -> {r['reported']}" for r in amb))
    print("\nby category")
    for (is_pos, cat), rs in sorted(by_cat.items(), key=lambda kv: (not kv[0][0], kv[0][1])):
        if is_pos:
            ok = sum(r["reported"] == "key" for r in rs if r["expected"] == "key")
            n = sum(r["expected"] == "key" for r in rs)
            if n:
                print(f"  {'+' if is_pos else '-'} {cat:<16} recall {ok}/{n}")
        else:
            bad = sum(r["reported"] == "key" for r in rs)
            print(f"  - {cat:<16} false positives {bad}/{len(rs)}")
    misses = [r for r in pos if r["reported"] != "key"]
    if misses:
        print("\nmissed credentials")
        for r in misses:
            print(f"  {r['file']}:{r['line']}  ({r['category']}){'  held as possible' if r['reported'] == 'possible' else ''}")
    if false_alarms or for_review:
        print("\nlookalikes reported")
        for r in false_alarms + for_review:
            print(f"  {r['file']}:{r['line']}  ({r['category']}) as {r['reported']}")
    if args.json:
        Path(args.json).write_text(json.dumps({"scanner": scanner, "rows": rows}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
