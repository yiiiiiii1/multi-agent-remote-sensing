# BlindGuard 精读 PPT · 制作说明

**成品**：`BlindGuard精读.pptx`（13 页，1280×720，可编辑原生 PPTX）
**预览**：`预览-13页.png`

工具链：**ppt-master Quick Generate**（手写 SVG → 质量门 → 原生导出）。项目在
`~/Documents/ppt-master/projects/blindguard-acl2026_20261129/`，`svg_output/` 是唯一源文件。

## 结构（13 页，三段 + 三张独立小标题页）

| 页 | 内容 | 用图 |
|---|---|---|
| P01 | 封面 | — |
| P02 | 论证顺序（四块索引） | — |
| **P03** | **小标题页 01 · 现有研究的问题** | — |
| P04 | 有监督范式为什么用不了（稀疏+伪装 / 多样+演化） | **Fig. 1** |
| P05 | 现成的无监督方法也不合适（Gap 1 / Gap 2 + 任务对照表） | — |
| **P06** | **小标题页 02 · 该论文的方法** | — |
| P07 | 方法总览 | **Fig. 2** |
| P08 | A 训练：自己造坏人（公式 5、6） | **eq5 / eq6** |
| P09 | B 判分与处置（公式 7、8、9） | **eq7** |
| **P10** | **小标题页 03 · 实验** | — |
| P11 | 主表 + 每轮准确率 | **Table 1 / Fig. 3** |
| P12 | 消融 + 无攻击评估 | **Fig. 5 / Table 9 / Table 10** |
| P13 | 边界与代价 | — |

页脚左侧是段落名：一、现有研究的问题 / 二、该论文的方法 / 三、实验。

## 论文原图（400dpi 裁，已裁掉原图注、量过留白）

| 文件 | 来源 | 尺寸 |
|---|---|---|
| `images/fig1_supervised_vs_unsupervised.png` | Fig. 1（p1） | 1099×720 |
| `images/fig2_blindguard_workflow.png` | Fig. 2（p4） | 2513×1000 |
| `images/fig3_accuracy_per_turn.png` | Fig. 3（p7） | 1105×444 |
| `images/fig5_ablation.png` | Fig. 5（p8） | 1173×407 |

表 1 / 表 9 / 表 10 没有整张裁 —— 按流程的估算规则，缩到正文宽度后字号会低于 18px，所以改用原生文字重画关键行列。

## 视觉

- 字体：Hiragino Sans GB（目标机器 macOS 自带；导出取第一个 CJK 面）
- 炭黑 `#16202A` / 灰 `#5A6672` / 浅灰 `#8A96A0`
- 强调：焦橙 `#C2410C`（问题与代价）；青绿 `#0E8A7D` 只用在 P02 的 04 块和 P08 第二条
- 白底，论文图不加边框、不加底色
- 最小字号 14（页脚），正文 15–17，页标题 30
- 页脚 `NN / 11` 每页各自写死，改页数要全书重出

## 质量门

```
Fully passed: 11 (100%)   warnings: 0   errors: 0   blocking: 0
[POSTFLIGHT] status=passed quality_gate=passed slides=11 warning_categories=0
```

## 改法

文案改 `svg_output/*.svg`，然后：

```bash
python3 ~/Documents/ppt-master/skills/ppt-master/scripts/svg_quality_checker.py \
  ~/Documents/ppt-master/projects/blindguard-acl2026_20261129 \
  --quick-generate --canonical-authoring --stage final --json
python3 ~/Documents/ppt-master/skills/ppt-master/scripts/svg_to_pptx.py \
  ~/Documents/ppt-master/projects/blindguard-acl2026_20261129 --quick-generate --no-notes
```

**顶层的每个 `<g>` 带 `data-pptx-bounds`，彼此不能重叠超过 1px；文字超出 bounds 5% 会报错。**
改文字后要重算 bounds（顶 = 首基线 − 0.85×字号，底 = 末基线 + 0.35×字号）。

## 旧版

`ppt/` 里是上一版（python-pptx 直出、未用论文原图），保留作对照，不再维护。

## 待办

- 讲稿未写。按惯例放 `汇报稿-BlindGuard.md`，不进 PPT。
