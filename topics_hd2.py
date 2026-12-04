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
count with a complaint word close by (near() in topics.py). Steam's checkbox review template
("☐ minor bugs ☑ ...") is stripped down to the ticked lines before matching.
"""
import re

from topics import BAD as _BAD, LANGS, compile_rx, clean, label as _label, near as _near, near_zh  # noqa: F401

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
     r"\bcheat(er|ers|ing)\b|cheat mode|\bhack(er|ers|ing|ed)\b|\baimbot|free super credits|(sc|super credits?) (hack|giveaway|drop)",
     r"外挂|开挂|挂哥|作弊者|蓝币仙人|黑客|挂(又|也|还)?防不住|防不住挂"),
    ("performance", "Performance and loading", "Engine",
     r"\bfps\b|frame ?rates?|stutter\w*|\blag(s|gy|ging)?\b|\bruns? (like|poorly|bad|terribl|horribl|awful|worse)"
     r"|(poor|poorly|bad|badly|terrible|terribly|horrible|horribly|awful|awfully|shitty|no|lack of|un)[- ]?optimi[sz]\w*|unpotimi[sz]\w*"
     r"|not (well )?optimi[sz]ed|needs? (more |better )?optimi[sz]\w*|(messes|messed|ruin\w*|kill\w*|tank\w*) (up )?(the )?performance"
     r"|(poor|bad|terrible|horrible|awful|low|worse) performance|performance (issues?|problems?|drops?|hits?|is (bad|poor|terrible|awful))"
     r"|loading (times?|screens?)|takes? (forever|ages|\d+ ?min\w*) to load|shaders?\b|memory leak|cpu (usage|bound|load)",
     r"优化(差|烂|不好|太差|很差|垃圾|稀烂|废)|优化.{0,8}(烂|垃圾|太差|很差|稀烂)|负优化|没(有)?优化|不优化|帧.{0,6}(下降|掉到|掉了|暴跌)|掉帧|帧数(低|暴跌|骤降|不稳|很低|太低|更低)|帧率(低|不稳)|卡顿|很卡|太卡|加载(慢|久|时间)|启动时间"),
    ("crashes", "Crashes and freezes", "Engine",
     r"\bcrash\w*|\bfreez(es|ing|e up)\b|\bfroze\b|black screen|(won'?t|doesn'?t|does not|can'?t|cannot|will not|didn'?t|couldn'?t) (even )?(start|launch|boot|open|load)"
     r"|(able to|can) (even )?(launch|start|open) the game|can'?t (even )?(play|get (in|into|past))( at all| the game| anymore)|(stops?|stopped) (even )?working"
     r"|not responding|\bctd\b|to desktop|application (error|crash)|0xc0\w+|lock(s|ed)? up my (pc|computer)",
     r"崩溃|闪退|卡死|黑屏|打不开|进不去|无法启动|未响应|启动不了|登不上|进不了游戏|应用程序无法|玩不了"),
    ("bugs", "Bugs and old unfixed issues", "QA",
     r"\bbugg(y|ed|ier|iest)\b|bug ?fix\w*|"
     + near(r"\bbugs?\b", r"fix\w*|broken|annoying|so many|lots of|full of|tons of|plenty of|game[- ]?breaking|still|unfixed|launch|months|years"
            r"|crash\w*|glitch\w*|issues?|problems?|minor|major|ridden|new|old|known|list of|mess", 30)
     + r"|glitch\w*|glich\w*|invisible walls?|game[- ]?breaking|\bbroken\b(?! promises?)|soft[- ]?lock\w*"
     r"|(doesn't|does not|don't|isn't) work|not working|stratagem bounc\w*|bouncing stratagems?|hellpod steering|clipping|fell through|fall through",
     r"bug|漏洞|故障|空气墙|跳弹|结算出错|穿模|修不"),
    ("connection", "Matchmaking and connection", "Network",
     r"disconnect\w*|desync\w*|connection (issues?|problems?|errors?|lost)"
     r"|(can'?t|cannot|couldn'?t|unable to) (join|connect)( to)? (a |any |my |the |other |friends?|games?|lobb\w*|sessions?|players|squads?)"
     r"|failed to join|(los(e|es|ing|t)|drop(s|ped|ping)?) (the |my )?connections?|connect to (other )?(lobbies|games|friends|players|anyone)"
     r"|let me (join|connect)|can'?t co-?op|\bp2p\b|peer to peer|host (migration|advantage)|server (issues?|problems?|errors?|down)|"
     + near(r"matchmak\w*|quick ?play|cross-?play|crossplay|lobby|\bhost\b|servers?\b|friends?'? (games?|lobb)"),
     r"匹配(不到|失败|慢|不上)|掉线|连不上|土豆服务器|连接错误|网络连接|断开连接|无法维持|连接(失败|超时|不上)|加入失败|单向失败|服务器(差|炸|问题|连不上)|跨平台.{0,8}(才能|无法|不能)"),
    ("balance", "Weapon balance and nerfs", "Design",
     r"\bnerf\w*|shadow ?nerf\w*|balanc\w*|\bbuff(s|ed)?\b|"
     + near(r"\bweapons?\b|\bguns?\b|stratagems?|primar(y|ies)|support weapons?|armou?r passives?|loadouts?",
            BAD + r"|weak|useless|pointless|bad|ammo|feel(s)? (like|bad)"),
     r"削弱|平衡|暗改|加强|下毒|刮痧"),
    ("enemies_difficulty", "Enemies, spawns and difficulty", "Design",
     r"too (hard|difficult|easy)|difficulty (spike|is|was|feels)|(endless|infinite|constant|non-?stop) (spawns?|enemies|patrols?|reinforcements?)"
     r"|spawn rates?|ragdoll\w*|stun ?lock\w*|stagger\w*|one[- ]?shot\w*|bullet sponges?|"
     + near(r"\bspawns?\b|patrols?|enem(y|ies)|terminids?|automatons?|\bbots\b|illuminate|chargers?|bile titans?|hulks?|difficult\w*"),
     near_zh(r"光能族|虫族|机器人|三足|敌人|怪物") + r"|难度(太?高|太?低|太难|太简单|离谱)|不合理的难度|难度.{0,4}不合理|太难|难上天|单通|成群结队|被追|刷怪|无限刷|敌人.{0,6}(太多|太强|离谱|无限)|布娃娃|硬直|秒杀|一击"),
    ("content", "Content, story and variety", "Design",
     r"\bbor(ing|ed)\b|repetiti\w*|\bstale\b|nothing (new|to do)|same (thing|missions?|stuff)|lack of (content|variety)"
     r"|(no|not enough|little) (new )?(content|updates)|content (drought|delays?|is|was)|end ?game|copy[- ]?past\w*|"
     + near(r"galactic war|major orders?|game master|\bjoel\b|story|missions?|planets?|biomes?|factions?",
            BAD + r"|repetiti\w*|boring|same|stale|nothing|lack\w*|no (new|real)|unwinnable|forced|meaningless"),
     r"无聊|重复|单调|不好玩|没意思|内容(匮乏|太少|少|不够|敷衍)|没(有)?新内容|银河战争|主线任务|偷工减料"),
    ("monetisation", "Warbonds, currency and price", "Business",
     near(r"warbonds?|war bonds?|super ?credits?|\bsc\b|premium|superstore|medals|samples|battle ?pass\w*|micro-?transactions?|pay ?to ?win",
          BAD + r"|paywall\w*|locked|behind|pay\b|paid|money|\$|expensive|price\w*|filler|fomo|predatory|greed\w*|grind\w*|hours|too (much|many|long|slow)|wallet")
     + r"|paywall\w*|cash grab|fomo|predatory|overpriced|over-priced|too expensive|not worth (the |your |my )?(money|price|\$)"
     r"|waste of (time and |your |my )?(money|cash|\$)|(want|wanted|give me|get) (my|a) (money back|refund)|money back"
     r"|refund\w* (was )?(refused|denied|rejected)|(can'?t|cannot|couldn'?t|unable to|too late (to|for)( a)?) (get a )?refund",
     r"债券|超级信用点|超级点数|氪金|付费|内购|圈钱|骗钱|不值|太贵|退款|退钱|商城|肝"),
    ("dev_trust", "Developers, listening and trust", "Communications",
     r"(devs?|developers?|they|arrowhead|\bah\b|studio|team)( \w+){0,3} (don'?t|doesn'?t|do not|does not|never|refuse to|won'?t|to not|not) (listen|care|play)"
     r"|listen(ing)? to (the |their )?(community|players|playerbase|fans)"
     r"|(couldn'?t|can'?t|won'?t) be bothered|refus\w* to (address|adress|fix|listen|add|acknowledge)|(will )?never learn|fan[- ]hostile|anti[- ]consumer"
     r"|(trying to|want to|wants to) kill (their|the|there|this) (own )?game|kill(ing)? (their|there) (own )?game|tone[- ]deaf"
     r"|ignor\w* (the |their |player )?(community|players|playerbase|feedback)|priorities"
     r"|hates? (the |their )?(players?|playerbase|community|fun)|incompeten\w*|\blie[sd]?\b|\blying\b|\bliars?\b|broken promises?|roadmap"
     r"|vacation|holiday|(took|taking|take) a break|communicat\w*|arrogan\w*|disrespect\w*|out of touch|clowns?\b|"
     + near(r"\bdevs?\b|developers?|dev team|development team|arrow ?head|\bah\b|\bsony\b|studio|company|\bceo\b|\bpilestedt\b|community managers?|\bmanagement\b",
            BAD + r"|lazy|stubborn|egotistic\w*|pretentious|clueless|no idea|hostile|hate\w*|incompeten\w*|ignor\w*|greed\w*|kill\w*|sabotag\w*"),
     r"箭头|贱头|矢头|箭母|制作组|开发者|工作室.{0,8}(低能|敷衍|不要脸|垃圾|摆烂)|策划|画饼|路线图|放假|度假|不听|无视玩家|和玩家对着干|摆烂|傲慢"),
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


_UNTICKED = re.compile(r"^.*☐.*$|-{2,}\{[^}\n]*\}-{2,}", re.M)


def strip_template(text):
    """Drop the unticked lines and section headers of Steam's checkbox review template."""
    return _UNTICKED.sub("", text) if isinstance(text, str) and "☐" in text else text


def label(df):
    """Same as topics.label, with the Helldivers 2 codebook. The review column is kept as is."""
    out = _label(df.assign(review=df["review"].map(strip_template)), _RX)
    out["review"] = df["review"]
    return out
