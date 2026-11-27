"""Topic codebook for No Man's Sky reviews.

Each topic is a complaint area a community manager can route to one team. A review can have
several topics, or none. Topics are found with keyword patterns for English and Simplified
Chinese, the two biggest review languages (about 60% and 20% of the NEXT window). Other
languages are not labelled. The topics came from reading the NMF groups in
outputs/nmf_topics.txt and samples of the reviews behind them. TOPICS.md defines each topic
(what counts, what does not) for hand labelling.

Patterns flag a mention, not a verdict: "no crashes so far" counts as a crash mention, so
compare how often a topic shows up in negative reviews with how often it shows up in positive ones.
"""
import re

# name, short label, team the feedback goes to, English pattern, Chinese pattern
TOPICS = [
    ("performance", "Performance and graphics", "Engine",
     r"\bfps\b|frame ?rates?|frames? per second|stutter\w*|\blag(s|gy|ging)?\b|optimi[sz]\w*|performance"
     r"|\bruns? (like|poorly|bad|terribl|horribl|awful)|low settings|\bgpu\b|\bcpu\b|resolution"
     r"|loading (times?|screens?)|takes? (forever|ages|\d+ ?min\w*) to load|shaders?\b|graphics? (settings|options)",
     r"优化|帧|卡顿|很卡|太卡|好卡|配置|分辨率|加载"),
    ("crashes", "Crashes and freezes", "Engine",
     r"\bcrash\w*|\bfreez\w*|\bfroze\b|black screen|(won't|wont|doesn't|does not|can't|cannot|will not) (start|launch|boot|open)"
     r"|not responding|\bctd\b|to desktop",
     r"崩溃|闪退|卡死|黑屏|打不开|进不去|无法启动|未响应"),
    ("save_progress", "Lost saves and progress", "Engine",
     r"\bsaves?\b.{0,30}\b(lost|corrupt\w*|gone|delet\w*|wiped|broke\w*)|corrupt\w*"
     r"|\b(lost|lose|losing|wiped|deleted|reset)\b.{0,25}\b(save|progress|hours|everything)\b"
     r"|progress (reset|lost|gone|wiped)",
     r"存档|坏档|丢档|进度(丢|没了|清|重置)"),
    ("bugs", "Bugs and broken quests", "QA",
     r"\bbug(s|gy|ged)?\b|glitch\w*|game[- ]?breaking|\bbroken\b(?! promises?)|\bstuck\b|soft[- ]?lock\w*"
     r"|can't (complete|finish|progress)|(doesn't|does not|don't|isn't) work|not working",
     r"bug|漏洞|故障|任务卡|卡任务|无法完成|做不了"),
    ("multiplayer", "Multiplayer and online", "Network",
     r"multi[\s-]?player|\bco-?op\b|\bfriends?\b|\bonline\b|servers?\b|\bpvp\b|grief\w*|other players"
     r"|(dis)?connect(ion|ed|ing)?\b|\blobby|\bsession",
     r"联机|多人|好友|朋友|服务器|掉线|连接|组队"),
    ("controls_ui", "Controls, UI and maps", "UX",
     r"\bcontrols?\b|keyboard|\bmouse\b|controller|joystick|key ?binds?|rebind\w*|\bui\b|interface|\bmenus?\b"
     r"|\bhud\b|\bmaps?\b|flight (model|controls?)|\bfov\b|field of view|\bclunky",
     r"操作|键位|手柄|键鼠|界面|菜单|视角|地图"),
    ("vr", "VR", "UX",
     r"\bvr\b|virtual reality|headset|\bvive\b|oculus|\brift\b|valve index|\bpsvr\b|\bwmr\b",
     r"vr|虚拟现实"),
    ("grind", "Grind, resources and inventory", "Design",
     r"\bgrind\w*|resources?\b|refin\w*|\bfarm(ing)?\b|tedious|inventory|\bslots?\b|\bunits\b|currency",
     r"肝|刷|资源|材料|背包|库存|格子"),
    ("content_depth", "Boring, repetitive, shallow", "Design",
     r"\bbor(ing|ed)\b|repetiti\w*|shallow|\bempty\b|nothing (much |else |left )?to do|same (thing|planets?|stuff)"
     r"|lack of (content|depth|variety)|no (content|depth|purpose|goal|point)|pointless|\bdull\b|\bbland\b"
     r"|gets old|copy[- ]?past\w*",
     r"无聊|重复|单调|空洞|没意思|乏味|内容少|没什么(可|好)玩"),
    ("combat", "Combat and enemies", "Design",
     r"\bcombat\b|sentinels?\b|pirates?\b|\bweapons?\b|\bshoot\w*|\bguns?\b|\bdogfight\w*",
     r"战斗|射击|武器|哨兵|海盗"),
    ("survival_onboarding", "Hazards, deaths and the start", "Design",
     r"\bsurviv\w*|hazard\w*|toxic|radiation|life support|\bstorms?\b|\bdie\b|\bdied\b|\bdying\b|\bdeaths?\b"
     r"|tutorial|starting planet|early game|\bintro\b",
     r"生存|死亡|危险|教程|新手|开局"),
    ("localisation", "Translation and language", "Localisation",
     r"translat\w*|locali[sz]\w*|subtitles?\b",
     r"汉化|翻译|中文|机翻"),
    ("price_value", "Price and value", "Business",
     r"\bpric\w*|\$ ?\d+|\d+ ?(\$|€|£|usd|dollars?|bucks|euros?)|[£€] ?\d+|full price|not worth|worth (it|the|\d)"
     r"|\bsale\b|refund\w*|\bmoney\b|overpriced|\bcost",
     r"价格|太贵|好贵|很贵|原价|打折|退款|不值|退钱|钱"),
    ("trust_hype", "Lies, hype and trust", "Communications",
     r"\blie[sd]?\b|\blying\b|\bliars?\b|false advertis\w*|promis\w*|\bhype\w*|sean murray|\bsean\b|hello games"
     r"|\bscam\w*|misleading|deceiv\w*|betray\w*|\bfraud\w*|steam awards?|nominat\w*|trailer|\be3\b",
     r"骗|欺诈|虚假|宣传|画饼|承诺|吹"),
]

# Not a topic: flags reviews that tie their verdict to a recent update or patch.
UPDATE_MENTION = (r"(since|after) (the |this |that |last |latest |recent |new )?(update|patch)"
                  r"|(update|patch) (broke|ruined|killed|destroyed|made)|(new|latest|recent|last) (update|patch)"
                  r"|\bnext update\b",
                  r"更新后|更新之后|新版本|这次更新|上次更新")

LANGS = {"english": 0, "schinese": 1}  # language -> index of the pattern to use
NAMES = [t[0] for t in TOPICS]
INFO = {t[0]: {"label": t[1], "team": t[2]} for t in TOPICS}
_RX = {t[0]: (re.compile(t[3], re.I), re.compile(t[4], re.I)) for t in TOPICS}
_RX["update_mention"] = tuple(re.compile(p, re.I) for p in UPDATE_MENTION)


def clean(text):
    """Lower case and straighten apostrophes so "don’t" matches "don't"."""
    return (text or "").replace("’", "'").replace("‘", "'").lower()


def label(df):
    """Add one True/False column per topic (topic_<name>) plus update_mention and labelled.

    df needs columns "review" and "language". Reviews in other languages get False everywhere
    and labelled = False, so they can be left out of shares.
    """
    out = df.copy()
    text = out["review"].map(clean)
    out["labelled"] = out["language"].isin(LANGS)
    for name, rx in _RX.items():
        col = name if name == "update_mention" else f"topic_{name}"
        out[col] = False
        for lang, i in LANGS.items():
            m = out["language"] == lang
            if not m.any():  # an empty selection maps to a str array, which pandas 3 won't put in a bool column
                continue
            out.loc[m, col] = text[m].map(lambda t, r=rx[i]: r.search(t) is not None)
    out["n_topics"] = out[[f"topic_{n}" for n in NAMES]].sum(axis=1)
    return out
