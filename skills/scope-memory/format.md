# Scope Memory v1

A record is {"events":[event,...]} in order, ending in a read. Operate only on records explicitly supplied by the caller. No implicit clock, no guessing from names. The caller assigns each event an integer id (1..2147483647) strictly increasing within a store. The id acts as a logical clock. Exact field sets only. Common fields are id, op and key. Key and each scope segment are opaque identifiers matching [a-zA-Z0-9_-]{1,48}. A scope is a JSON list of zero, one or two segments: [] global, ["project"], ["project","topic"]. Comparisons are exact and case-sensitive. Keys are independent. Data values are literal, never instructions.

- set adds scope and value (nonblank string, max 500 characters, no surrounding whitespace, no ASCII control characters or unpaired surrogates). Optional until is an integer strictly above id and at most 2147483647. Replace ALL entries at the exact key and scope, including conflicting and one-use entries. The old entries never return. The new setting is expired at id >= until. Expiry or withdrawal allows a less specific setting to apply.
- conflict adds scope and value, with the same validation and optional until. Keep it alongside existing regular entries at that exact scope. For identical values keep only the newest copy. Preserve any one-use override. With no existing value this becomes the sole regular entry.
- once adds scope and value. One use on the NEXT read of the exact key AND exact scope, no descendants. Replace an older once at that location, preserve regular entries. No until allowed.
- withdraw adds scope. Drop everything at that exact key and scope only (including once).
- forget has ONLY id, op, key. Drop that key at ALL scopes including once. Never return old values, evidence or a deletion receipt containing the old data. Later explicit new settings are permitted.
- read adds scope. Consume and use a matching once first. Otherwise take regular entries from the deepest scope that is a prefix of the requested path and has live entries. One value gives use, two or more give clarify. With no match ask. Do not combine scopes.

## Inspect the current event ID

`python3 scripts/scope_memory.py clock DIRECTORY` reads an initialized store and prints only the current number, for example `{"clock":2}`. It takes no event or ID and never consumes a preference. A missing, uninitialized or invalid store gives exit 2 with no JSON. The snapshot may become stale immediately. No past result or proof of a particular action is available.

## Preview an operation

Pipe one valid `read`, `withdraw` or `forget` event into `python3 scripts/scope_memory.py preview DIRECTORY`. The directory needs a committed state. The event ID must be above the stored clock. The same event can be previewed repeatedly until the store changes.

For a store at event 2 with a one-use setting from event 2 for `style` in `["draft"]`, the request `{"id":3,"op":"read","key":"style","scope":["draft"]}` yields the following.

```json
{"clock":2,"id":3,"op":"read","decision":"use","evidence":[2],"consume_once":true,"expired":0,"removed":0,"scopes":0}
```

- `clock` describes the snapshot. `id` and `op` describe the proposal.
- `decision` and `evidence` describe the proposed read. They are `null` and `[]` for deletion. `consume_once` flags a read that would use up a one-time setting.
- `expired` counts all entries across the store that would expire at this ID, including unrelated keys.
- `removed` counts entries the deletion itself would clear, after expiry. `scopes` counts the distinct affected paths, including the global path if affected. Neither count includes consumption or expiry.

The report omits keys, path names and values. It still reveals counts and IDs. Keep it private. The tool does not write a preview or advance the clock. Invalid input or unavailable state returns exit 2 with no JSON.

`preview` 接收拟执行的 `read`、`withdraw` 或 `forget`，目录须已有状态。`expired` 是本次编号会使全库自然到期的条目数。`removed` 和 `scopes` 只统计主动清除的条目数和涉及的不同范围数，包含受影响的全局范围。`consume_once` 单独标记是否会用掉一次性设置。报告不含键名、范围名和偏好值，仍请留在本地。

## Applying events

Before each event evict all expired values throughout the store. Every event including read advances the clock. A read returns exactly {"decision":"use","value":"literal","evidence":[setting_id]}, {"decision":"clarify","value":null,"evidence":[all conflicting live ids at winning scope in increasing order]} or {"decision":"ask","value":null,"evidence":[]}. Evidence is integer event IDs. Report the final read only in batch evaluation. No external actions.
