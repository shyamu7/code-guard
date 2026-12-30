---
name: check
description: Review incremental Git changes for Code Guard violations or investigate an end-of-turn warning. Use for changed code, not whole-repository audits or unrelated tasks.
---
Run the trusted absolute executable configured in CODE_GUARD_BIN from the target Git root.

```sh
"$CODE_GUARD_BIN" check --repo . --format json
```

Check the baseline and file list. For a staged review add --staged. For a repository without a first commit, use --files with explicit relative paths. Report the rule, location, impact and suggestion without exposing secret values. Distinguish warnings from blocking errors. Exit 2 or no matching files does not establish a clean result. Never change files, lower thresholds or install hooks on a review request.
