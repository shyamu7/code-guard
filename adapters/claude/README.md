# Claude Code

Install the CLI from the same trusted checkout as the plugin. Use a stable Python 3.12 virtual environment. The commands below assume Bash on macOS or Linux and start in the checkout root.

```sh
python -m pip install .
export CODE_GUARD_BIN="$(command -v code-guard)"
"$CODE_GUARD_BIN" turn --help
claude plugin marketplace add "$PWD"
claude plugin install code-guard@code-guard-tools
claude plugin list
```

Keep the checkout and virtual environment available. Set the absolute executable in the environment that launches Claude. Start a new session in your target repository. Use `/code-guard:check` for a manual diff review. The skill does not change files on a review request.

For automation, review the installed hooks and set `git config --local codeguard.stop warn` in a disposable Git repository first. With `block`, a new error at Stop can request one continuation. The follow-up Stop cannot trigger another request. `UserPromptSubmit` and `Stop` receive the host payload through stdin. The CLI ignores prompt and transcript fields. Missing runtime or invalid input produces a diagnostic.

Use `claude plugin uninstall code-guard@code-guard-tools` to remove this plugin. Disabling the shared Git setting affects other hosts too. See [Claude Code hook semantics](https://code.claude.com/docs/en/hooks) and [local verification](../../EVIDENCE.md).
