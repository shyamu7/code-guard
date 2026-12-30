# Six small changes worth reviewing

These are synthetic examples for the default rules in [v0.5.0](https://github.com/shyamu7/code-guard/releases/tag/v0.5.0). They use no project configuration. Copy a pair into a fresh, disposable Git directory to try it. The snippets are inputs to the analyzer, so you do not need to run the code or install six language toolchains.

1. Install the [standalone CLI](../README.md#standalone-cli). Create a new empty directory and run `git init -q` there.
2. Save the first block under the exact filename in its heading. Run the matching command in the table. An error exits with 1. A warning alone exits with 0.
3. Replace that file with the second block and repeat the command. Expect exit 0 and no findings for these particular replacements. Check `checked_files` as well as the exit code.

| Language | Command | First finding | Level |
|---|---|---|---|
| Python | `code-guard check --files cart.py --format json` | `py-mutable-default` | Error |
| TypeScript | `code-guard check --files count.ts --format json` | `ts-explicit-any` | Error |
| Java | `code-guard check --files Receipt.java --format json` | `java-uppercase-year` | Error |
| Rust | `code-guard check --files port.rs --format json` | `rust-unwrap` | Warning |
| Swift | `code-guard check --files Profile.swift --format json` | `swift-force-unwrap` | Warning |
| JavaScript | `code-guard check --files save.user.js --format json` | `js-empty-promise-catch` | Error |

## Python · cart.py

Two customers add items without passing a cart. Do they receive separate lists?

```python
def add(item, cart=[]):
    cart.append(item)
    return cart
```

Create a fresh list when the caller omits the cart. Preserve the identity of an explicitly supplied empty list.

```python
def add(item, cart=None):
    if cart is None:
        cart = []
    cart.append(item)
    return cart
```

## TypeScript · count.ts

This helper counts selected IDs. With `any`, a caller can pass a number and read an undefined length.

```typescript
export function count(ids: any): number {
    return ids.length;
}
```

Express the actual input contract. Check callers with the TypeScript compiler. Data arriving over the network still needs validation at the boundary.

```typescript
export function count(ids: readonly string[]): number {
    return ids.length;
}
```

## Java · Receipt.java

A receipt needs the calendar date. A week-based year can differ from the calendar year near New Year's Day.

```java
import java.time.format.DateTimeFormatter;

class Receipt {
    static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("YYYY-MM-dd");
}
```

Use an ISO calendar date and test both sides of the year boundary. Keep a week-based year when the product really displays week dates.

```java
import java.time.format.DateTimeFormatter;

class Receipt {
    static final DateTimeFormatter DATE = DateTimeFormatter.ISO_LOCAL_DATE;
}
```

## Rust · port.rs

A mistyped port crashes the process before the caller can explain what went wrong.

```rust
fn port(raw: &str) -> u16 {
    raw.parse().unwrap()
}
```

Let the caller handle the parse error. Update callers for the new return type. Check an invalid string, a valid port and a number above 65535.

```rust
fn port(raw: &str) -> Result<u16, std::num::ParseIntError> {
    raw.parse()
}
```

## Swift · Profile.swift

The profile view may render before the name arrives.

```swift
func label(_ name: String?) -> String {
    return name!
}
```

If the UI can defer rendering, keep the missing value explicit. Check how the view distinguishes a missing name from an empty one.

```swift
func label(_ name: String?) -> String? {
    return name
}
```

## JavaScript · save.user.js

A rejected save can look successful to the caller because the empty rejection handler resolves the chain.

```javascript
function save(store, draft) {
    return store.write(draft).catch(() => {});
}
```

Return the original promise so the caller can display the failure and retain the draft. Verify that the caller actually handles rejection.

```javascript
function save(store, draft) {
    return store.write(draft);
}
```

## Going further

Use the [rule reference](../plugins/code-guard/references/rules-reference.md) for thresholds and the [manual evaluations](../evals/README.md) to verify how an agent explains results. Passing a static check does not establish behavioral equivalence.
