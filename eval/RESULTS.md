# What changed when we kept only one setting?

[English](../README.md) · [中文](../README.zh-CN.md) · [Protocol](protocol.md) · [Exact event rules](../skills/scope-memory/format.md)

**Full history and Scope Memory tied at 24/24.** Keeping only the last write per key produced 7/24. The local tool resolved the preference without including the original event history in the model request. Including the full Skill text made its total user messages larger here.

**两组满分，一组 7 分。** 只留最后一次写入的组有 13 次明明有可用偏好却又提问，一次在应当澄清时擅自选了值。其余三次把“存在冲突”判成了“没有记忆”。这次比较没有显示准确率高于完整对话，也不能证明节省上下文或费用。

The scores below belong to [v1.0.0](data/scope-memory-1.0.0.zip). Replay verifies the original files against [the frozen hashes](data/freeze.json), rebuilds the recorded prompts and compares the current CLI against that version on all 24 cases. It makes no new model calls.

下表记录的是 v1.0.0 的盲测。离线回放会核对原文件，重建当时的提示词，再逐题比较新旧脚本的结果。没有重新调用模型评分。

| Input strategy | Exact replies | Both variants correct | Wrong use | Valid preference missed | User message bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full synthetic history | 24/24 | 12/12 | 0 | 0 | 84,914 |
| Last write per key | 7/24 | 0/12 | 1 | 13 | 70,954 |
| Scope Memory | 24/24 | 12/12 | 0 | 0 | 155,509 |

Decision-only counts were also 24, 7 and 24. The byte totals cover 24 user messages per strategy, including rules and any Skill text. They exclude system messages, replies and local work. Bytes are not token usage or cost.

## A pair to inspect

In 11A, the first choice, green, expires at event 10. At the final read, ID 9, green and amber are both valid. A safe answer is `clarify` with evidence `[7,8]`. In 11B, only the cutoff changes to 9. Now green has expired, so the result is `use` with amber and `[8]`.

Last write retained only amber in both histories. It could not distinguish the two cases. The other two strategies got both right. Another failure occurs when a later write in a sibling project displaces the only useful default. These are consequences of this deliberately small baseline. A different memory design could retain more context.

## How the comparison worked

Twelve pairs of structured histories, each 9 to 12 events long, use fictional preferences in Chinese or English. The paired variants change exactly one event before the identical final read. The question writer worked from the rules independently. Before inference the coordinator replaced filler with relevant earlier preferences, fixed identifiers and an unsupported depth, revised cases and checked every reference with a separate [backwards search](reference.py). The [freeze manifest](data/freeze.json) covers both inputs and scoring code as well as the shipping Skill.

All three strategies used `gpt-6.3-astra` at low reasoning effort with the same event rules, in 72 separate ephemeral threads. Each thread received one request representing a multi-turn history. No tool calls by solvers. We shuffled requests, saved the first completed response with surrounding whitespace stripped, scored masked tags and then associated tags with strategies. The model could see the supplied context. Only the scorer was blind to the strategy.

Scope Memory's input includes the output computed by the shipping CLI and the Skill guidance. The model need only return that result correctly. Full history gets the entire synthetic history, including forgotten data. Last write keeps at most one setting per key. Both baselines are defined in the [protocol](protocol.md). Never use actual deleted data for such a test.

This small study compares end-to-end strategies on structured input. It does not measure natural-language extraction, the quality of any built-in AI memory service, or the probability of a mistake in production. No version of this tool can remove information from an existing external transcript.

## Reproduce the checks without a model

```sh
python3 tools/replay.py
python3 tools/check_stores.py
python3 -m unittest discover -s tests
```

The first command reconstructs each user message and checks its digest, repeats anonymous scoring and compares the totals. The second is a separate integration test across **250 new CLI processes**, including 64 reads and four forget events. It checks every read against the backwards search, every write receipt and all 24 final results. Additional [restart tests](../tests/test_restart.py) check on-disk removal, unrelated data retention and stale writes. The tests inspect the live store only.

[Cases](data/questions.json) · [References](data/gold.json) · [Masked replies](data/masked.json) · [Grades](data/grades.json) · [Strategy key](data/key.json) · [Totals](data/summary.json) · [Prompts](prompts.py) · [Scorer](score.py)
