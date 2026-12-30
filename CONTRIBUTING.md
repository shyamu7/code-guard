# Contributing to Code Guard

A small reproducible example is especially useful for a static analyzer. Start with a [language case](cases/README.md) or a short new example that shows the problem.

## Report a finding

For ordinary bugs, [open an issue](https://github.com/shyamu7/code-guard/issues/new) with the CLI or plugin version, operating system, exact command, expected result and observed result. Include a minimal synthetic input, the rule ID and any relevant configuration. When a diff matters, include both versions and explain which lines changed.

Keep private code, credentials, full agent transcripts and raw snapshots out of issues and pull requests. For a potential vulnerability, follow the [security policy](SECURITY.md).

## Develop and test

Use Git and Python 3.12. Work on a branch in your own checkout. From the repository root on macOS or Linux, run the following in a dedicated environment.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install . pytest
python -m pytest -q -p no:cacheprovider plugins/code-guard/tests
python -IB verify_cli.py
```

On Windows, create the environment with `py -3.12 -m venv .venv`, then activate it with `.venv\Scripts\Activate.ps1` in PowerShell. Run the same three Python commands after activation. Reinstall with `python -m pip install --force-reinstall .` after changing packaged code so the installed CLI matches your source.

For Codex integration, run `bash verify.sh` with the Codex CLI on PATH. The script uses a temporary Codex home. Use [manual evaluations](evals/README.md) for host behavior, and record which events were actually delivered. A successful CLI invocation alone cannot establish hook delivery.

## Propose a change

- Add a regression test and a nearby case that should stay quiet. For incremental checks, distinguish existing findings from newly introduced ones.
- Preserve machine-readable output and exit codes unless the change explicitly documents an interface change.
- Update both READMEs for user-visible changes and add a short entry under Unreleased in the [changelog](CHANGELOG.md).
- Describe the original behavior, your change, evidence and untested platforms in the pull request. Keep unrelated formatting and generated artifacts out of the diff.

The [release checklist](RELEASING.md) covers package and platform validation. This repository uses the [MIT license](LICENSE).

### Updating the parser lock

When changing `plugins/code-guard/requirements.txt`, regenerate the cross-platform runtime lock used by CI from the repository root. Review package and hash changes before committing both files.

```sh
uv pip compile --no-header --no-annotate --generate-hashes --universal --default-index https://pypi.org/simple plugins/code-guard/requirements.txt -o requirements.lock
```
