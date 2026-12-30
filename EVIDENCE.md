# Validation record

These checks cover the **v0.8.0 release candidate** on macOS. They used isolated profiles, temporary Git repositories and synthetic events. No live model conversation was requested. Passing a callback test does not establish that a real host emits that event or that the user sees a notification.

| Host | What ran | Remaining gap |
|---|---|---|
| Codex CLI 0.147.0 | Isolated marketplace install, file comparison, five skills, 127 Python tests, CLI and hook subprocess checks | Live trusted hook delivery |
| Claude Code 2.1.228 | Strict plugin and marketplace validation, isolated install and inventory of one skill and two hooks. Installed launcher returned a block request and suppressed reentry with synthetic payloads. | Model-driven continuation and skill selection |
| OpenCode 1.17.20 | Local server loaded the plugin. A no-reply message and session deletion triggered start and cancellation. Simulated idle reached the installed CLI and a test toast receiver. | Visible toast in a live turn and OpenCode 2.x |
| Pi 1.1.0 | Isolated RPC registration of three events and synthetic agent callbacks with the installed CLI | Interactive notification after a model run |
| Oh My Pi 19.8.14 | Isolated RPC registration with explicit cwd and synthetic callbacks with the installed CLI | Interactive notification after a model run |
| DeepSeek Harness Web 0.3.0-rc.5 | A local Web process loaded the patch. Real session storage emitted events for synthetic edits. One warning reached the backend log and disposal cancelled the next turn. | Live conversation timing and very early edits |
| Hermes CLI [ce83d7d](https://github.com/NousResearch/hermes-agent/tree/ce83d7d1db9ca569cdf5137d5a94a560175f9f4e) | Upstream CLI enabled, listed and disabled the plugin. The official plugin manager dispatched test events to both hooks. Verified warnings, duplicate starts, late completion, interruption and failure. | Live model turn and interactive display. Gateways are out of scope. |

The real-CLI fixtures introduce a seven-parameter Python function. They expect the `param-count` rule in a single report. The [six language cases](cases/README.md) were also checked with the released 0.5.0 wheel. The [agent evaluations](evals/README.md) are a separate manual plan.

## Milestone checks

- **0.7.0** — installed a local wheel and tested CLI interoperability, DeepSeek Harness Web session storage, and Pi and Oh My Pi RPC registration and simulated events.
- **0.8.0** — repeated the host checks with the updated wheel and added Hermes discovery and dispatch. Seven parameterized CLI scenarios check the baseline, new findings, duplicate end, cancellation, diagnostic mode and continuation eligibility for every host. Versions 0.6.0 and 0.7.0 were local milestones included in v0.8.0.

## Reproduce locally

Use the repository root and a dedicated active Python 3.12 environment on macOS or Linux. The JavaScript and TypeScript checks below use Node 24. The last command requires Codex CLI.

```sh
python -m pip install . pytest
export CODE_GUARD_BIN="$(command -v code-guard)"
python -IB verify_cli.py
python -IB adapters/check.py
python -IB adapters/hermes/check.py
node --test adapters/opencode/test.mjs
node adapters/pi/check.mjs
node adapters/check.mjs
bash verify.sh
```

Run `claude plugin validate --strict adapters/claude` and `claude plugin validate --strict .claude-plugin/marketplace.json` with Claude Code installed. After a test installation, set `CLAUDE_PLUGIN_ROOT` to its installed plugin directory when running `adapters/check.py` to exercise that copy.

For native host checks, run `node adapters/pi/check-rpc.mjs` and `python -IB adapters/dsh/check_host.py` with the corresponding tools installed. Use the [Hermes instructions](adapters/hermes/README.md) to reproduce official plugin discovery and dispatch. These tests use separate host environments and are not part of the default GitHub workflow.

The public [v0.5.0 CI](https://github.com/shyamu7/code-guard/actions/runs/52741040143) predates these adapters. See the [current workflow runs](https://github.com/shyamu7/code-guard/actions/workflows/test.yml) for package and adapter results.
