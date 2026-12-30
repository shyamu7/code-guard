# Code Guard for Codex

Review changes in your Git repository and compare a refactor with a baseline. The engine runs locally with Git and Python 3.12. See the [installation guide and examples](https://github.com/shyamu7/code-guard#install-in-codex).

1. In a new session, run `$code-guard:doctor`. Python, TypeScript and Java use the standard library. JavaScript, Rust and Swift need the parsers pinned in [requirements.txt](requirements.txt). Review the proposed environment and packages before approving installation.
2. Ask `$code-guard:check` to review your diff, or `$code-guard:audit` to inspect a directory. Check the file list and parse errors before relying on results.
3. Before editing, ask `$code-guard:refactor` to save a baseline for a directory. After editing, compare against that snapshot. More functions with the same decision count can warrant review even if peak complexity falls.

Use `$code-guard:onboard` to discuss project rules. Baselines and configuration write local files. Automatic turn checks default to off. Review the [hook commands and shared Git settings](references/hooks.md) before enabling them. Keep source excerpts and snapshots private when reporting issues.

[Security reporting](SECURITY.md) · [MIT license](LICENSE)
