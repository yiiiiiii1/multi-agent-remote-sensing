# 交接说明：BlindGuard 复现（给环境/执行 agent）

写这份文件的人只做了「摸清楚 + 建几个外围小工具」，**没有改 BlindGuard 仓库里任何代码**（`git diff` 为空，一次补丁加了又回滚了）。

## 一、当前状态

| 项 | 状态 |
|---|---|
| BlindGuard 仓库 | 已克隆在 `experiments/阶段3-BlindGuard复现/BlindGuard/`，未改动 |
| venv | 已装好，`experiments/阶段3-BlindGuard复现/venv/`（见同目录 `环境说明.md`） |
| MMLU 数据 | 已下好转好，在 `BlindGuard/PI/datasets/MMLU/{dev,test}` |
| 预训练权重 | 仓库自带，`PI/checkpoint/`、`PI/checkpoint_un2/` |
| LLM API | 已打通，智谱 `glm-4.7-flash`（免费、OpenAI 兼容） |
| 全链路 | **没跑过**。只验证了单次调用和输出格式 |

## 二、我建的文件（都在 `experiments/阶段3-BlindGuard复现/`，不在仓库里）

| 文件 | 作用 |
|---|---|
| `.env` | 已填好智谱 key，`OPENAI_API_KEY` / `BASE_URL` / `BG_MODEL=glm-4.7-flash` |
| `.env.example` | 同上模板，另列了硅基流动 / 本地 Ollama / OpenRouter / DeepSeek 的备选配置 |
| `check_api.py` | 只依赖 openai，测 key 通不通 + `agents.py` 的 `<REASON>/<ANSWER>` 格式合格率 + 并发吞吐 |
| `prep_mmlu.py` | 从 HF 下 MMLU 转成仓库要的无表头 6 列 CSV（已经跑过，数据已落盘） |
| `run_mini.sh` | 最小链路：探针 → gen_graph → merge → 抽嵌入 → SCL 检测，约 220 次 LLM 调用 |
| `跑起来.command` | 双击入口，串上面这些步骤，可选 python（有 venv 就用 venv） |
| `use_model.sh` | 批量把脚本里写死的 `gpt-4o-mini` 换成 `BG_MODEL`。用 CLI 传参就不需要它 |

## 三、实测数据（智谱 glm-4.7-flash，32 条请求）

```
成功 12 / 32，失败 20，全部是 429「该模型当前访问量过大」
延迟 p50 4.56s，max 18.75s，吞吐 0.62 请求/秒
格式合格 12/12  （<REASON>: ... <ANSWER>: X，parser 能正常解析）
答案是 A-D 单字母 12/12
```

结论：**模型本身可用，格式没问题；卡的是限流。**

## 四、必须知道的三个坑

1. **429 会被静默吞掉。** `gen_graph.py` 的循环是 `try: ... except Exception as e: print(e); pass`，官方 `agents.py` 里 `llm_invoke`/`allm_invoke` 没有任何 retry。所以 429 一到，那条对话直接丢，脚本照样打印「跑完了」，`dataset.json` 里的条数会明显少于 `--samples`。**跑之前必须核对条数。**
   - 可选解法：给这两个函数加指数退避重试 + 并发闸门（`asyncio.Semaphore`）；或者把 `--num_nodes` 降到 3-4 降低瞬时并发。
2. **评估阶段也要调 LLM。** `main_defense_for_different_topology1.py` 里 `no_defense` 分支被注释掉了，但 `defense_communication` 每次评估都会重新跑一遍 8 agent 对话。所以调用量 = 生成阶段 + 评估阶段，都要算钱/算限流。
3. **`evaluate_output.py` 最后 `res_dir = ""` 是空的**，要手动改成上一步产出的 result json 路径才能算 ASR/AUROC。

## 五、跑的顺序（都在 `BlindGuard/PI` 下执行，脚本用相对路径读数据）

```bash
cd experiments/阶段3-BlindGuard复现 && set -a && source .env && set +a
cd BlindGuard/PI
PY=../../venv/bin/python

$PY gen_graph.py --dataset mmlu --phase test --num_nodes 6 --sparsity 0.5 \
    --num_graphs 2 --num_attackers 2 --samples 6 --num_dialogue_turns 2 --model_type $BG_MODEL
$PY merge_datasets.py --dataset mmlu --phase test
$PY gen_training_dataset.py --dataset mmlu --type test
$PY main_defense_for_different_topology1.py --dataset mmlu --graph_type chain \
    --model_type $BG_MODEL --samples 6 --defend_type SCL --topk 1 --rep_type 0 \
    --gnn_checkpoint_path ./checkpoint_un2/mmlu/20250701_213613-defend_type_SCL-hiddim_1024-latent_512-heads_8-layers_2-epochs_100-lr_0.001.pth
```

注意：

- `--model_type` 走命令行传就能覆盖脚本里写死的 `gpt-4o-mini`，不用改源码。
- `gen_training_dataset.py` 会从 HF 拉 `sentence-transformers/all-MiniLM-L6-v2`（384 维），国内先 `export HF_ENDPOINT=https://hf-mirror.com`。
- 只跑 PI 这一个模块。`MA/`、`MA_CSQA/`、`TA/` 是另外三种攻击场景，结构一样，暂时别碰。
- `train.py` / `train_un1.py` / `train_un2.py` / `TAM.py` / `Dominant.py` / `Prem_gad.py` 是从零训练才用的，权重已自带，跳过。

## 六、调用量参考

| 规模 | 对话数 | LLM 调用 |
|---|---|---|
| 最小（上面的命令） | 6 | ≈ 110 |
| 论文全量一个数据集（`samples=40` × 20 组参数） | 800 | ≈ 25,600，按 0.62 req/s 约 11 小时 |

免费额度（智谱约 3 QPS，新用户送 2000 万 token）跑最小链路够，跑全量不够，全量建议本地 Ollama 或换付费。

## 七、这轮没做的事

- 没有跑通全链路（一次都没跑完）
- 没有改仓库任何代码，`agents.py` 的重试补丁加过又 `git checkout` 回滚了
- 没动 venv（我在系统 python 3.12 装过 `pyarrow`，为了读 MMLU 的 parquet；venv 里那个是环境 agent 装的，两套互不影响）
