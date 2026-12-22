# -*- coding: utf-8 -*-
"""
内置高频短句跟读库（生活日常 + 美股/投行风云 + 外企职场/雅思口语）
专门针对“嘴和脑子跟不上”的 3~6 词高频词块训练。
"""

BUILTIN_PHRASES = [
    # --- 日常高频反应词块 ---
    ("That makes total sense.", "这完全说得通 / 太有道理了。", "日常高频", "重音在 total 和 sense；可以替换：That makes sense to me."),
    ("To be honest with you,", "老实跟你说，", "日常高频", "口语常缩读为 tbh；后面直接接你的真实想法。"),
    ("Long story short,", "长话短说，", "日常高频", "讲事情不想啰嗦时极好用的开场词块。"),
    ("I'm not gonna lie,", "不骗你 / 说实话，", "日常高频", "gonna = going to，美剧和短视频超高频。"),
    ("It depends on the situation.", "这要看情况。", "日常高频", "替换练习：It depends on the price / market."),
    ("I'm thinking about going to Germany.", "我在考虑去德国。", "日常高频", "万能句型：I'm thinking about + doing..."),
    ("Give me a second.", "等我一下。", "日常高频", "连读：Give me -> gimme，极其自然。"),
    ("I'm totally down for that.", "我完全赞成 / 算我一个。", "日常高频", "be down for sth = 很乐意干某事。"),
    ("Let me figure it out.", "让我搞清楚 / 想想办法。", "日常高频", "连读：figure it out 像 fig-yu-ri-tout。"),
    ("No worries at all.", "完全没关系 / 别客气。", "日常高频", "在澳洲/欧美比 You're welcome 更地道。"),
    ("I'll keep that in mind.", "我会记在心里的。", "日常高频", "连读：keep that in mind。"),
    ("Fair enough.", "有道理 / 行吧，说得过去。", "日常高频", "非常地道的英美日常回应。"),
    ("I'm kind of tired today.", "我今天有点累。", "日常高频", "kind of 口语常读成 kinda。"),
    ("What's the catch?", "有什么猫腻 / 附加条件吗？", "日常高频", "看到太好的优惠或机会时必用。"),
    ("Better late than never.", "迟做总比不做好。", "日常高频", "自我鼓励/学英语随时可用。"),

    # --- 美股 / 投行风云高频短句 ---
    ("Buy the dip.", "逢低买入 / 抄底。", "美股金融", "美股散户和 CNBC 最高频短句。"),
    ("The market is pricing it in.", "市场已经把这事计入股价了。", "美股金融", "price in = 市场提前消化预期。"),
    ("Earnings beat expectations.", "财报超出预期。", "美股金融", "反义替换：Earnings missed expectations."),
    ("Don't chase the rally.", "别追高。", "美股金融", "rally = 一波拉升行情。"),
    ("Take some profits off the table.", "落袋为安 / 先止盈一部分。", "美股金融", "极其地道的美股交易表达。"),
    ("That's a huge red flag.", "这是个巨大的危险信号。", "美股金融", "看财报或看人看公司都通用。"),
    ("It's way overvalued right now.", "现在估值高得离谱。", "美股金融", "反义词：undervalued（被低估）。"),
    ("Cut your losses early.", "尽早止损。", "美股金融", "交易铁律，重音在 cut 和 early。"),
    ("Cash is king in a downturn.", "下行周期现金为王。", "美股金融", "downturn = 经济/市场下行。"),
    ("Let's hedge the downside risk.", "我们对冲一下下行风险。", "美股金融", "《投行风云》高频词：hedge（对冲）。"),
    ("The Fed kept rates unchanged.", "美联储维持利率不变。", "美股金融", "The Fed = 美联储，rates = 利率。"),
    ("I'm bullish on AI stocks.", "我看多 AI 股票。", "美股金融", "bullish 看涨 / bearish 看跌。"),
    ("Guidance came in weaker than expected.", "业绩指引弱于预期。", "美股金融", "美股财报暴跌最常见原因。"),
    ("Volatility is spiking today.", "今天波动率飙升。", "美股金融", "volatility = 波动率，spike = 急剧飙升。"),
    ("Stay disciplined and stick to the plan.", "保持纪律，按计划执行。", "美股金融", "炒股和学英语都通用的神句。"),

    # --- 外企 IT / 实施 / 面试高频短句 ---
    ("I'm on it right now.", "我现在就处理。", "外企职场", "响应客户/老板最干脆的地道回复。"),
    ("Let's circle back to this later.", "我们稍后再回头讨论这个。", "外企职场", "开会卡壳时体面推进的神句。"),
    ("Bottom line is, it needs to work.", "归根结底，它得能跑通。", "外企职场", "《投行风云》高管高频：Bottom line is..."),
    ("Could you walk me through this?", "你能带我过一遍这个吗？", "外企职场", "walk sb through = 逐步讲解演示。"),
    ("We're on the same page.", "我们达成共识了。", "外企职场", "对齐需求后必说的一句话。"),
    ("Let me double-check the logs.", "我再去核对一下日志。", "外企职场", "IT/实施排查问题高频句。"),
    ("That's out of scope for now.", "这目前超出需求范围了。", "外企职场", "实施拒绝客户乱加需求的体面说法！"),
    ("I'll keep you posted.", "有进展我随时同步你。", "外企职场", "比 I will tell you later 专业十倍。"),
    ("What's the root cause of the issue?", "这个问题的根本原因是什么？", "外企职场", "排查线上故障标准句式。"),
    ("Let's push this to production.", "我们把这个发到生产环境吧。", "外企职场", "IT 面试和日常开发高频。"),
    ("Can we align on the timeline?", "我们能对齐一下时间表吗？", "外企职场", "align on = 就某事达成一致。"),
    ("I specialize in enterprise software delivery.", "我专注于企业级软件交付。", "外企职场", "英文面试介绍自己蓝凌实施背景直接套用！"),
    ("I bridge the gap between business and tech.", "我是业务和技术之间的桥梁。", "外企职场", "Solutions Consultant 面试必杀技句子。"),
    ("Let's break it down step by step.", "我们一步一步拆解它。", "外企职场", "拆解复杂问题时非常好用。"),
    ("Thanks for the heads-up.", "谢谢提前告知 / 提醒。", "外企职场", "heads-up = 提前打招呼/预警。"),

    # --- 雅思 6.5 口语高频万能句 ---
    ("From my perspective,", "从我的角度来看，", "雅思口语", "替代千篇一律的 I think。"),
    ("It's a double-edged sword.", "这是一把双刃剑。", "雅思口语", "讨论 AI / 科技利弊时的雅思高分短语。"),
    ("In the long run, it pays off.", "从长远来看，这是值得的。", "雅思口语", "pay off = 获得回报。"),
    ("I've been meaning to improve my English.", "我一直打算提升我的英语。", "雅思口语", "have been meaning to = 一直打算做。"),
    ("It saves me a ton of time.", "这帮我省了一大堆时间。", "雅思口语", "a ton of = 大量的，口语非常自然。"),
    ("I'm working towards a bigger goal.", "我正在朝着一个更大的目标努力。", "雅思口语", "聊未来规划（如去德国读研）很加分。"),
]
