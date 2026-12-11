# 模板工程（14 页版式）

这就是 BlindGuard 那个成品用的版式，14 个 SVG 全在 `svg_output/`。
**结构和坐标不用动，改文字和图片就行。**

## 建档

```bash
SKILL_DIR=~/Documents/ppt-master/skills/ppt-master
PROJ=~/Documents/ppt-master/projects/<你的项目名>_$(date +%Y%m%d)

python3 "$SKILL_DIR/scripts/project_manager.py" init <你的项目名> --quick-generate
cp -R svg_output/*.svg "$PROJ/svg_output/"
mkdir -p "$PROJ/images"
```

## 八张图自己裁

模板里引用了这 8 个文件名，**必须自己裁好放进去**（用 `../crop.py`）：

| 文件名 | 是什么 | 放在哪页 |
|---|---|---|
| `fig_supervised_vs_unsupervised.png` | 论文的动机对比图 | P04 |
| `fig_method_overview.png` | 论文的方法总图 | P07 |
| `eq_train_noise.png` | 训练第一个公式 | P08 |
| `eq_train_loss.png` | 训练损失公式 | P08 |
| `eq_score.png` | 打分公式 | P09 |
| `tbl_main.png` | 主结果表 | P11 |
| `fig_per_turn.png` | 逐轮曲线 | P12 |
| `tbl_cross.png` | 跨条件泛化表 | P12 |
| `fig_ablation.png` | 消融图 | P13 |
| `tbl_ablation.png` | 消融表 | P13 |
| `tbl_attackfree.png` | 无攻击评估表 | P13 |

> 文件名可以改，改完记得同步 SVG 里的 `href="../images/xxx.png"`。

裁法：

```bash
python3 ../crop.py paper.pdf --list                          # 先看这页有什么
python3 ../crop.py paper.pdf --page 5 --anchor "(5)" --out ../deck/images/eq_train_noise.png
python3 ../crop.py paper.pdf --page 12 --anchor "Table 1:" --above 120 --x 72 520 --out ../deck/images/tbl_main.png
python3 ../crop.py paper.pdf --page 1 --box 308 194 532 358 --out ../deck/images/fig_supervised_vs_unsupervised.png --dpi 400
```

**裁完逐张打开看**：顶部有没有混进正文、底部有没有切掉编号、右边有没有切掉列。

## 改文字

每个 SVG 里，`<text>` 和 `<tspan>` 的内容就是文案。

改的时候记住两条：

1. **别让字变长太多** —— 文本框的 bounds 是算好的，字变长会溢出报错。
   中文一行控制在 15–20 字；超了就删字，不要缩字号。
2. **改完跑 `build.sh`**，它会告诉你哪页溢出、哪两个块重叠。

## 改页数

- 加页：复制一个结构相近的 SVG，改文件名序号，**全书页码 `NN / 总页数` 要一起改**
- 删页：删文件 + 改页码 + 改 P02 目录的索引

## 出片

```bash
../build.sh ~/Documents/ppt-master/projects/<你的项目名>_<日期>
```
