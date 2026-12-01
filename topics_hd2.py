"""Topic codebook for Helldivers 2 reviews.

Same idea and format as topics.py (No Man's Sky): each topic is a complaint area a community
manager can route to one team, a review can have several topics or none, and only English and
Simplified Chinese reviews are labelled (about 60% and 16% of the 120-day window). The topics
came from reading the NMF groups in outputs/nmf_topics_hd2.txt and samples of the reviews behind
them. TOPICS_HD2.md defines each topic (what counts, what does not) for hand labelling.

The window (19 Jul to 16 Nov 2026) is dominated by the switch to Easy Anti-Cheat on 20 Oct 2026,
which broke most mods. Chinese reviews use nicknames: 箭头 = Arrowhead, 小蓝熊/蓝熊 = Easy
Anti-Cheat, 债券 = warbonds, 绝地潜兵 = Helldivers.

Words that are complaints on their own count anywhere; words that also come up in praise only
count with a complaint word close by (near() in topics.py).
"""
from topics import BAD as _BAD, LANGS, compile_rx, clean, label as _label, near as _near  # noqa: F401

# "Bugs" are also an enemy faction here ("killing bugs"), so they are not a complaint word.
BAD = _BAD.replace("|bugs?|", "|")


def near(topic, bad=BAD, n=40):
    return _near(topic, bad, n)


# name, short label, team the feedback goes to, English pattern, Chinese pattern
TOPICS = [
    ("anti_cheat", "Anti-cheat", "Security",
     r"anti[- ]?cheat|\beac\b|easy ?ac\b|rootkit|kernel|spyware|malware|\b(false|wrongly|unfair\w*) ban\w*|(got|been|was|get) banned",
     r"反作弊|小蓝熊|蓝熊|eac|内核|封号|被封|误封|木马|病毒"),
    ("mods", "Mods broken or banned", "Community",
     r"\bmod(s|ded|ding|ders?)?\b|nexus|mod support|qol fixes",
     r"mod|模组|创意工坊|n网"),
    ("cheaters", "Cheaters", "Security",
     r"\bcheat(er|ers|ing)\b|\bhack(er|ers|ing|ed)\b|\baimbot|free super credits|(sc|super credits?) (hack|giveaway|drop)",
     r"外挂|开挂|挂哥|作弊者|蓝币仙人|黑客"),
    ("performance", "Performance and loading", "Engine",
     r"\bfps\b|frame ?rates?|stutter\w*|\blag(s|gy|ging)?\b|\bruns? (like|poorly|bad|terribl|horribl|awful|worse)"
     r"|(poor|bad|terrible|horrible|awful|no|lack of|un)[- ]?optimi[sz]\w*|not (well )?optimi[sz]ed|needs? (more |better )?optimi[sz]\w*"
     r"|(poor|bad|terrible|horrible|awful|low|worse) performance|performance (issues?|problems?|drops?|hits?|is (bad|poor|terrible|awful))"
     r"|loading (times?|screens?)|takes? (forever|ages|\d+ ?min\w*) to load|shaders?\b|memory leak|cpu (usage|bound|load)",
     r"优化(差|烂|不好|太差|很差|垃圾|稀烂|废)|负优化|没(有)?优化|掉帧|帧数(低|暴跌|骤降|不稳|很低|太低|更低)|帧率(低|不稳)|卡顿|很卡|太卡|加载(慢|久|时间)|启动时间"),
    ("crashes", "Crashes and freezes", "Engine",
     r"\bcrash\w*|\bfreez(es|ing|e up)\b|\bfroze\b|black screen|(won't|wont|doesn't|does not|can't|cannot|will not|didn't|couldn't) (even )?(start|launch|boot|open|load)"
     r"|can't even (play|get (in|into|past))|not responding|\bctd\b|to desktop",
     r"崩溃|闪退|卡死|黑屏|打不开|进不去|无法启动|未响应|启动不了|登不上|进不了游戏"),
    ("bugs", "Bugs and old unfixed issues", "QA",
     r"\bbug(s|gy|ged)?\b(?! (are|spawn|planets?|front|breach|holes?|nests?))|glitch\w*|game[- ]?breaking|\bbroken\b(?! promises?)|soft[- ]?lock\w*"
     r"|(doesn't|does not|don't|isn't) work|not working|stratagem bounc\w*|bouncing stratagems?|hellpod steering|clipping|fell through|fall through",
     r"bug|漏洞|故障|跳弹|结算出错|穿模|修不"),
    ("connection", "Matchmaking and connection", "Network",
     r"matchmak\w*|quick ?play|disconnect\w*|desync\w*|connection (issues?|problems?|errors?|lost)|(can't|cannot|couldn't|unable to) (join|connect)"
     r"|failed to join|lost connection|host (migration|advantage)|server (issues?|problems?|errors?|down)|"
     + near(r"cross-?play|crossplay|lobby|\bhost\b|servers?\b|friends?'? (games?|lobb)"),
     r"匹配(不到|失败|慢|不上)|掉线|连不上|连接(失败|超时|不上)|加入失败|单向失败|服务器(差|炸|问题|连不上)|跨平台.{0,8}(才能|无法|不能)"),
    ("balance", "Weapon balance and nerfs", "Design",
     r"\bnerf\w*|shadow ?nerf\w*|balanc\w*|\bbuff(s|ed)?\b|"
     + near(r"\bweapons?\b|\bguns?\b|stratagems?|primar(y|ies)|support weapons?|armou?r passives?|loadouts?",
            BAD + r"|weak|useless|pointless|bad|ammo|feel(s)? (like|bad)"),
     r"削弱|平衡|暗改|加强|下毒|刮痧"),
    ("enemies_difficulty", "Enemies, spawns and difficulty", "Design",
     r"too (hard|difficult|easy)|difficulty (spike|is|was|feels)|(endless|infinite|constant|non-?stop) (spawns?|enemies|patrols?|reinforcements?)"
     r"|spawn rates?|ragdoll\w*|stun ?lock\w*|stagger\w*|one[- ]?shot\w*|bullet sponges?|"
     + near(r"\bspawns?\b|patrols?|enem(y|ies)|terminids?|automatons?|\bbots\b|illuminate|chargers?|bile titans?|hulks?|difficult\w*"),
     r"难度(太?高|太?低|太难|太简单|离谱)|太难|刷怪|无限刷|敌人.{0,6}(太多|太强|离谱|无限)|布娃娃|硬直|秒杀|一击"),
    ("content", "Content, story and variety", "Design",
     r"\bbor(ing|ed)\b|repetiti\w*|\bstale\b|nothing (new|to do)|same (thing|missions?|stuff)|lack of (content|variety)"
     r"|(no|not enough|little) (new )?content|content (drought|delays?|is|was)|galactic war|major orders?|game master|\bjoel\b|copy[- ]?past\w*",
     r"无聊|重复|单调|内容(匮乏|太少|少|不够|敷衍)|没(有)?新内容|银河战争|主线任务|偷工减料"),
    ("monetisation", "Warbonds, currency and price", "Business",
     r"warbonds?|super ?credits?|premium|battle ?pass\w*|micro-?transactions?|paywall\w*|cash grab|fomo|superstore|\bsc\b"
     r"|not worth|waste of (time and |your |my )?(money|cash|\$)|overpriced|too expensive|refund\w*|\$ ?\d+|\bprice\b|grind\w*",
     r"债券|超级信用点|超级点数|氪金|付费|内购|圈钱|骗钱|不值|太贵|退款|退钱|商城|肝"),
    ("dev_trust", "Developers, listening and trust", "Communications",
     r"(don't|doesn't|do not|does not|never|refuse to|won't) (listen|care|play)|listen(ing)? to (the |their )?(community|players|playerbase|fans)"
     r"|hates? (the |their )?(players?|playerbase|community|fun)|incompeten\w*|\blie[sd]?\b|\blying\b|\bliars?\b|broken promises?|roadmap"
     r"|vacation|holiday|(took|taking|take) a break|communicat\w*|arrogan\w*|disrespect\w*|out of touch|clowns?\b|"
     + near(r"\bdevs?\b|developers?|arrowhead|\bah\b|\bsony\b|studio|\bceo\b|\bpilestedt\b|community managers?|\bmanagement\b"),
     r"箭头|制作组|开发者|策划|画饼|路线图|放假|度假|不听|无视玩家|和玩家对着干|摆烂|傲慢"),
    ("account_platform", "Accounts, PSN and platforms", "Platform",
     r"\bpsn\b|playstation (network|account)|sony account|region[- ]?lock\w*|delist\w*|linux|steam ?deck|proton",
     r"psn|索尼账号|锁区|下架|linux|steam ?deck"),
    ("players", "Other players", "Community",
     r"toxic (players?|randoms|teammates|people|community|squads?|hosts?)|team ?kill\w*|griefer\w*|griefing|kicked (me|us|from)|vote[- ]?kick"
     r"|(bad|annoying|selfish|terrible|braindead) (players|randoms|teammates)",
     r"队友.{0,6}(坑|恶心|炸|杀|垃圾)|被踢|踢人|房主.{0,6}踢|喷子|素质"),
]

NAMES = [t[0] for t in TOPICS]
INFO = {t[0]: {"label": t[1], "team": t[2]} for t in TOPICS}
_RX = compile_rx(TOPICS)


def label(df):
    """Same as topics.label, with the Helldivers 2 codebook."""
    return _label(df, _RX)
