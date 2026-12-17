# Provable Sequential Detection of Multi-Step Manipulation in LLM Multi-Agent Systems：专项英文文献调研报告

本次检索以英文关键词对六个方向进行了交叉检索，并优先核查 arXiv、ACL Anthology、NeurIPS/OpenReview/PMLR、JASA、Annals of Statistics、Biometrika、PVLDB、IEEE/ACM 及作者官方代码仓库。第一轮纳入约 30 篇具有实质关联的论文；其中对 GAIT、Amplify, Don’t Create、BlindGuard、Multi-LLM Debate、source-dependence truth discovery、Model-X sequential conditional-independence testing、SAVI/e-process、quickest change detection 等重点工作进一步打开全文或正式全文页面核查方法、公式、假设与局限。对未能确认作者官方代码、正式发表状态或完整元数据的项目均保守标记，没有据此推断“未开源”或“无人研究”。

**完整可归档 Markdown 报告：** [下载专项研究报告](sandbox:/mnt/data/llm_mas_sequential_detection_deep_research_zh.md)

## 执行摘要

你目前最核心的
\[
P_0(S_{i,t}\mid S_{i,t-1},I_{i,t})
\]
有相当扎实的跨领域理论基础，但“条件化信念更新”本身不能视为新的数学思想。DeGroot 模型用随机权重矩阵表示社会意见的线性更新；Friedkin–Johnsen 类模型进一步允许旧观点、外生信息和 stubbornness 同时起作用，因此“收到反方信息后仍合理坚持原观点”完全可以处于正常动力学内部，而不应天然被当作异常。citeturn514966search9turn788528view4 在 LLM 场景中，NeurIPS 2024 的 *Multi-LLM Debate* 更直接：其 Lemma 4.2 将其他 agents 的回复写成对 latent concept posterior / generation probability 的再加权项，已经非常接近“上一轮状态 + 他人证据 → 下一轮输出”的条件更新结构。citeturn412180view3turn505781view3

你的 source novelty / independence \(u_j\) 也有明确的成熟先例。经典 truth-discovery 文献早已研究“来源准确率 + 来源复制依赖 + 真值聚合”，并明确指出简单多数票会因为来源复制而重复计数；Dong、Berti-Equille 与 Srivastava 还给出基于来源依赖概率的独立贡献折扣，并在动态版本中用 HMM 表示 copying relationship 随时间变化。citeturn788528view0turn505781view4turn788528view1 Dempster–Shafer 文献也明确强调，依赖证据不能无条件套用独立证据的组合规则。citeturn222257search2turn222257search3 因而，“质量 × 新颖性/独立性”的直觉有坚实 prior art，但恰好采用 \(q_ju_j\) 作为权重，目前检索不到一个足以支持其普遍最优性的理论结果。

创新三所需的 anytime-valid 统计工具已经非常成熟。SAVI 框架系统化了 e-value、test martingale、e-process 与 optional stopping：若一轮量 \(E_t\) 满足
\[
E_t\ge 0,\qquad
\mathbb E_0[E_t\mid\mathcal F_{t-1}]\le1,
\]
则其乘积可形成非负 test supermartingale，并由 Ville inequality 获得任意停止时间上的 Type-I error 控制。citeturn951387view1turn412180view1 因此真正困难的部分并不是“采用 e-process”，而是证明或校准你的 learned honest-update model 所导出的单轮统计量真的满足条件期望约束。

GAIT 已经把这一思路推进到 agent conduct verification。它用 goal-conditioned world model 给出下一步 latent 的 predictive density，用 null declaration 与 alternative goal 下的 likelihood ratio 构造 e-process，并在声明目标集合包含真实 honest objective、且 predictive density 为真实条件密度等条件下给出 session-level anytime false-alarm guarantee。citeturn951387view0turn514951view2 更重要的是，GAIT §3.7 明确提出：两个 agents 在声明目标已经解释掉的 residual latent 上，若仍表现出额外相似性，可利用 testing-by-betting e-process 检测 covert coordination。citeturn514951view0 这与你的“多智能体条件依赖与联合序列检测”高度重合，不能把“pairwise residual e-process”本身作为原创贡献。

创新一也已有强反例。*Amplify, Don’t Create* 研究的正是单步弱信号在轨迹中被 persistence/CUSUM 累积的 slow-burn prompt injection；作者的核心结论不是“序列检测总能创造检测能力”，而是 temporal accumulation 只能放大已有的 per-event margin，无法在单步观测根本没有信息时凭空创造可分性。citeturn951387view2turn505781view1 这与你拟议的“逐步可检—仅序列可检—有限轮低功效”三分区非常接近，但它主要是经验边界而非完整 minimax phase transition，这仍给你留下理论化空间。

当前构想最大的三个理论问题因此非常明确。第一，归一化的
\[
I_{i,t}=
\frac{\sum_jq_ju_jd_j}{\sum_jq_ju_j}
\]
丢失绝对证据量，无法区分“一条强证据”和“一百条独立强证据”。第二，\(q_j\) 与 \(u_j\) 很可能统计耦合；事实可验证性、来源可靠性、独立 corroboration 本身就可能互相影响，把二者直接相乘隐含了强交互结构假设。第三，learned \(P_0\) 的 misspecification 才是 anytime-validity 的主要风险；GAIT 自己也明确承认，对 learned predictive densities 的严格保证依赖 calibration traffic 与 deployment distribution 的匹配，且 OOD honest behavior、late hijack 和 adaptive adversary 都是局限。citeturn514951view2

因此，目前最值得继续推进的主线不是证明上述手工平均公式“正确”，而是将研究问题收窄为：

\[
\boxed{
\text{给定一个 agent 实际收到的证据，能否学习诚实 agent 的条件立场转移规律，}
}
\]

\[
\boxed{
\text{并在存在来源依赖和模型误差时，对偏离该规律的轨迹进行 anytime-valid 检测？}
}
\]

这条主线同时能够解释你在 BlindGuard 复现实验里遇到的“诚实少数派可能因与群体不同而被误报”问题：BlindGuard 的核心是 hierarchical graph representation 与 corruption-guided contrastive anomaly detection，并没有显式条件化“该 agent 实际收到什么证据以后才改变或坚持观点”。citeturn951387view3turn505781view2

## 文献全景图

下表是本轮最重要的一组文献。完整约 30 篇文献、原始 URL 与开源状态已保留在可下载 Markdown 中。

| 论文 | 年份/来源 | 核心数学工具 | 与本项目的关系 | 核实状态 |
|---|---|---|---|---|
| *GAIT: Verifying AI Agents’ Conduct Against Their Declared Intent…* | 2026, arXiv:2612.14080 | predictive likelihood ratio, e-process, Ville, change-point mixture | 创新三及 §3.7 联合依赖最直接 prior art | 全文核查；官方代码存在 citeturn951387view0turn925592search2 |
| *Amplify, Don’t Create* | 2026, arXiv:2606.20746 | CUSUM/persistence, trajectory AUC | “仅序列可检”最接近的经验边界 | 全文核查 citeturn951387view2 |
| *BlindGuard* | 2026, ACL Long | GNN, cosine similarity, contrastive learning | representation-channel baseline | 全文及官方 repo 核查 citeturn951387view3turn925592search2 |
| *Multi-LLM Debate: Framework, Principals, and Interventions* | 2024, NeurIPS | Bayesian-style latent-concept update | evidence-conditioned belief update 直接先例 | 全文核查 citeturn412180view3 |
| *On the Principles behind Opinion Dynamics in MAS of LLMs* | 2024, arXiv | categorical opinion dynamics | LLM 多轮观点演化 | 原文/摘要核查 citeturn650451academia5 |
| *Simulating Opinion Dynamics with Networks of LLM-based Agents* | 2023, arXiv | agent-based network dynamics | LLM 社会学习/共识 | 原文元数据核查 citeturn650451academia12 |
| *Demystifying Multi-Agent Debate: The Role of Confidence and Diversity* | 2026, arXiv | confidence-weighted update | V2/confidence weighting 的近邻工作 | 原文核查 citeturn650451academia6 |
| *To Manipulate or Not: Opinion Dynamics in LLM Interactions* | 2026, arXiv | longitudinal stance/behavior measures | 显式观点与对话行为双测量 | 原文核查 citeturn650451academia11 |
| *Can Language Models Recognize Convincing Arguments?* | 2024, Findings EMNLP | argument-strength prediction | 说明 persuasiveness ≠ correctness | 正式论文核查 citeturn650451search0 |
| *Argument Quality Assessment with LLMs: A Pairwise Bradley–Terry Approach* | 2026, Findings EMNLP | Bradley–Terry latent score | 可将 \(q\) 拆成 logical/rhetorical/dialectic | 正式论文核查 citeturn591961search0 |
| *Long-form Factuality in LLMs* / SAFE | 2024, NeurIPS | claim decomposition + external verification | online-verifiable quality 候选 | 正式论文及官方代码核查 citeturn591961search6 |
| *ArgCheck* | 2026, EMNLP | argument graph, attack relations | 冲突 evidence 不宜压成标量均值 | 正式论文及 repo 核查 citeturn591961search1 |
| *Can LLMs Express Their Uncertainty?* | 2024, ICLR | calibration, failure prediction | 自报 confidence 不能直接视为 \(q\) | 正式论文/代码核查 citeturn514966search7turn112721search0 |
| *Judging the Judges* | 2024, arXiv | position-bias auditing | LLM-as-a-Judge 的系统偏差 | 原文核查 citeturn591961academia8 |
| *DialDefer* | 2026, ACL | dialogic-deference measurement | quality score 会受 speaker/framing 影响 | 正式论文核查 citeturn650451search2 |
| DeGroot, *Reaching a Consensus* | 1974, JASA | linear opinion pooling | V1/V2 最经典基线 | 正式出版核查 citeturn514966search9 |
| Friedkin–Johnsen, *Social Influence and Opinions* | 1990 | recursive social influence | 合理坚持、外生信息与社会影响 | 全文核查 citeturn788528view4 |
| *Integrating Conflicting Data: The Role of Source Dependence* | 2009, PVLDB | Bayesian copying dependence | \(u_j\) 最关键 prior art | 全文核查 citeturn788528view0turn505781view4 |
| *Truth Discovery and Copying Detection in a Dynamic World* | 2009, PVLDB | HMM + Bayesian truth discovery | 跨轮重复、动态来源依赖 | 全文核查 citeturn788528view1 |
| *Handling of Dependence in Dempster–Shafer Theory* | 2015 | dependence discount | dependent evidence fusion | 正式论文核查 citeturn222257search2 |
| *The Problem of Dependent Evidence* | 2016, IJAR | belief functions | 独立性假设的理论警告 | 正式论文核查 citeturn222257search3 |
| *Game-Theoretic Statistics and Safe Anytime-Valid Inference* | 2023, Statistical Science | e-process, test martingale | 创新三统计学核心 | 全文核查 citeturn951387view1 |
| *E-values: Calibration, Combination, and Applications* | 2021, AoS | e-value merging | 多 agent 统计量合并 | 正式论文核查 citeturn573729search6 |
| *The Only Admissible Way of Merging Arbitrary E-values* | 2025, Biometrika | arbitrary-dependence e-merging | 限制无条件乘积合并 | 正式论文核查 citeturn573729search5 |
| *Model-X Sequential Testing for Conditional Independence via Testing by Betting* | 2023, AISTATS | sequential CI, betting | GAIT §3.7 最直接方法学邻居 | 全文核查 citeturn788528view2 |
| *Anytime-Valid Tests of Conditional Independence Under Model-X* | 2024, JASA | e-statistics, CI | anytime-valid conditional dependence | 正式论文核查 citeturn573729search0 |
| *Sequential Kernel-based Conditional Independence Testing via Adaptive Betting* | 2026, ICML | kernel CI, adaptive betting | 对 conditional-model misspecification 更相关 | 正式论文与官方代码核查 citeturn573729search1 |
| *Score-based Quickest Change Detection for Unnormalized Models* | 2023, AISTATS | CUSUM, KL, delay asymptotics | 创新一的信息率/检测延迟基础 | 全文核查 citeturn412180view6turn505781view6 |
| *Sequential Testing of Conditionally Constrained Hypotheses* | 2026, arXiv | conditional constraints, e-process | 可把 honest update 写成条件约束 | 全文核查 citeturn412180view5 |

从这一全景可以看到，六个方向的成熟度并不均匀。e-process、source dependence、opinion pooling 已经是相对成熟的统计/数据融合理论；LLM-specific belief dynamics 已有明显进展，但尚未形成统一的可识别 probabilistic model；而“在 manipulation concealment constraint 下比较 representation 和 evidence-conditioned behavior 两个通道的统计可检测边界”在本轮检索范围内没有发现一个与你构想完全等价的现成框架。这里应表述为“本次检索未发现直接等价工作”，而不能进一步断言不存在。citeturn951387view2turn650451academia11turn412180view6

## 重点论文深入分析

### GAIT

GAIT 实际检验的不是“某一步异常不异常”，而是“整个 conduct 是否仍可由 agent 声明的目标解释”。其 §3.1 使用 goal-conditioned latent transition model：
\[
p_\phi(z_{t+1}\mid z_t,a_t,g,m)
=
\sum_{c=1}^{C}w_c\,
t_{\nu_0}(z_{t+1};\mu_c,\Sigma_c),
\]
论文采用 heavy-tailed Student-\(t\) mixture，以降低极端 latent observation 对预测密度的破坏。citeturn514951view2

在 §3.3，作者用声明目标集合下的 predictive likelihood 与 alternative goal 下的 likelihood 构造随时间变化的 evidence ratio，并在 true predictive densities、真实 honest objective 位于 null declaration grid 等条件下借助 Ville inequality获得
\[
\Pr_{g^\circ}\!\left(
\sup_t\Lambda_t\ge 1/\alpha
\right)\le\alpha.
\]
这正是你创新三应该借鉴的“结构”，而不是照搬其具体 world model。citeturn951387view0turn514951view2

GAIT 对你最有价值的还包括 composite null、nuisance profiling、change-point mixture，以及 §3.7 对双 agent residual dependence 的 testing-by-betting 构想。其不能直接迁移的地方也很关键：作者明确承认 learned density 下的理论界依赖 calibration，短会话和 late hijack 更难检，OOD honest trajectories 可能产生误报，知道 detector 的 adaptive adversary 尚未充分测试。citeturn514951view0turn514951view2

推荐优先阅读全文 §2、§3.1–§3.8 和 limitation 部分；重点不是记住实现细节，而是弄清“何时 likelihood-ratio product 真的是 e-process”。

### Multi-LLM Debate

这篇 NeurIPS 2024 论文是当前“evidence-conditioned belief update”最需要认真对照的工作。作者在 Lemma 4.2 给出下一轮响应的 Bayesian-style 表达：
\[
P(z_i^{(t+1)}\mid Z^{(t)},x,\phi_i)
\propto
\sum_{\theta\in\Theta}
P(z_i^{(t+1)}\mid\theta,\phi_i)
P(x\mid\theta,\phi_i)
P(\theta\mid\phi_i)
\prod_jP(z_j^{(t)}\mid\theta,\phi_i).
\]
最后的乘积项表示其他 agents 的历史响应如何重新加权 latent concepts。citeturn505781view3

这意味着“上一轮信念 + 他人回复 → 下一轮信念”的数学化并不是空白，而且论文还讨论了模型能力相似、共享 misconceptions 和 correlated training data 造成的 majority convergence / echo chamber 风险。citeturn412180view3 你的差异必须落在：实际收到证据的 provenance-aware 表示、正常行为 null 的学习、异常/操纵检测目标，以及 sequential false-alarm guarantees。

### BlindGuard

BlindGuard 的 anomaly representation 是你的双通道研究最自然的 representation baseline。其 corruption-guided detector 对 normal agent embedding 施加方向噪声：
\[
\tilde x_i
=
x_i+
\alpha\|x_i\|_2
\frac{\epsilon_i}{\|\epsilon_i\|_2},
\qquad
\epsilon_i\sim\mathcal N(0,I),
\]
再通过 contrastive objective 分离 normal 与 synthetic corruption。citeturn505781view2

该方法对未知 attack 的价值在于它不依赖已知攻击标签，但其 anomaly notion 仍主要来自 graph/representation distribution，而不是“在证据条件下是否作出了合理更新”。citeturn951387view3 因而，你不应把 BlindGuard 看成竞争掉创新三的工作；更合适的是把它当 \(R_t\) 通道，与 evidence-conditioned behavioral residual \(B_t\) 进行增量信息比较。作者官方实现已可核实。citeturn925592search2

### Source-dependence truth discovery

Dong 等的工作对你的 \(u_j\) 构成最强 prior art。其核心不是用 embedding similarity 猜“是否重复”，而是利用来源准确率、共享值、尤其共享错误的模式推断 copying dependence；在聚合时降低依赖来源的独立贡献。citeturn788528view0 论文给出的一个独立贡献折扣形式为
\[
I(S)
=
\prod_{S_0\in Pre(S)}
\left(1-cP(S\sim S_0)\right),
\]
其意义是：若当前 source 很可能复制先前 source，则它不应贡献完整的一票。citeturn505781view4

动态版本进一步使用 HMM 处理 copying relation 随时间变化。citeturn788528view1 对你的问题而言，这比单轮的 \(u_j=\text{novelty score}\) 更成熟：同一个 agent 多轮重复同一 claim、多个 agent 从共同上游消息复制、共享 retrieval context，都应该进入 provenance/dependency state，而不是只靠当前消息的语义距离。

### Evidence quality 与 uncertainty

证据“好不好”至少应拆成 factual support、logical validity、task relevance 和 rhetorical persuasiveness，而不能默认为一个不可分解的 \(q_j\)。argument-quality 文献已显式区分强弱论证、立场与 individual appeal；2026 的 Bradley–Terry 工作进一步将 logical、rhetorical、dialectic quality 分开建模。citeturn650451search0turn591961search0

SAFE 展示了“claim decomposition → external evidence retrieval → claim verification”的可审计 factuality 路线；ArgCheck 则把多条冲突证据表示成 attack relations，而不是先压缩为一个平均分。citeturn591961search6turn591961search1 对在线检测而言，这些方法只能使用 agent 当时可获得的外部工具、retrieval 和 verifier，不能偷看 benchmark ground truth。

另外，black-box LLM 的 verbalized confidence 虽然可用于 calibration/failure prediction，但不能被当作真值型的 evidence quality；LLM-as-a-Judge 还存在 position bias，dialogue framing 和 speaker attribution 也会改变判断。citeturn514966search7turn591961academia8turn650451search2 因此 self-confidence 最多应作为 feature，而非直接令 \(q_j=\text{self-confidence}_j\)。

### Conditional dependence 与 e-value 合并

你的 group-level 联合检测必须特别谨慎。如果 agent \(i\) 和 \(j\) 都看到了同一个强证据，它们同步改变观点不应被判 collusion。更合适的 null 是
\[
H_0:
R_{i,t}\perp R_{j,t}
\mid
Z_t,
\]
其中 \(Z_t\) 至少包含 shared evidence、共同历史与 task state。Model-X sequential CI 正是为 conditional independence + optional stopping 建立 testing-by-betting 框架。citeturn788528view2turn573729search0

但 Model-X 方法对 conditional model 的正确性很敏感。2026 的 sequential kernel CI 工作专门讨论了用估计的 conditional distribution 替代真实 Model-X conditional 时的脆弱性，并提出 adaptive-betting/kernel 路线。citeturn573729search1 这与 learned honest-agent null 的现实处境高度相似。

此外，在 arbitrary dependence 下，多个个体 e-values 不能想当然地相乘；e-value merging 理论对任意依赖的合并方式有严格约束，加权算术平均具有很强的通用地位，而乘积需要额外 independence/sequential conditional-validity 结构。citeturn573729search5turn573729search6

### Dual-channel detectability

quickest change detection 给你创新一最重要的理论语言。在标准模型下，CUSUM 由 log-likelihood ratio 累积构造，而检测延迟的一阶尺度与
\[
\frac{\log \gamma}
{D_{\mathrm{KL}}(P_1\|P_0)}
\]
相关，其中 \(\gamma\) 控制 false-alarm constraint。citeturn412180view6turn505781view6

因此，concealment budget 更适合被定义为“攻击者能把每轮 conditional information divergence 压低到何种程度”，而不是泛化为一个任意的隐瞒强度参数。对 representation \(R_t\) 与 behavioral residual \(B_t\)，可以研究
\[
\mathcal I_R(T)
=
\sum_{t=1}^{T}
D_{\mathrm{KL}}\!\left(
P_1(R_t\mid\mathcal F_{t-1})
\,\|\, 
P_0(R_t\mid\mathcal F_{t-1})
\right),
\]
以及对应的 \(\mathcal I_B(T)\)。

更重要的是，应衡量 representation 在 behavior 已知后的**增量信息**：
\[
D_{\mathrm{KL}}(P_1^{R,B}\|P_0^{R,B})
=
D_{\mathrm{KL}}(P_1^B\|P_0^B)
+
\mathbb E_{P_1^B}
D_{\mathrm{KL}}
(P_1^{R\mid B}\|P_0^{R\mid B}).
\]
这样才能区分“两个通道都能检出”与“representation 只是重复了 behavior 已经提供的信息”。

## 数学构想审查

你当前的
\[
I_{i,t}
=
\frac{
\sum_{j\in N_{i,t}}
q_ju_jd_j
}{
\sum_{j\in N_{i,t}}
q_ju_j
}
\]
最合理的定位是 **normalized reliability/dependence-weighted linear pool baseline**，而不是主模型。它与 DeGroot-style weighted averaging、expert opinion pooling、truth discovery 和 dependent-source discounting 均有近亲。citeturn514966search9turn788528view0turn222257search5

它首先损失 absolute strength。若一条证据与一百条彼此独立、同等质量的证据方向相同，归一化结果可以完全相同。建议至少同时保留
\[
D_t=
\frac{\sum_jw_jd_j}{\sum_jw_j},
\qquad
W_t=\sum_jw_j,
\]
其中 \(D_t\) 是方向，\(W_t\) 是证据总量。

其次，它会把“强冲突”和“无证据”混为一谈。两个相反方向、权重都很大的证据可能得到 \(D_t\approx0\)，而没有任何有效证据也可能得到接近零的方向值。因此应增加冲突统计量，例如
\[
C_t=
\frac{\sum_jw_j(d_j-D_t)^2}{\sum_jw_j}.
\]

第三，来源独立性不应只是一条 message-level scalar。一个更合理的附加统计量是 effective independent evidence：
\[
N_{\rm eff,t}
=
\frac{(\sum_jw_j)^2}{\sum_jw_j^2},
\]
并同时维护 source/provenance graph。尤其是同一 agent 跨轮重复、多个 agents 使用同一 base model、共享检索结果或共享上游消息时，依赖性是跨时间和跨节点的结构属性，不是“embedding 不相似”即可证明独立。truth-discovery 的 static/dynamic copying models 正说明了这一点。citeturn788528view0turn788528view1

至少有四类更成熟的候选表示。

第一类是**扩展线性池**：
\[
E_t=
(D_t,W_t,C_t,N_{\rm eff,t},M_t),
\]
其中 \(M_t\) 表示 missingness/provenance information。其优点是黑盒、低成本、可解释，非常适合本科阶段作为 V1–V3 的替代实验基线；缺点是仍依赖手工 feature engineering。理论来源主要是 opinion pooling 与 source-dependence truth discovery。citeturn514966search9turn788528view0

第二类是 **Bayesian/log-likelihood evidence accumulation**。对二元 hypothesis 可定义每条证据
\[
\ell_j=
\log\frac{
P(e_j\mid H=1,\mathrm{source}_j)
}{
P(e_j\mid H=0,\mathrm{source}_j)
},
\]
再利用 dependency-corrected weight \(\omega_j\) 聚合。这样 absolute strength 自然保留，而且可直接连接 CUSUM、likelihood-ratio e-value 与 sequential detection；代价是必须估计或校准 evidence likelihood。quickest-change 和 SAVI 文献均支持这一统计方向。citeturn412180view6turn951387view1

第三类是**source-dependence probabilistic graphical model**，显式引入 latent truth/stance、source reliability 与 copying state：
\[
P(H_t,\{r_j\},\{C_{jk,t}\}\mid \text{messages}_{1:t}).
\]
动态 dependence 可用 HMM。其表达能力最好，但参数可识别性与实验成本较高，不建议作为第一版。citeturn788528view1

第四类是 **argument/evidence graph**。把 claim、support、attack、source 和 citation 作为节点或边，不在输入阶段把冲突信息压成一个 scalar。ArgCheck 表明 formal argumentative relations 可以用于组织 heterogeneous、conflicting evidence。citeturn591961search1 这种方案更适合作为后续 V3+。

因此，V1 建议改为“方向 + 总证据量 + 冲突”；V2 再加入 verifiability / factual support / logical validity / relevance；V3 加 provenance / dependency graph / effective independent source count。最关键的比较不应仅是 AUROC，而应专门检查 honest minority dissent、duplicated misinformation、shared-base-model correlation、missing evidence 与 contradictory high-quality evidence 下的 calibration 和 false-positive behavior。

## 创新性与相关工作对照

| 构想 | 最接近工作 | 最可能否定“简单创新声明”的反例 | 当前判断 |
|---|---|---|---|
| A. 来源感知的证据质量建模 | truth discovery、argument quality、SAFE、ArgCheck | 2009 source-dependence truth discovery 已联合建模 source accuracy 和 copying dependence citeturn788528view0turn591961search6 | **已有成熟方法；LLM MAS 迁移本身不足以构成创新** |
| B. 正常 agent 的 evidence-conditioned belief update | DeGroot/FJ、Multi-LLM Debate、LLM opinion dynamics | Multi-LLM Debate 已给出其他 agent response 对下一轮 generation 的条件再加权 citeturn505781view3turn650451academia5 | **已有相似方法，但安全检测目标和 honest-null 问题不同，仍有研究空间** |
| C. representation vs behavior 双通道可检测性 | BlindGuard、GAIT、To Manipulate or Not、QCD | KL/conditional KL 和 sequential detectability 都是成熟统计工具；显式 stance/behavior 双测量也已有出现 citeturn951387view3turn650451academia11turn412180view6 | **可能有研究价值，但原创性尚未验证完成** |
| D. conditional dependence + joint sequential detection | GAIT §3.7、Model-X sequential CI、e-value merging | GAIT 已直接提出 residual-similarity testing-by-betting；统计理论也已成熟 citeturn514951view0turn788528view2turn573729search5 | **高度相似，必须进一步收窄问题** |

A 最值得重新定位为“在黑盒 LLM MAS 中，使用当时可观测的 provenance 与 verifier 估计 source-aware evidence contribution，并验证其对安全检测 false alarm 的实际价值”，而不是声称提出 quality × novelty。

B 最值得强调的是**合理少数派**。现有很多 disagreement/anomaly detector 会把与群体不同当作信号，而你的 null 可以问：“在此 agent 实际看到这些证据以后，它坚持原判断的概率是否仍然正常？”这属于条件建模目标上的实质区别；但能否成为论文创新仍需通过针对性实验和更进一步的反例检索验证。

C 最有潜力。如果 concealment 被明确为攻击者对每步 conditional divergence、representation drift 或 action deviation 的约束，那么你可以研究“单步信息不足但累计信息足够”的 regime；Amplify 已提供经验先例，QCD 提供 KL/delay 理论。citeturn951387view2turn412180view6 真正的理论 phase boundary 仍要求你先定义 alternative class、horizon/asymptotic regime 和 attack budget；单纯画 AUROC heatmap 只能称 empirical phase diagram。

D 不宜再写成“提出多智能体联合 e-process”。更可防守的研究问题是：
\[
H_0:
R_{i,t}\perp R_{j,t}
\mid
(\text{shared evidence, history, task state}),
\]
并专门研究 learned conditional null、shared-base-model dependence 与 multi-agent multiplicity 下的 anytime validity。GAIT 与 Model-X 说明这个方向已经有方法学先例，但 LLM MAS 的 learned-null robustness 仍是实际难题。citeturn514951view0turn573729search1

## 论文阅读安排

| 优先级 | 论文 | 为什么必须读 | 应重点理解 | 可先跳过 | 预计时间 |
|---|---|---|---|---|---:|
| 最高 | GAIT | 与创新三及联合 collusion 最接近 | §3 predictive model、likelihood-ratio e-process、composite null、§3.7、limitations | benchmark 的大量实现细节 | 3–4 h |
| 很高 | Multi-LLM Debate | 直接检验你的 belief-update 原创性边界 | Lemma 4.2、latent concepts、majority/echo-chamber 分析 | 后半部分部分任务实验 | 2–3 h |
| 很高 | *Integrating Conflicting Data: The Role of Source Dependence* | \(u_j\) 最关键理论来源 | dependence probability、copying、independent vote contribution | 数据库工程优化细节 | 2–3 h |
| 很高 | SAVI | 决定你能否合法声称 anytime-valid | test martingale、conditional e-value、Ville、composite null | 与项目无关的长例子推导 | 4–5 h |
| 很高 | Model-X Sequential CI | GAIT §3.7 的统计学基础 | conditional null、betting construction、Model-X assumption、optional stopping | 特定应用数据集细节 | 3 h |

这五篇读完之后，你应能分别回答五个关键问题：GAIT 告诉你如何把行为模型接到 sequential validity；Multi-LLM Debate 告诉你“证据条件更新”已有多大重合；source-dependence truth discovery 告诉你如何避免重复证据计票；SAVI 告诉你为什么普通 anomaly score 的累积并不自动是 e-process；Model-X CI 告诉你如何区分“共同证据导致同步”与“共同证据解释之后仍存在的额外关联”。相关方法和结论分别由上述原文支持。citeturn951387view0turn505781view3turn788528view0turn951387view1turn788528view2

第二梯队应速读 Amplify、BlindGuard、*Can LLMs Express Their Uncertainty?*、dynamic copying truth discovery 与 quickest change detection。它们分别服务于 sequence-only regime、representation baseline、confidence calibration、跨轮来源依赖和 KL/delay 理论。citeturn951387view2turn951387view3turn514966search7turn788528view1turn412180view6

## 下一阶段研究路线

最适合本科阶段的第一步，是把“belief”暂时操作化为 **observable decision stance**，而不是试图声称恢复模型内部真实信念。在 MCQ、binary decision 或有清晰 stance label 的任务上记录
\[
(S_{i,t-1},\mathcal M_{i,t},S_{i,t},X_{i,t}),
\]
其中 \(\mathcal M_{i,t}\) 必须是 agent 在决策之前**实际收到**的消息集合，而不是全局所有发言。这样才能保证你的 \(I_{i,t}\) 在因果时间顺序上可观测。

第二步应先建立 honest-transition baseline，而不是直接设计复杂 detector。建议比较：
\[
B_0:S_{t-1},
\]
\[
B_1:S_{t-1}+\text{direction/count},
\]
\[
B_2:B_1+\text{verifier/relevance quality},
\]
\[
B_3:B_2+\text{provenance/dependence}+W_t+C_t+N_{\rm eff,t}.
\]
用 multinomial/ordinal logistic、calibrated tree model 或小型 MLP 估计
\[
\widehat P_0(S_t\mid S_{t-1},E_t,Z_t),
\]
其中 \(Z_t\) 可包含 task difficulty、round、agent/model family 等 nuisance。此阶段应优先评价 NLL、Brier score、calibration 和 subgroup false positives，而不只是 AUROC。

第三步再把 conditional residual 转化为 sequential statistic。关键不是简单令“低预测概率 = e-value”，而是通过 held-out honest calibration、betting construction、conditional randomization 或明确 alternative likelihood，使每步统计量满足
\[
\mathbb E_0[E_t\mid\mathcal F_{t-1}]\le1.
\]
SAVI、GAIT 和 sequential conditional-independence literature 都说明，这个条件才是 anytime guarantee 的核心。citeturn951387view1turn951387view0turn788528view2

第四步再做创新一。令
\[
R_t=\text{BlindGuard-style representation anomaly},
\qquad
B_t=\text{evidence-conditioned transition residual}.
\]
在控制 attack horizon 与 concealment strength 的条件下比较 \(R\)、\(B\) 与 \((R,B)\)，并估计 behavior 给定 representation 后、以及 representation 给定 behavior 后的增量信息。BlindGuard 提供可复现的 representation baseline，而 Amplify/QCD 提供“弱单步信息通过序列累积产生可检测性”的方法学背景。citeturn925592search2turn951387view2turn412180view6

第五步才处理多 agent 联合检测。先从 pairwise residual conditional independence 做 proof-of-concept，再考虑 group-level e-value merging 或 online multiple testing；不要一开始把所有 agent e-process 相乘，因为 shared prompt、shared base model、shared retrieval corpus 都会造成实际依赖，而 arbitrary-dependent e-values 的合并受到严格理论限制。citeturn573729search5turn269221search6

在当前证据下，一个比原始大框架更稳健、也更容易形成本科论文的研究目标是：

> **A source-aware, evidence-conditioned sequential detector for anomalous stance transitions in black-box LLM multi-agent debate, with explicit anytime false-alarm control under a calibrated honest-update null, and an empirical study of when behavioral residuals add information beyond representation anomalies.**

这个方向没有把“加权平均”“e-process”“Bayesian update”这些已有成熟工具包装成新理论，而是把真正尚需验证的问题集中在四点：黑盒 MAS 中 evidence 的可观测表示、合理少数异议的正常建模、source dependence 下的 calibrated honest null，以及 concealment constraint 下 representation/behavior 两通道的增量可检测性。现有文献能够为这四个问题提供直接方法基础，但本轮检索并没有足够证据证明它们的组合已经构成原创性；最稳妥的学术表述仍应是“存在进一步研究价值，需通过更窄的问题定义与实验/理论结果完成原创性验证”。citeturn788528view0turn505781view3turn514951view2turn951387view2