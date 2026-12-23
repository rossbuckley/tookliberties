# Security

tookliberties runs inside coding agents' hooks and in git hooks, so a bypass matters. Examples of what counts:

- a change that hides a can't-undo or hard-to-undo decision from the report
- an ask, approval or session file that clears something it should not
- a command or file write that gets past the `PreToolUse` guard
- a credential repeated in any output

## Reporting

Report it privately through GitHub: the **Security** tab of this repository, then **Report a vulnerability**. Please do not open a public issue for it.

Include the version (`tookliberties --version`) and the smallest diff, command or file that shows it. Follow-up happens on the report itself.

## Supported versions

Fixes go into the latest release only.
