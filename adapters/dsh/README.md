# DeepSeek Harness Web

Targets the [0.3.0-rc.5 session API](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.5/docs/core-guidelines/backend.md). This is a local backend observer for the Web profile. Findings go to backend stderr. There is no UI toast, blocking or message injection.

Use a trusted checkout, an installed CLI with `turn`, and a local session workspace. From the checkout root inspect the composed configuration before launching.

```sh
export CODE_GUARD_BIN="$(command -v code-guard)"
patch="$PWD/adapters/dsh/code-guard.patch.yml"
dsh web --patch "$patch" --dump-config
```

Check for a single `code-guard` entry resolving to this directory's `index.mjs`. With the target repository opted into `codeguard.stop warn`, start `dsh web --patch "$patch"` and use that repository as the local workspace. Omit the patch on the next launch to remove the integration.

Each `turn/start` begins a local check. Only a matching completed `turn/end` in the same workspace requests a result. Other endings cancel. Remote workspaces are skipped. Publication is asynchronous, so very early edits may precede the baseline. An interrupted host process can leave an orphaned digest. A session disposal cancels unfinished work. A workspace change between the two events cancels the comparison.

## Verify the installed host

Run `python -IB adapters/dsh/check_host.py` from the checkout with `dsh` on PATH and `CODE_GUARD_BIN` set. The POSIX test launches the actual Web profile on a random loopback port, suppresses browser startup and uses a disposable home, repository and profile. The test-only plugin drives [session storage](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.5/packages/core/session-store/README.md) directly, checks that one new finding reaches the backend log and verifies disposal of a second unfinished turn. No model call is needed. Never add the test patch to your everyday profile.
