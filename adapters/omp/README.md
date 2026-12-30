# Oh My Pi

Launch `omp --cwd "$PWD" -e /absolute/path/to/adapters/omp/index.ts` after following the [shared Pi setup](../pi/README.md). Both directories are required. The extension reports warnings after each agent run and never forces continuation.

Run `node adapters/pi/check-rpc.mjs omp` from the checkout to verify extension registration with the installed host. The [shared verification guide](../pi/README.md#verification) explains the isolated environment and its limits.
