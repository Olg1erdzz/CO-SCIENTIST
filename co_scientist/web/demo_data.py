"""Static, research-specific content for the Phase 2 workbench preview.

Chinese punctuation is intentional in this user-facing content module.
Elo ratings, tournament outcomes and agent telemetry are illustrative snapshots,
not measured experiment results. Citation links point to real publications;
``note`` fields are Chinese paraphrases rather than quoted paper passages.
"""
# ruff: noqa: RUF001

from __future__ import annotations

from copy import deepcopy
from typing import Any

REFERENCES: dict[str, list[dict[str, str]]] = {
    "agent_rl": [
        {
            "id": "R-01", "title": "DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models",
            "authors": "Shao et al.", "year": "2024", "venue": "arXiv",
            "url": "https://arxiv.org/abs/2402.03300", "identifier": "arXiv:2402.03300",
            "note": "GRPO 以同一问题的一组采样回答估计相对优势，省去独立 critic；组内归一化也使奖励尺度与优势估计紧密耦合。",
        },
        {
            "id": "R-02", "title": "WebRL: Training LLM Web Agents via Self-Evolving Online Curriculum Reinforcement Learning",
            "authors": "Qi et al.", "year": "2024", "venue": "arXiv",
            "url": "https://arxiv.org/abs/2411.02337", "identifier": "arXiv:2411.02337",
            "note": "从失败尝试生成新任务，并结合结果奖励与自适应 RL 调整任务难度，为长程 Agent 的稀疏奖励问题提供课程学习思路。",
        },
        {
            "id": "R-03", "title": "ReAct: Synergizing Reasoning and Acting in Language Models",
            "authors": "Yao et al.", "year": "2022", "venue": "ICLR",
            "url": "https://arxiv.org/abs/2210.03629", "identifier": "arXiv:2210.03629",
            "note": "交替生成推理轨迹与环境动作，使模型能够依据观察更新计划；同时，推理文本本身并不构成动作正确性的可验证证据。",
        },
    ],
    "recsys": [
        {
            "id": "R-01", "title": "Deep Interest Network for Click-Through Rate Prediction",
            "authors": "Zhou et al.", "year": "2018", "venue": "KDD",
            "url": "https://arxiv.org/abs/1706.06978", "identifier": "arXiv:1706.06978",
            "note": "通过候选相关的局部激活，从用户历史行为中自适应提取兴趣表示，而不是将所有历史压缩为同一个固定向量。",
        },
        {
            "id": "R-02", "title": "Reinforcement Learning for Slate-based Recommender Systems: A Tractable Decomposition and Practical Methodology",
            "authors": "Ie et al.", "year": "2019", "venue": "IJCAI",
            "url": "https://arxiv.org/abs/1905.12767", "identifier": "arXiv:1905.12767",
            "note": "在用户选择行为的假设下，将列表长期价值分解为 item-wise 价值，使大规模 slate 决策的 TD 学习更可计算。",
        },
        {
            "id": "R-03", "title": "Unbiased Learning-to-Rank with Biased Feedback",
            "authors": "Joachims, Swaminathan & Schnabel", "year": "2017", "venue": "WSDM",
            "url": "https://arxiv.org/abs/1608.04468", "identifier": "arXiv:1608.04468",
            "note": "以 propensity-weighted ERM 校正曝光位置造成的点击偏差；逆倾向加权仍面临倾向估计误差与高方差问题。",
        },
    ],
    "embodied": [
        {
            "id": "R-01", "title": "Diffusion Policy: Visuomotor Policy Learning via Action Diffusion",
            "authors": "Chi et al.", "year": "2023", "venue": "RSS",
            "url": "https://arxiv.org/abs/2303.04137", "identifier": "arXiv:2303.04137",
            "note": "将视觉运动策略建模为条件去噪扩散过程，并结合滚动时域执行表达多模态动作分布；推理成本与控制频率需要共同评估。",
        },
        {
            "id": "R-02", "title": "Open X-Embodiment: Robotic Learning Datasets and RT-X Models",
            "authors": "Open X-Embodiment Collaboration", "year": "2024", "venue": "ICRA",
            "url": "https://arxiv.org/abs/2310.08864", "identifier": "arXiv:2310.08864",
            "note": "汇集多机构、多机器人轨迹并训练通用 RT-X 策略，展示跨本体数据迁移的潜力，也暴露动作空间与观测异构问题。",
        },
        {
            "id": "R-03", "title": "Learning Fine-Grained Bimanual Manipulation with Low-Cost Hardware",
            "authors": "Zhao et al.", "year": "2023", "venue": "RSS",
            "url": "https://arxiv.org/abs/2304.13705", "identifier": "arXiv:2304.13705",
            "note": "ACT 将动作分块与 Transformer 结合，在低成本双臂遥操作数据上学习精细操作；动作块边界可能造成闭环响应延迟。",
        },
    ],
}


def _hypothesis(
    hid: str, title: str, summary: str, elo: int, wins: int, losses: int,
    novelty: int, feasibility: int, state: str, origin: str, parents: list[str],
    mechanism: str, strengths: list[str], flaws: list[str], experiment: str,
    citations: list[str], matchups: list[dict[str, str]],
) -> dict[str, Any]:
    return {
        "id": hid, "title": title, "summary": summary, "elo": elo,
        "wins": wins, "losses": losses, "novelty": novelty,
        "feasibility": feasibility, "grounding": min(96, feasibility + 3),
        "state": state, "origin": origin, "parents": parents,
        "mechanism": mechanism, "strengths": strengths, "flaws": flaws,
        "experiment": experiment, "citations": citations, "matchups": matchups,
    }


def _match(opponent: str, outcome: str, delta: str, rationale: str) -> dict[str, str]:
    return {"opponent": opponent, "outcome": outcome, "delta": delta, "rationale": rationale}


AGENT_RL = [
    _hypothesis(
        "H-04", "过程验证约束下的失败轨迹课程",
        "用可验证动作奖励筛选失败轨迹，再按策略能力边界动态组织训练课程。",
        1684, 12, 2, 94, 88, "evolved", "Crossover", ["H-02", "H-05"],
        "从 rollout 中提取工具返回码、环境状态断言和任务检查器，构建动作级验证信号；仅保留能够定位失败阶段的轨迹生成后续任务，并以最近成功率控制课程难度。",
        ["将稀疏结果奖励与失败课程连接，credit assignment 路径完整。", "验证器直接读取环境反馈，降低纯文本自评引入的 reward hacking。"],
        ["任务检查器覆盖不足时，可验证动作不等于最终任务进展。", "动态课程可能反复采样相似失败，降低状态空间覆盖。"],
        "在 WebArena 子集固定模型与交互预算，比较 outcome-only GRPO、过程奖励和本方法；按已见/未见任务报告成功率、验证器误判率及每成功任务 token 成本。",
        ["R-01", "R-02", "R-03"],
        [_match("H-02", "WIN", "+18", "课程机制提供了更明确的分布外泛化检验，而非只改善优势方差。"), _match("H-03", "WIN", "+14", "验证信号来自环境反馈，比文本证据覆盖分数更难被策略表面拟合。")],
    ),
    _hypothesis(
        "H-02", "可验证过程奖励的置信度加权",
        "依据验证器一致性对动作级奖励加权，缓解过程监督中的标签噪声。",
        1649, 10, 3, 87, 93, "active", "Mutated", ["H-01"],
        "组合执行返回码、状态断言与独立检查器，对一致信号赋予高权重，对冲突信号降权并回退到最终结果奖励。",
        ["验证规则容易单元测试，工程接入成本低。", "保留结果奖励回退路径，避免错误过程标签完全主导更新。"],
        ["多验证器相关错误会被误认为高置信度。", "额外状态检查可能泄露评估环境特权信息。"],
        "注入 5%–30% 验证器噪声，绘制成功率与有效样本效率曲线；与等权过程奖励、仅结果奖励进行种子配对比较。",
        ["R-01", "R-03"],
        [_match("H-01", "WIN", "+16", "在过程标签噪声下具有明确的稳健化机制。"), _match("H-04", "LOSS", "−12", "尚未解释如何扩大困难任务覆盖，长期探索收益不充分。")],
    ),
    _hypothesis(
        "H-05", "由失败轨迹生成的自适应课程",
        "围绕高信息价值失败自动生成邻近任务，维持可学习的能力边界。",
        1626, 9, 4, 91, 80, "active", "Seed", [],
        "将失败轨迹按计划、检索、工具调用和终止阶段聚类，对近期成功率处于中间区间的任务簇提高采样概率，并改写初始状态生成邻近任务。",
        ["课程目标随在线策略变化，避免固定任务集快速饱和。", "失败阶段标签使课程调整具备可诊断性。"],
        ["任务改写可能改变原始成功条件或引入不可解样本。", "聚类代理可能与真实失败原因不一致。"],
        "以失败簇为条件生成任务，人工检查可解性；报告未见任务成功率、重复任务比例与课程熵，并做任务改写消融。",
        ["R-02"],
        [_match("H-06", "WIN", "+20", "显式管理任务难度，比稀疏奖励下的无约束探索更可控。"), _match("H-03", "LOSS", "−9", "当前证据更支持稳定优化，而非知识密集型任务的证据利用。")],
    ),
    _hypothesis(
        "H-01", "GRPO 组内相对优势的工具预算约束",
        "在组内优势估计中显式惩罚无效工具调用，学习成本敏感策略。",
        1578, 7, 6, 76, 95, "active", "Seed", [],
        "对同一任务采样多条轨迹，在组内标准化任务奖励后加入基于无效调用、重复检索和上下文长度的代价项。",
        ["复用 GRPO 训练路径，无需额外 value network。", "成本项可以分解，便于诊断成功率与效率的权衡。"],
        ["组内全失败时相对优势缺乏有效方向。", "固定成本系数容易压制必要的长链探索。"],
        "在相同总工具调用预算下比较 PPO、GRPO 与成本约束 GRPO；分别报告成功率、无效动作率和 P50/P90 轨迹长度。",
        ["R-01"],
        [_match("H-06", "WIN", "+12", "成本约束为无效探索提供了直接、可测的优化信号。"), _match("H-02", "LOSS", "−11", "最终结果代价无法提供与过程验证同等的细粒度监督。")],
    ),
    _hypothesis(
        "H-03", "检索证据覆盖率的过程奖励塑形",
        "以论断—证据对齐分数奖励中间检索与引用行为。",
        1534, 5, 7, 83, 78, "active", "Mutated", ["H-05"],
        "抽取轨迹中的可检验论断，对检索文档计算覆盖与一致性分数，将分数变化作为步骤级 shaping reward。",
        ["奖励与可审计证据对象绑定，便于定位错误来源。", "可复用现有引用验证器构建离线数据。"],
        ["覆盖率易被冗余检索和表面重叠操纵。", "文档相关性不保证推理正确使用证据。"],
        "构造含对抗文档的知识密集任务，比较字面覆盖、蕴含模型和环境验证奖励；测量引用精度、奖励攻击成功率与任务成功率。",
        ["R-03"],
        [_match("H-05", "WIN", "+9", "证据对齐提供了比任务改写更直接的可审计监督。"), _match("H-04", "LOSS", "−14", "奖励依赖文本对齐，缺少环境级正确性的硬约束。")],
    ),
    _hypothesis(
        "H-06", "仅靠最终成功率驱动长程探索",
        "不加过程约束，依靠更大 rollout 数量从稀疏成功信号中涌现探索。",
        1392, 2, 11, 48, 71, "pruned", "Pruned", ["H-01"],
        "扩大每个任务的采样组规模，以最终二元成功率计算组内优势，不引入过程标签或成本约束。",
        ["实现和评估协议简单，可作为必要基线。"],
        ["长程任务成功样本稀疏，扩展采样不能解决 credit assignment。", "高交互成本使训练预算快速耗尽。"],
        "保留为消融基线，不再投入大规模训练；在统一交互预算下记录成功率与梯度非零样本比例。",
        ["R-01", "R-02"],
        [_match("H-01", "LOSS", "−15", "相同预算下缺少无效探索抑制机制。"), _match("H-05", "LOSS", "−18", "无法主动维持可学习的任务难度分布。")],
    ),
]


RECSYS = [
    _hypothesis(
        "H-04", "不确定性约束的长短期价值解耦",
        "以双稳健离线估计约束 SlateQ，避免探索流量放大长期价值误差。",
        1672, 11, 2, 93, 86, "evolved", "Crossover", ["H-02", "H-05"],
        "item-wise 长期价值使用 SlateQ 分解，短期点击通过双稳健估计校正；当倾向或价值不确定性超过阈值时，回退到受控基线策略。",
        ["同时处理组合动作价值与日志点击偏差，因果假设明确。", "不确定性回退为在线上线提供安全边界。"],
        ["双稳健估计不能修复支撑集缺失。", "价值不确定性估计本身可能被分布漂移影响。"],
        "在带已知倾向的半合成 slate 环境及真实日志回放中，比较 IPS、DR、SlateQ；报告长期奖励估计误差、最差分桶收益和回退触发率。",
        ["R-02", "R-03"],
        [_match("H-02", "WIN", "+17", "显式处理日志偏差，使离线到在线的证据链更完整。"), _match("H-03", "WIN", "+13", "同时约束价值与倾向误差，而非只控制探索权重。")],
    ),
    _hypothesis(
        "H-02", "会话内 SlateQ 的长期价值归因",
        "将列表价值分解至 item，并保留会话内位置与互补性校正。",
        1641, 10, 3, 84, 92, "active", "Seed", [],
        "以用户会话状态为条件预测 item-wise 长期价值，再通过位置衰减与同列表互补项组合成 slate 价值。",
        ["避免直接枚举组合动作，适用于大规模候选集。", "每个 item 的价值贡献可单独诊断。"],
        ["加和分解可能遗漏替代与互补效应。", "长期回访奖励存在明显延迟与混淆。"],
        "按会话长度和列表多样性分桶，比较完整 slate Q 与分解模型；用延迟转化和次日留存作为辅助指标。",
        ["R-02", "R-01"],
        [_match("H-01", "WIN", "+15", "优化目标从即时点击扩展到可验证的长期效用。"), _match("H-04", "LOSS", "−12", "未充分解决离线日志中的曝光倾向与支撑集问题。")],
    ),
    _hypothesis(
        "H-05", "位置偏差与用户意图的双稳健校正",
        "联合倾向模型和结果回归，稳定利用历史曝光日志训练排序策略。",
        1618, 8, 4, 88, 89, "active", "Seed", [],
        "分别拟合曝光倾向与点击结果，通过 doubly robust estimator 计算排序风险，并对低支撑查询采用保守截断。",
        ["倾向或结果模型任一正确即可保持一致性。", "可复用现有日志，无需先扩大随机探索流量。"],
        ["尾部曝光不足导致权重方差仍然很高。", "点击不能完整表达满意度和长期留存。"],
        "在人工注入位置偏差的日志上恢复真实排序效用；对倾向截断阈值做敏感性分析，并报告有效样本量。",
        ["R-03"],
        [_match("H-06", "WIN", "+19", "与即时 CTR 拟合相比，明确校正了观察偏差。"), _match("H-02", "LOSS", "−10", "排序风险校正本身缺少跨会话价值建模。")],
    ),
    _hypothesis(
        "H-01", "候选感知的历史兴趣路由",
        "按候选内容动态路由行为子序列，提升稀疏兴趣场景下的表示质量。",
        1571, 7, 6, 79, 94, "active", "Seed", [],
        "以候选项为 query 对历史行为进行局部激活，再依据兴趣簇置信度将表示路由到短时、长期或探索专家。",
        ["与现有 CTR 排序架构兼容，推理改动局部。", "专家路由为冷启动和兴趣突变提供独立观测指标。"],
        ["路由置信度可能退化为热门度先验。", "优化目标仍受历史点击偏差影响。"],
        "按用户活跃度和兴趣突变分桶，与 DIN attention 及多兴趣模型比较 AUC、校准误差和尾部覆盖率。",
        ["R-01"],
        [_match("H-06", "WIN", "+11", "候选条件表示比无差别策略优化具有更强的归纳偏置。"), _match("H-02", "LOSS", "−13", "短期预测提升不能替代长期价值评估。")],
    ),
    _hypothesis(
        "H-03", "探索流量的倾向截断自适应控制",
        "根据有效样本量动态调整 IPS 截断，平衡探索收益和训练方差。",
        1528, 5, 7, 86, 82, "active", "Mutated", ["H-05"],
        "按查询簇监控倾向权重与有效样本量，在高方差桶收紧截断并减少策略偏移，在支撑充足桶放宽探索。",
        ["控制量与统计诊断直接对应，易设置上线护栏。", "保留探索流量，缓解新内容支撑不足。"],
        ["局部截断引入的偏差难以跨桶比较。", "探索减少可能长期损害新内容发现。"],
        "以固定探索预算运行分桶策略，比较静态与自适应截断的 regret、尾部内容曝光和 ESS 曲线。",
        ["R-03"],
        [_match("H-06", "WIN", "+12", "引入统计护栏，避免策略偏离支撑集后仍持续更新。"), _match("H-04", "LOSS", "−13", "只控制倾向误差，缺少对价值估计不确定性的处理。")],
    ),
    _hypothesis(
        "H-06", "即时 CTR 最大化的端到端策略优化",
        "直接以历史点击作为奖励优化整个排序策略，不显式建模曝光偏差。",
        1384, 1, 12, 42, 76, "pruned", "Pruned", ["H-01"],
        "把每次点击视为正反馈，通过策略梯度更新 slate 排列，不使用倾向校正或长期奖励。",
        ["链路短，可作为无校正的朴素基线。"],
        ["历史位置偏差会被策略重复放大。", "即时点击优化与长期留存目标存在结构性错位。"],
        "仅保留离线基线；检查不同原始曝光位置上的策略改善是否一致，不进入在线实验。",
        ["R-01", "R-03"],
        [_match("H-05", "LOSS", "−19", "忽略曝光倾向，无法解释观察点击的反事实含义。"), _match("H-02", "LOSS", "−16", "缺少跨会话奖励，长期效用证据不足。")],
    ),
]


EMBODIED = [
    _hypothesis(
        "H-04", "跨本体动作潜空间中的扩散策略适配",
        "共享扩散动作先验，以本体特定适配器对齐控制频率与动作维度。",
        1691, 12, 2, 95, 84, "evolved", "Crossover", ["H-02", "H-05"],
        "将不同机器人动作映射到归一化潜空间，扩散策略学习共享时序先验；轻量本体适配器编码运动学、控制频率和夹爪类型，并在目标本体少样本轨迹上微调。",
        ["把跨本体迁移与多模态动作生成放在同一概率框架中。", "适配器减少目标机器人全量微调的样本和显存需求。"],
        ["潜空间对齐不保证接触动力学等价。", "多步扩散推理可能限制高频闭环控制。"],
        "在两种机械臂与一种双臂平台上进行少样本适配；统一控制频率，报告未见物体成功率、适配轨迹数、动作延迟与碰撞率。",
        ["R-01", "R-02"],
        [_match("H-05", "WIN", "+18", "共享时序动作先验比离散动作对齐更充分地利用演示结构。"), _match("H-02", "WIN", "+15", "增加本体适配路径，具备更直接的跨平台验证价值。")],
    ),
    _hypothesis(
        "H-02", "动作分块与扩散去噪的闭环重规划",
        "以事件触发缩短动作块，在生成稳定性与环境响应之间折中。",
        1654, 10, 3, 89, 88, "active", "Seed", [],
        "扩散策略生成短动作块，视觉变化、接触异常或预测误差超过阈值时提前终止并重新去噪，否则按滚动时域执行。",
        ["动作分块减少逐步决策抖动，事件触发恢复闭环响应。", "可在现有 ACT / Diffusion Policy 上增量实现。"],
        ["触发阈值对视觉噪声和传感器延迟敏感。", "频繁重规划会使扩散推理成本不可控。"],
        "在接触富集任务中对固定动作块、固定频率和事件触发重规划做对照；记录成功率、重规划次数与端到端延迟。",
        ["R-01", "R-03"],
        [_match("H-03", "WIN", "+14", "闭环重规划针对分布偏移提供了即时纠错机制。"), _match("H-04", "LOSS", "−11", "主要在单本体验证，迁移贡献尚不充分。")],
    ),
    _hypothesis(
        "H-05", "本体感知标记化的跨机器人迁移",
        "以运动学描述和控制语义条件化动作 token，改善异构本体共享。",
        1629, 9, 4, 92, 81, "active", "Seed", [],
        "将关节范围、末端坐标系和控制模式编码为 embodiment tokens；动作序列按本体专用 codec 离散化，再输入共享 Transformer 策略。",
        ["显式表示本体差异，避免把异构控制量混为同一数值空间。", "与多机器人数据集和 Transformer 骨干兼容。"],
        ["离散 codec 可能损失精细接触所需分辨率。", "新本体仍需要可靠的标定和语义描述。"],
        "保持训练轨迹规模一致，比较共享离散动作、独立动作头和本体 token；按本体留出评估迁移与微调样本效率。",
        ["R-02"],
        [_match("H-06", "WIN", "+21", "显式解决动作语义差异，而非假设视觉相似即可零样本迁移。"), _match("H-04", "LOSS", "−13", "离散化误差对接触任务的影响需要更强控制。")],
    ),
    _hypothesis(
        "H-01", "接触富集阶段的事件触发动作重规划",
        "利用力矩与视觉残差识别接触阶段，局部重规划关键动作。",
        1582, 7, 5, 86, 91, "active", "Mutated", ["H-02"],
        "在抓取和插入阶段融合腕部力矩、关节误差和视觉残差，检测到接触模式切换时触发局部动作重规划。",
        ["多模态触发信号比纯视觉更贴近接触事件。", "只重规划局部片段，计算预算可控。"],
        ["力矩阈值随工具和负载变化，需要在线标定。", "接触事件标签获取成本较高。"],
        "在插孔与柔性物体操作中注入负载变化，比较固定阈值、自适应阈值和纯视觉触发；测量插入力峰值与恢复时间。",
        ["R-01", "R-03"],
        [_match("H-03", "WIN", "+12", "接触信号提供直接的阶段切换证据。"), _match("H-02", "LOSS", "−8", "额外传感和标定使通用部署成本上升。")],
    ),
    _hypothesis(
        "H-03", "失败恢复原语的隐式课程学习",
        "从失败片段学习恢复原语，并逐步扩大初始状态扰动范围。",
        1539, 6, 7, 90, 77, "active", "Seed", [],
        "将滑移、遮挡和抓取失败后的恢复轨迹切片为原语，根据当前策略在扰动初始状态下的成功率调整训练分布。",
        ["把失败数据转化为可复用恢复行为，而非简单丢弃。", "扰动课程提供可解释的泛化难度轴。"],
        ["恢复成功可能依赖特定场景的视觉线索。", "原语切换策略引入新的层级决策误差。"],
        "对滑移和遮挡分别构建未见扰动测试，比较从头重试、反应式恢复与原语课程；报告恢复率和额外动作数。",
        ["R-02", "R-03"],
        [_match("H-06", "WIN", "+16", "显式训练恢复，能够处理零样本迁移失败后的闭环阶段。"), _match("H-02", "LOSS", "−14", "恢复课程增加了训练复杂度，基线重规划更直接。")],
    ),
    _hypothesis(
        "H-06", "单视角演示直接零样本跨本体迁移",
        "忽略动作空间标定，依赖视觉 backbone 的通用性直接控制新机器人。",
        1376, 1, 12, 55, 62, "pruned", "Pruned", ["H-01"],
        "将源本体单视角图像和目标指令输入共享策略，直接回归目标本体关节动作，不使用本体描述或目标域适配。",
        ["作为评估视觉表征迁移极限的严格零样本基线。"],
        ["缺少坐标系与动作维度对齐，控制语义不成立。", "单视角遮挡与相机外参差异会混淆本体因素。"],
        "停止策略训练，仅保留表征诊断；在统一标定后重新评估，避免将接口错配误判为视觉泛化失败。",
        ["R-02"],
        [_match("H-05", "LOSS", "−21", "缺少本体条件化与动作语义对齐。"), _match("H-03", "LOSS", "−15", "没有失败恢复路径，分布外误差会持续累积。")],
    ),
]


SNAPSHOTS: dict[str, dict[str, Any]] = {
    "agent_rl": {
        "id": "agent_rl", "short": "AGENT RL", "label": "Agent RL / Process Supervision",
        "title": "可验证过程奖励与长程 Agent 课程学习",
        "goal": "在固定工具与 token 预算下，提升 LLM Agent 在未见长程任务中的成功率，同时避免过程奖励被策略利用。",
        "weights": {"NOVELTY": 0.35, "GROUNDING": 0.40, "FEASIBILITY": 0.25},
        "hypotheses": AGENT_RL,
        "gaps": "现有过程奖励常把验证器一致性误当作正确性；失败课程的收益也可能被额外生成任务的计算预算抵消。需要在未见任务上联合评估监督噪声、任务可解性和单位成本收益。",
        "roadmap": ["固定 backbone、工具接口与总交互预算，建立 outcome-only GRPO 基线。", "分层注入验证器噪声，检验置信度加权是否真正提高稳健性。", "在未见任务簇评估失败课程，并单独核算任务生成成本。", "对最佳组合执行 reward-hacking 对抗测试和多随机种子复验。"],
    },
    "recsys": {
        "id": "recsys", "short": "REC / SEARCH / ADS", "label": "搜广推 / Long-term Ranking",
        "title": "偏差校正的序列推荐与长期价值优化",
        "goal": "在不扩大高风险探索流量的前提下，提升排序策略的长期用户价值，并控制位置偏差、离线方差和尾部内容损失。",
        "weights": {"NOVELTY": 0.25, "GROUNDING": 0.45, "FEASIBILITY": 0.30},
        "hypotheses": RECSYS,
        "gaps": "长期价值和曝光偏差通常被分开处理，导致价值模型在支撑集之外仍给出高置信预测。缺少同时报告长期效用、最差用户分桶和尾部覆盖的统一评估。",
        "roadmap": ["审计日志倾向、曝光支撑和延迟转化窗口，冻结统一回放过拟合协议。", "复现 IPS / DR / SlateQ 基线，并按查询与用户活跃度分桶。", "联合价值不确定性与倾向截断，在固定探索预算下评估 regret。", "仅在离线护栏通过后开展小流量在线实验，监控留存与生态指标。"],
    },
    "embodied": {
        "id": "embodied", "short": "EMBODIED AI", "label": "具身智能 / Cross-embodiment",
        "title": "跨本体操作迁移与闭环动作重规划",
        "goal": "在有限目标机器人演示和实时控制约束下，提高接触富集操作任务的跨本体迁移成功率与失败恢复能力。",
        "weights": {"NOVELTY": 0.35, "GROUNDING": 0.30, "FEASIBILITY": 0.35},
        "hypotheses": EMBODIED,
        "gaps": "跨本体 benchmark 常混合视觉差异、动作接口错配与动力学差异，难以定位迁移收益来源。扩散策略的成功率报告也需要与控制延迟、碰撞和恢复成本共同呈现。",
        "roadmap": ["统一相机外参、动作坐标系和控制频率，建立单本体闭环基线。", "留出完整本体与物体类别，测量零样本和少样本适配性能。", "分离动作 token、共享扩散先验和本体适配器的贡献。", "在接触异常下压力测试重规划，并报告延迟、碰撞和恢复率。"],
    },
}


def get_snapshot(domain: str = "agent_rl") -> dict[str, Any]:
    """Return an isolated snapshot so template code cannot mutate source data."""
    return deepcopy(SNAPSHOTS.get(domain, SNAPSHOTS["agent_rl"]))


def demo_snapshots() -> list[dict[str, Any]]:
    """Complete snapshots are used only by the static Phase 2 renderer."""
    return [get_snapshot(domain) for domain in SNAPSHOTS]
