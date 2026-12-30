# Release checks

1. Verify the scope, author metadata, license and public visibility of the entire outgoing history. Check the intended owner and repository name before publishing. Never include private fixtures, credentials, snapshots, virtual environments or personal settings.
2. Keep the version in plugins/code-guard/scripts/guard_core/__init__.py and plugins/code-guard/.codex-plugin/plugin.json identical. Keep the packaged license identical to the root MIT license. The four Tree-sitter packages listed in requirements.txt are installed separately and retain their respective licenses.
3. Build with `uv build` and install the wheel into a fresh environment. Run `python -IB verify_cli.py` with that environment active, then run the tests and isolated installation in README.md from a clean checkout. Confirm that the cache matches the source, all five skills load, the hook commands resolve and the default mode leaves project settings unchanged.
4. Check the OS matrix and note untested targets. Verify both an unchanged comparison and an intentional regression. Confirm local marketplace installation before documenting a remote installation URL.
5. Review the publication diff and choose the destination, release tag and publication date explicitly. No tag, package, remote write or automatic release is created by the test workflow.

## Scope

The CLI runs locally. Codex handles session data under its own settings. The optional turn hooks keep comparison digests in plugin data. Baseline files contain identifiers, relative paths and metrics and should stay out of version control. Parser limitations and ambiguous function matches must be disclosed in comparisons.
