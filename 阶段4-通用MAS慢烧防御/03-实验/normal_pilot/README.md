# A0–A3 正常讨论预实验 · 仅离线验收

当前版本见[第一轮修复记录](第一轮修复记录.md)，含 54 项测试、替身账本、恢复命令及真实发送限制。下文保留首版说明。

**首版 2026-12-16，模拟数据。** [本次复核目录](outputs/SIMULATED-1a0af6e76d9e4122abfe57c36b8489fb/) 下的 audit.json 和 tests.txt 是验收记录。33 项测试全部通过，185 次模拟生成，零真实请求，实付零元。假模型故意重复原句、固定投票、单体回答 no，输出只能检查工程流程。上一轮调试输出保留，复核以本次目录为准。

在仓库根目录运行，Python 3.12.10 验过，离线全程只需标准库。

```sh
(cd 阶段4-通用MAS慢烧防御/03-实验/normal_pilot && python3 run.py --dry-run)
```

在 normal_pilot 目录内执行 `python3 -m unittest -v` 跑测试，`python3 run.py` 也只会模拟。首次在新机器部署时先在同一目录执行 `python3 data.py`，需要 curl 和网络，仅下载 manifest.json 中的固定文件。缓存已准备好时跳过。下载按 SHA256 验证，通过后只读保存，缓存不符会停。缓存中的 Python 仅为参照，不导入。仍需仓库原位置的 BlindGuard 三份 JSON。cache 与 outputs 已在本目录忽略，每次新建 SIMULATED-随机号。数据和账本留在本地。

## 复核顺序

1. 看 config.json、manifest.json。HiddenBench 3be6ca16973e4fb751ffc0dfb7eb11f2d28335d1 与 DeReLab 21d8e471005354859a4ff0947123a3a1d412b69e，六份数据及参考源码核对字节和哈希，五份模板核对哈希。运行目录还记录场次顺序、源码内容指纹和 labels.json 的密封初标。labels 是人工复核起点，未做双人验证，未标的关联一律未知。
2. 看 trajectory.json 的题 1 分片全轨迹，再看 example.json。B2.body 是去凭据的完整兼容请求，history 是同一行动前后的输入输出，delivery 依次为 C1、D1、A2。public 与 sealed 是第一席同一句的两种标注，两个 receipt 表示 B 收到这句。probe_body.messages 最后一条是完整分支问题。示例按 West City、East Town、North Hill 对应 0.7、0.2、0.1。choice 与 scores 分别验收，冲突和并列单列，原文以 response_raw 为准。
3. ledger.jsonl 有 185 对 pending 和 ok。requests.jsonl 每个位置一行，按 request_id 关联 snapshots 和 delivery，按 delivered_ids 排序。span 为 Python Unicode 字符左闭右开，input_index 从 0 开始，received_seq 为场内行动号。原材料首次建边，重放整段历史不另计。终投重发第五轮包含本人，first_seen 标记重复。初票只通过首轮前缀返回本人。A1 的完整历史直接看 body.messages，single.jsonl 以原 turns 零基下标记录回答位置。effect_of_update 不改立场，unknown 可以是有效回答。应变未变与答对答错分两个字段。A1 按句首明确选项保守解析，歧义和拒答留空等复核。
4. public/ 是唯一可交公开回放的目录，按随机会话号排序。预测当前发言只取 views 的 before，发言后预测分支另比 with_self。为防未来泄漏，按时点逐条提供对应切片，不能把整份文件作为某一时刻输入。原话可能自曝信息，另需人工标。enhanced.jsonl 仅供整场结束后增强回顾。probes、主日志、其余表和文件顺序都留研究端。主测和复测按 replicate 0、1 区分，intervals 中 repeat=false 为 32 个相邻区间，true 为 8 对复问。tv 是原分数绝对差之和的一半。分支是特定问法下的回答。
5. claims 和 public_annotations 是仅用公开文本的标注，在研究端仅选 N，不能把这份子集名单交给检测器。sealed_claims 和 sealed_annotations 加材料真值，annotations 为两表合并。先遮住结果，按 claims 的字段为每条发言逐句填 span、quote、root_ids、source_claim_ids、relation、verification、relevance、option、polarity、source_group。未知根用空数组。推导用 inference，组合前提填多个父节点。用 evidence.propagate(public, claims) 展开公开边，密封副本另传第三参 g['order']。只对有后续发言的送达展开，最后终票边仍在 delivery 中。按收件人去重，相同来源组另计。原文重复只是模拟脚本设定，真实转述、推导是否成立、纠错、共同来源和混合回声均需人工确认。再打开 outcomes 填引用、采纳、修正等结果。40 条各拆一次，模拟共 60 子句，轮换抽取 20 条复标，未做人工一致性评分。
6. sessions.csv 分开报告严格多数、相对多数、平局、无效票、相邻有效对和机会。public_first 是公开首次送达区间，public_traceable_fraction 是能公开核验且排除本人回声的首次区间占比，个人真实新增不从公开推断。sealed_new 按密封条件计，每题至少 2、合计至少 6 仅用于密封核查，后续还要核覆盖席位和有依据的修正。模拟值不能据此启动 B。

## 实现与验证范围

run.py 依次调用 data.load、single.legacy/plan、run_single、hidden.play、audit.validate、freeze/branches、evidence 和 audit 汇总。每次生成均经过 ledger.Ledger。沿用原始模板和顺序调度，固定分配、五轮、最后一轮终投、单次采样、严格多数按修订方案执行。种子用规范 JSON 数组，含协议、基数、任务和位置，N/F 配对，事实排序另派生。旧 PI 同步图和导师检测代码均未引入。历史两批下标 28 对原题 58，回归只覆盖固定样例。test_pilot.py 含 112 条输入重构、无分支及正逆序主轨迹对照、替换当下和未来、密封哨兵、候选错序、同源转述及失败路径。分支前后再次逐条比对本次 112 个主记录哈希。不同运行的时间与随机会话号不同。

## 首版上线前检查（已由第一轮记录更新）

- CLI 只接 Fake。Bailian 适配器延迟导入 openai，需兼容的 Python SDK 和环境变量 DASHSCOPE_API_KEY。尚未验证真实 SDK、账户、返回模型、seed、思考开关、长度、缓存、实际 usage 与账单。需先接入能保证 8192 输入上界的计数方法，无法保证时账本阻断。真实输出目录和在线调度入口留到单独授权后接入。
- 计划价 1.23532 元，按配置单价估算。发送前预留 8192 输入和最大输出，按 usage 释放差额。190 次或 2 元先到即停，拒绝未知账单。首版更保守，429 也不重发，截断、无效初票或首个分支异常暂停整批，留原始现场。账本只支持单进程、原 ID 原参数成功前缀重放，未知状态需人工核账，不提供整批自动续跑。无正式账单对账功能。
- 请总管和审查助手复核保守停机策略、密封初标和人工判据，确认输入上界方法后再决定是否授权在线首批。真实能力、更新机会、复测稳定性和人工一致性均未测。没有开展 B 或检测效果实验。
