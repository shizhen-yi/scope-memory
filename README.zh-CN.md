# Scope Memory

[English](README.md) · [试试两种说法](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?lang=zh) · [下载 Skill](https://shizhen-yi.github.io/shizhen-yi/scope-memory/scope-memory.zip) · [复核盲测](eval/RESULTS.md)

周报默认用中文。你对工作室说，**“只有这份周报用英文。”** 下周，AI 还会继续用英文吗？

一个可单独安装的 Agent Skill，配一份离线 Python 工具。你可以设置默认偏好、临时破例、切换项目、处理冲突或删除记忆。每次采用某条偏好，都能看到它依据的事件编号。

**[只改这一次](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?lang=zh&mode=once&step=3)** → 工作室的下一份周报恢复中文。<br>
**[以后都改](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?lang=zh&mode=set&step=3)** → 工作室以后用英文，新闻组仍用中文。<br>
**[忘记后重启](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?lang=zh&step=7)** → 新进程返回 `ask`，偏好和依据编号都为空。

[这句话该记住吗？](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?lang=zh#intent) 打开手写样例，看看为什么把“只用这一次”记成长期偏好，要到第二份周报才会出错。也可以下载 16 条中英文消息，核对自己的助手。[离线评分方法](eval/intent/README.md#中文)

## 先跑一个例子

只需 Python 3.9 以上版本的标准库，无需账号。持久化存储面向 macOS 和 Linux 的本地文件系统。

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

第三个事件已经用完了那次英文例外。回放不改动输入文件。

## 换进程再读一次

在同一目录执行下面的命令。每行都开一个新进程，使用虚构数据。路径中有符号链接时工具会拒绝访问，所以示例用 `pwd -P` 取得实际路径。

```sh
store=$(mktemp -d)
store=$(cd "$store" && pwd -P)
scope_memory_demo() { python3 scripts/scope_memory.py apply "$store"; }
echo '{"id":1,"op":"set","key":"style","scope":[],"value":"简短"}' | scope_memory_demo
echo '{"id":2,"op":"once","key":"style","scope":["draft"],"value":"详细"}' | scope_memory_demo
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

**第 3 步到底会动哪几条？** 三次 `preview` 在同一份记录上比较不同操作。读取会用掉一次性设置。`withdraw` 只清除草稿范围的那一条。`forget` 连全局默认也会清掉，共两条、两个范围。示例在第 3 步只执行读取。[查看输出字段](skills/scope-memory/format.md#preview-an-operation)。

**查一下进度，会把“仅这一次”用掉吗？** 连续两次运行 `clock` 都返回 `{"clock":2}`，第 3 次事件仍能读到“详细”。再查编号会得到 `{"clock":3}`。如果读取的回执丢了，单凭编号无法确定是哪次操作生效，也找不回已经用掉的设置。先核实情况再决定是否重试。[按两个按钮试一试](https://shizhen-yi.github.io/shizhen-yi/scope-memory/?lang=zh#clock)。

三次读取依次得到“详细”“简短”和 `ask`。写入成功会返回新的时钟编号。接入真实应用时，由宿主通过标准输入传入事件，避免把私人内容写进命令历史。

## 交给 Agent 使用

**只装在当前项目。** 先查看[将要安装的文件](skills/scope-memory/)。如果电脑有 Node.js 和 Python，在一个新项目的根目录用 [Skills CLI](https://github.com/vercel-labs/skills) 联网安装，再离线回放。结果应为 `Chinese`，依据是 `[1]`。

```sh
npx skills@1.11.0 add shizhen-yi/scope-memory --skill scope-memory --project --agent codex --copy --no-telemetry
python3 .agents/skills/scope-memory/scripts/scope_memory.py replay .agents/skills/scope-memory/examples/demo.json
```

**项目先约定代号。** 例如把“客户项目”定为 `client-project`，它的周报就用 `["client-project","weekly"]`。键名和每段代号都区分大小写，长度 1 至 48 个字符，只用英文字母、数字、`_` 或 `-`。偏好内容可以用中文。代号不确定时先问清楚，填成 `[]` 会让规则对所有项目生效。

**手动安装。**

把 [skills/scope-memory](skills/scope-memory/) 整个目录复制到新的 `~/.codex/skills/scope-memory`，或[核对 ZIP 校验码](docs/SHA256SUMS.txt)后解压到该目录。确保 `SKILL.md` 在目录第一层。加载[指令](skills/scope-memory/SKILL.md)后可以这样试。

> 用 $scope-memory 回放虚构的周报样例，告诉我第 4 次操作采用了哪条依据。这次不要创建持久存储。

哪些信息值得记、适用哪个项目、事件如何编号，由用户或接入系统确定。脚本读取[结构化事件](skills/scope-memory/format.md)，自然语言意图仍需单独判断。

- 长期偏好由下级范围继承。`once` 只在完全相同的范围读取一次。
- `conflict` 保留冲突，等待确认，再用 `set` 更新。替代值到期后，同一范围更早的旧值不会复活。
- `withdraw` 只撤回当前范围。`forget` 删除这个键在所有范围的记录，其他键保留。避免把同一个事实复制到多个键中。

## 删除能管到哪里？

专属目录里用一份明文 `state.json` 记录当前有效值和时钟，读取也推进时钟。每位用户单独使用一个私有、不同步的目录，按递增顺序分配事件编号。删除只作用于当前存储。外部对话、输入文件、备份、磁盘残留及平台原生记忆都不在其控制范围内。[存储与恢复说明](docs/storage.md)

## 对照结果

24 道合成多轮题，完整历史与 Scope Memory 都是 **24/24**，每项只留最后一次写入的组是 **7/24**。本轮辅助组携带了 Skill 指令和计算结果，总输入字节数也更大。能验证的是脚本可以在本地选出依据，无需把完整历史交给模型。准确率没有超过完整历史组。

回到仓库根目录，运行 `python3 -m unittest discover -s tests`、`python3 tools/walkthrough.py` 和 `python3 tools/replay.py` 即可离线复核。[盲测方法及局限](eval/RESULTS.md) · [MIT 许可](LICENSE)
