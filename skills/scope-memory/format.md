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

## Applying events

Before each event evict all expired values throughout the store. Every event including read advances the clock. A read returns exactly {"decision":"use","value":"literal","evidence":[setting_id]}, {"decision":"clarify","value":null,"evidence":[all conflicting live ids at winning scope in increasing order]} or {"decision":"ask","value":null,"evidence":[]}. Evidence is integer event IDs. Report the final read only in batch evaluation. No external actions.
