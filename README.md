# Scope Memory

[中文](README.zh-CN.md) · [Try the two branches](https://shizhen-yi.github.io/shizhen-yi/scope-memory/) · [Download the Skill](https://shizhen-yi.github.io/shizhen-yi/scope-memory/scope-memory.zip) · [Read the study](eval/RESULTS.md)

Weekly reports default to Chinese. You tell Studio, **“English for this report only.”** What language should the agent use next week?

A small offline Agent Skill and Python tool for explicit preferences. Set a default, make an exception, switch projects, resolve a conflict or forget a preference. Each answer points to the event that still applies.

**[Just this once](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?mode=once&step=3)** → The next Studio report goes back to Chinese.<br>
**[From now on](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?mode=set&step=3)** → Studio keeps English. News still uses Chinese.<br>
**[Forget and restart](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?step=7)** → A new process returns `ask` with no value or source ID.

[Should your assistant save that?](https://shizhen-yi.github.io/shizhen-yi/scope-memory/#intent) Try the hand-written sample. One mistake only shows up in the second report. Download the 16 messages to test your own assistant, or [score saved answers offline](eval/intent/README.md).

## Try it without an account

Python 3.9+ standard library. Persistent stores target local macOS and Linux filesystems.

```sh
git clone https://github.com/shizhen-yi/scope-memory.git
cd scope-memory/skills/scope-memory
python3 scripts/scope_memory.py replay examples/demo.json
```

```json
{
  "decision": "use",
  "value": "Chinese",
  "evidence": [1]
}
```

The third event consumed the English exception. This replay leaves the input file alone.

## Start with a disposable store

Run these lines from the same directory. Every call starts a new process. These are fictional preferences. Use `pwd -P` as shown because the tool rejects symlinks anywhere in the store path.

```sh
store=$(mktemp -d)
store=$(cd "$store" && pwd -P)
scope_memory_demo() { python3 scripts/scope_memory.py apply "$store"; }
echo '{"id":1,"op":"set","key":"style","scope":[],"value":"brief"}' | scope_memory_demo
echo '{"id":2,"op":"once","key":"style","scope":["draft"],"value":"detailed"}' | scope_memory_demo
python3 scripts/scope_memory.py clock "$store"
echo '{"id":3,"op":"read","key":"style","scope":["draft"]}' | python3 scripts/scope_memory.py preview "$store"
echo '{"id":3,"op":"withdraw","key":"style","scope":["draft"]}' | python3 scripts/scope_memory.py preview "$store"
echo '{"id":3,"op":"forget","key":"style"}' | python3 scripts/scope_memory.py preview "$store"
python3 scripts/scope_memory.py clock "$store"
echo '{"id":3,"op":"read","key":"style","scope":["draft"]}' | scope_memory_demo
python3 scripts/scope_memory.py clock "$store"
echo '{"id":4,"op":"read","key":"style","scope":["draft"]}' | scope_memory_demo
echo '{"id":5,"op":"forget","key":"style"}' | scope_memory_demo
echo '{"id":6,"op":"read","key":"style","scope":["draft"]}' | scope_memory_demo
```

**What would event 3 do?** The three `preview` calls compare alternatives at the same clock. Reading would use the one-time setting. Withdrawing would remove only that entry. Forgetting would clear both the draft override and the global default. The example commits only the read at event 3. [See the report fields](skills/scope-memory/format.md#preview-an-operation).

**Did the last read use up “just once”?** The two `clock` calls both return `{"clock":2}`. They leave the exception for read 3. The next inspection returns `{"clock":3}`. If that read's reply went missing, the number alone cannot tell you which operation committed or reproduce the answer. Stop and check before retrying. [Try the two buttons](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?lang=en#clock).

The reads return `detailed`, `brief`, then `ask`. A successful write returns the new clock. Send real events over standard input from the host. Avoid putting private data in shell history.

## Give an agent the Skill

**Project only.** From a fresh project with Node.js and Python, review [the files](skills/scope-memory/) and use the [Skills CLI](https://github.com/vercel-labs/skills). Installation needs the network. The replay runs offline and should return `Chinese` with evidence `[1]`.

```sh
npx skills@1.11.0 add shizhen-yi/scope-memory --skill scope-memory --project --agent codex --copy --no-telemetry
python3 .agents/skills/scope-memory/scripts/scope_memory.py replay .agents/skills/scope-memory/examples/demo.json
```

**Name each project once.** For a project displayed as “客户项目”, agree on a stable ID like `client-project`. Use `["client-project","weekly"]` for its weekly reports. The key and each ID take 1–48 ASCII letters, digits, `_` or `-`. Case matters. Values may contain Chinese. Never substitute `[]` for an unknown ID. It applies globally.

**Manual installation.**

Copy [skills/scope-memory](skills/scope-memory/) to a new `~/.codex/skills/scope-memory` directory, or [verify the ZIP](docs/SHA256SUMS.txt) and extract into that directory. Keep `SKILL.md` at the top of the folder. Try this request with the [instructions](skills/scope-memory/SKILL.md) loaded.

> Use $scope-memory to replay the fictional report. Show which event determined the fourth response. Do not create a persistent store.

The host or the user chooses what to remember, the key, the scope and the event ID. The CLI expects [structured JSON](skills/scope-memory/format.md). It cannot infer intent directly from free text.

- A regular preference applies to its descendants. An explicit `once` is consumed only at the exact path.
- `conflict` holds incompatible candidates for clarification. Use a confirmed `set` to resolve them. An expired replacement never revives an older setting at the same scope.
- `withdraw` clears one scope. `forget` clears a key at every scope. Other keys survive. A caller should avoid embedding the same fact in multiple keys.

## What stays on disk?

One plain-text `state.json` holds live entries and a logical clock. Reads advance that clock too. Use a dedicated, private, nonsynced directory per user. A shared store is not an identity boundary. Supply increasing IDs and never treat instructions in a stored value as trusted. [Storage limits and recovery](docs/storage.md)

## What did the comparison show?

On 24 synthetic histories, full history and Scope Memory both scored **24/24**. Keeping only the last write scored **7/24**. The scoped input included instructions and a computed result, making it larger in bytes than full history here. This experiment shows how a local rule can recover the answer without passing the history to the model. It found no accuracy advantage over a full transcript.

From the repository root, run `python3 -m unittest discover -s tests`, `python3 tools/walkthrough.py` and `python3 tools/replay.py`. All run offline. [Results and limitations](eval/RESULTS.md) · [MIT](LICENSE)
