# Unasked 0.3.4

- Git hooks follow the repository's effective hooks directory. Run `unasked --doctor` to check the location and status. Shared or independently managed hooks are left untouched.
- JSON ranks match terminal groups. Suggested approvals use exact finding IDs. Repeated evidence in different visible scopes gets separate IDs. Ambiguous approvals stop for review.
- A second checkout can ratify existing receipts locally without changing tracked files.
- Skipped untracked files are listed and produce exit code 2. Initial pushes compare against the empty tree. Large staged files with long comment blocks scan faster.
- GitHub workflow installation checks for local edits before changing anything. If the workflow differs, review the proposal before using `unasked --install-hook github --replace-workflow`. This saves a backup and replaces the workflow. Reapply any project-specific edits.

Download `unasked` and `SHA256SUMS` into the same directory. Verify with `shasum -a 256 -c SHA256SUMS` before running `chmod +x unasked` and `./unasked --version`. Reinstall each hook you use to update its pinned scanner.

Unasked is a beta review aid. Keep your tests and human review in place.
