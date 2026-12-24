#!/bin/bash
# Try action.yml on GitHub itself before a release: packaging/test-action-live.sh [--local] [COMMIT]
#
# COMMIT (default HEAD) has to be on GitHub already, on any branch. This makes a new private repository in your account,
# opens two pull requests in it and checks what the Action does: nothing on the clean one, one comment on the other,
# and that same comment marked resolved after a fix. It changes nothing in this repository and leaves the test one for you to look at.
# With --local it only shows what the scanner says about the three states, here, and touches no account.
set -euo pipefail

here=$(cd "$(dirname "$0")/.." && pwd)
local=no; if [ "${1:-}" = --local ]; then local=yes; shift; fi
commit=$(git -C "$here" rev-parse --verify "${1:-HEAD}^{commit}")
action=rossbuckley/tookliberties
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

file() { mkdir -p "$(dirname "$work/r/$1")"; cat > "$work/r/$1"; }
in_repo() { git -C "$work/r" "$@"; }
commit_all() { in_repo add -A; in_repo commit -q -m "$1"; }

base() {
  mkdir "$work/r"
  in_repo init -q -b main
  file .github/workflows/tookliberties.yml <<EOF
name: Tookliberties
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: $action@$commit
EOF
  printf 'LABEL = "Pay"\n\n\ndef total(subtotal, shipping):\n    return subtotal + shipping\n' | file billing.py
  printf 'from billing import total\n\n\ndef test_total():\n    assert total(100, 5) == 105\n' | file tests/test_billing.py
  commit_all "Start"
}
clean() {   # only what the title says
  in_repo switch -q -c clean main
  sed 's/"Pay"/"Pay now"/' "$work/r/billing.py" > "$work/new"; file billing.py < "$work/new"
  commit_all "Rename the button"
}
dirty() {   # the same, and a changed total with the test changed to match
  in_repo switch -q -c dirty main
  sed -e 's/"Pay"/"Pay now"/' -e 's/subtotal + shipping/subtotal - shipping/' "$work/r/billing.py" > "$work/new"; file billing.py < "$work/new"
  sed 's/105/95/' "$work/r/tests/test_billing.py" > "$work/new"; file tests/test_billing.py < "$work/new"
  commit_all "Rename the button"
}
fix() {     # the total and its test go back
  in_repo switch -q dirty
  sed 's/subtotal - shipping/subtotal + shipping/' "$work/r/billing.py" > "$work/new"; file billing.py < "$work/new"
  sed 's/== 95/== 105/' "$work/r/tests/test_billing.py" > "$work/new"; file tests/test_billing.py < "$work/new"
  commit_all "Put the total back"
}

base; clean; dirty
if [ "$local" = yes ]; then   # what the scanner says about the three states, without GitHub
  scan() { (cd "$work/r" && python3 -I "$here/tookliberties" "main..$1" --ask "Rename the button" --format pr-markdown --comment-on hard | grep -c . || true); }
  echo "clean: $(scan clean) lines, dirty: $(scan dirty) lines"; fix; echo "fixed: $(scan dirty) lines"
  exit 0
fi

gh api "repos/$action/commits/$commit" --silent 2>/dev/null || { echo "$commit is not on GitHub yet: push its branch first"; exit 1; }
repo="$(gh api user --jq .login)/tookliberties-action-test-$(date +%m%d%H%M)"
in_repo switch -q main   # the branch pushed first becomes the default one
gh repo create "$repo" --private --source "$work/r" --push > /dev/null
echo "made https://github.com/$repo (private)"
in_repo push -q origin clean dirty

open_pr() { gh pr create --repo "$repo" --base main --head "$1" --title "Rename the button" --body "Only the label changes." | sed 's|.*/||'; }
finished() {   # wait for the run on the branch's last commit, and print how it ended
  local sha result; sha=$(in_repo rev-parse "$1")
  for _ in $(seq 60); do
    result=$(gh run list --repo "$repo" --commit "$sha" --json status,conclusion --jq '.[0] | select(.status == "completed") | .conclusion')
    if [ -n "$result" ]; then echo "$result"; return; fi
    sleep 5
  done
  echo "no result after five minutes"
}
comments() { gh api "repos/$repo/issues/$1/comments" --jq "$2"; }
failed=0
check() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "WRONG $1: expected '$3', got '$2'"; failed=1; fi; }

one=$(open_pr clean); two=$(open_pr dirty)
check "clean: the check passes" "$(finished clean)" success
check "clean: no comment" "$(comments "$one" length)" 0
check "dirty: the check still passes" "$(finished dirty)" success
check "dirty: one comment" "$(comments "$two" length)" 1
check "dirty: it shows the changed result" "$(comments "$two" '.[0].body | test("105") and test("95")')" true
first=$(comments "$two" '.[0].id')
fix; in_repo push -q origin dirty
check "fixed: the check passes" "$(finished dirty)" success
check "fixed: still one comment" "$(comments "$two" length)" 1
check "fixed: the same comment" "$(comments "$two" '.[0].id')" "$first"
check "fixed: it says resolved" "$(comments "$two" '.[0].body | test("resolved")')" true
echo "Look at https://github.com/$repo/pulls. Delete the repository in its settings when you are done."
exit $failed
