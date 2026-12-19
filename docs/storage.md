# Local storage and recovery

The CLI accepts three commands. `replay` reads an explicit fictional history and starts empty on every call. `apply` reads one JSON event on stdin and updates a directory on a local POSIX filesystem. Do not replay archived input into an active store. Replaying old input in a new store can reproduce forgotten data.

## Store contract

Give one trusted caller a new private directory, one per user, with mode `0700`. The parent must already exist. Resolve trusted temporary paths with `pwd -P`. Avoid symlinked ancestors, linked files, shared computers, cloud sync and network mounts. The host must authenticate the caller. Scope is a preference selector, never a permission system.

The only steady-state file is `state.json`, plain text with mode `0600`. It contains the clock and the remaining entries. Each successful `apply` takes an exclusive advisory directory lock, checks the store, writes and syncs a private temporary file, replaces the state and attempts to sync the directory. Use the CLI exclusively. This design assumes a trusted local directory without hostile modifications. There is no guarantee against power loss or a simultaneous outside writer.

Every event advances a caller-assigned clock. The safe next ID is greater than the current clock. A read can expire entries or consume a one-time setting. If two calls propose the same ID, at most one can commit. A rejected update never authorizes reissuing the request under another ID. If a read result is lost after the replacement, there is no historical receipt to recover that one-time value. Ask the user before trying again.

## Preview before committing

[Preview an operation](../skills/scope-memory/format.md#preview-an-operation) to distinguish one-time consumption, expiry and intentional removal. The CLI locks the directory while it reads a snapshot and runs the same transition logic on that snapshot in memory. It never writes the result or removes abandoned temporary files. It cannot recover lost receipts.

A preview releases its lock before a later `apply`. For an immediate decision use the next consecutive ID. If the stored clock is 9, preview ID 10 and check the report shows clock 9. Apply exactly that same event only if authorized. A concurrent write will make 10 stale. With a jump to 15, a write at 12 could change the outcome while 15 remains valid. A preview does not reserve anything.

## Inspect progress without reading a preference

From the installed Skill directory, run `python3 scripts/scope_memory.py clock "$store"` with the existing store path. After event 2 this prints `{"clock":2}`, even if a one-time preference is waiting. No event is applied. The command takes the same directory lock as a writer and validates the committed state. It leaves matching temporary files alone. It does not create a directory or file, advance expiry, return preferences or recover past results. A missing, empty or invalid store gives exit 2 and no standard output.

This is the latest stored event ID at the time of inspection. IDs can skip numbers. It is neither a count of events nor proof of which operation committed. Another caller may advance the clock immediately. If a reply was lost, reconcile with the caller before deciding what to do. Do not automatically retry with a larger ID.

## Handling failures

- Exit 2 means the operation was rejected or unconfirmed. Stop on failure. Check the directory name, permissions, event shape, ID and the local state clock. Keep raw preferences out of logs.
- The writer reserves names of the form `.scope-memory-<32 lowercase hex digits>.tmp`. With a valid current state, matching private leftovers from interrupted writes are removed on the next accepted `apply` under the lock. Unexpected files abort the operation. A leftover without any current state requires manual inspection. Do not rename a partial file into service.
- Keep the directory separate from repositories, backups, raw transcripts, shell history and external caches. An absent store starts empty on `apply`. Restoring an old copy of the store can restore old data and the old clock. The CLI cannot prevent this.
- A successful `forget` removes every current entry for one exact key and preserves unrelated entries and the clock. It makes no claim about the same text under other keys, deleted filesystem blocks, other devices, hosted models, conversation history or external archives.

The [restart tests](../tests/test_restart.py) inspect surviving files, reject stale IDs and preserve a different key. The [process replay](../tools/check_stores.py) starts a new process for each event in the synthetic study.
