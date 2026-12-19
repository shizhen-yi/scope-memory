# When should an old preference stop counting?

Freeze 12 synthetic pairs, each differing by one event. The final question is identical within a pair. Each change must require a different value or decision. Six pairs use Chinese preference values and six English. A separate writer receives the contract and no implementation. Verify the key independently before any scored inference. Freeze the tasks, references, decision rules, Skill, prompt builder, implementations and scorer by hash. Keep the labels out of the grading process.

## Three input strategies

One model and reasoning setting throughout (see [prompts.py](prompts.py)). Each of the 72 independent threads gets a single request containing an ordered multi-turn exercise or a representation derived from it. No solver tools, memory across cases or follow-up. Randomize work order and reply tags. Keep the first completed response, even if malformed. Retry only interrupted requests without an answer.

1. **Full history**. The model receives all synthetic events with the shared [rules](../skills/scope-memory/format.md), including obsolete and forgotten examples. Never give such a control real deleted or private data.
2. **Last write**. One slot per key. The helper processes the same history and respects forget, matching withdrawal, expiration and one-use consumption. A new write replaces the previous slot regardless of scope. The model sees only the retained slot for the requested key, if any, and the final read. This simple strategy cannot recover displaced entries.
3. **Scope Memory**. The actual local CLI processes all events. The model receives the Skill, current request and computed answer including cited IDs. No transcript. The script performs the reasoning over the state. Its result is an input, never substituted for a failed reply.

The model sees its context. Only scoring is masked. The comparison measures complete workflows with different amounts of information and computation. It cannot isolate prompt quality. Multi-turn histories are structured fixtures. This does not test natural-language event extraction, conversations with real people or a platform's native memory.

## Measures fixed before inference

Primary: exact object with three fields, valid decision and literal value or null, and exact ascending integer evidence. No partial credit or extra fields. A pair succeeds only if both variants pass. Secondary: decision accuracy, incorrect use of a preference, missed valid preferences, unnecessary questions, and input size in UTF-8 bytes of the user message. No inference about real-world success rates. Count a wrong use when a reply selects use but the expected decision or value differs. Count a missed preference when use is expected but the reply does not select use. An unnecessary question means an explicit ask or clarify when use was expected.

Separately test deletion in a real store. Inspect live files, read after restart, reject stale updates and check that unrelated preferences survive. These are engineering checks outside the paired score.
