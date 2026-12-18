"""Topic codebook for No Man's Sky reviews.

Each topic is a complaint area a community manager can route to one team. A review can have
several topics, or none. Topics are found with keyword patterns for English and Simplified
Chinese, the two biggest review languages (about 60% and 20% of the NEXT window). Other
languages are not labelled. The topics came from reading the NMF groups in
outputs/nmf_topics.txt and samples of the reviews behind them. TOPICS_NMS.md defines each topic
(what counts, what does not) for hand labelling.

Patterns aim at complaints, not mentions. Words that come up in praise as often as in complaints
("multiplayer", "price", "Hello Games") only count with a complaint word close by (see near()).
Words that are complaints on their own ("crash", "boring", "not worth") count anywhere, so a
negated mention like "no crashes so far" still gets flagged.
"""
import re

# Words that turn a mention into a complaint, for topics whose names come up in praise as often
# as in complaints ("multiplayer is great", "the controls are clunky"). near() asks for one within
# a few words of the topic word, in the same sentence.
BAD = (r"broken|buggy|bugs?|bugged|glitch\w*|terribl\w*|awful|horribl\w*|bad|badly|worse|worst|garbage"
       r"|trash|crappy|shitty|sucks?|annoying|frustrat\w*|clunky|janky|useless|pointless|lacking|limited"
       r"|missing|joke|laggy|lag|crash\w*|unplayable|disappoint\w*|poor\w*|awkward|stupid|ruin\w*|hate"
       r"|painful|tedious|unbearable|impossible|issues?|problems?|unfair|ridiculous|cheap|overpowered"
       r"|weak|confusing|unintuitive|(doesn't|does not|don't|didn't|isn't|wasn't|can't|cannot|won't|never)"
       r" (work\w*|function\w*|exist)|not (work\w*|function\w*)|non-?existent|no longer|nerf\w*")
BAD_ZH = (r"差|烂|垃圾|不好|问题|bug|卡顿|卡死|卡住|掉线|进不去|连不上|无法|不能|不了|没法|闪退|崩溃|失望|恶心|坑爹|难|麻烦"
          r"|无聊|骗|反人类|蛋疼|难受|别扭|太少|不够|没有|没用")


def near(topic, bad=BAD, n=40, stop=r".!?\n"):
    """Pattern for a topic word with a complaint word up to n characters before or after it."""
    gap = rf"[^{stop}]{{0,{n}}}"
    return rf"(?:{topic}){gap}(?:{bad})|(?:{bad}){gap}(?:{topic})"


def near_zh(topic, n=10):
    return near(topic, BAD_ZH, n, r"。！？!?\n")


# name, short label, team the feedback goes to, English pattern, Chinese pattern
TOPICS = [
    ("performance", "Performance and graphics", "Engine",
     r"\bfps\b|frame ?rates?|frames? per second|stutter\w*|\blag(s|gy|ging)?\b|\bruns? (like|poorly|bad|terribl|horribl|awful)"
     r"|(poor|bad|terrible|horrible|awful|no|lack of|un)[- ]?optimi[sz]\w*|optimi[sz]ation (is|was) (bad|poor|terrible|awful|horrible|garbage|trash)"
     r"|needs? (more |better )?optimi[sz]\w*|not (well |very well )?optimi[sz]ed"
     r"|(poor|bad|terrible|horrible|awful|low|worse) performance|performance (issues?|problems?|drops?|hits?|is (bad|poor|terrible|awful|horrible))"
     r"|low settings|resolution|loading (times?|screens?)|takes? (forever|ages|\d+ ?min\w*) to load|shaders?\b"
     r"|graphics? (settings|options)|pop[- ]?in|memory leak",
     r"优化(差|烂|不好|太差|很差|垃圾|稀烂|一般|有问题)|没(有)?优化|不优化|优化.{0,4}(差|烂)|掉帧|帧数(低|不稳|很低|太低)"
     r"|帧率(低|不稳|太低)|卡顿|很卡|太卡|好卡|带不动|吃配置|加载"),
    ("crashes", "Crashes and freezes", "Engine",
     r"\bcrash\w*|\bfreez(es|ing|e up)\b|\bfroze\b|black screen|(won't|wont|doesn't|does not|can't|cannot|will not|didn't|couldn't) (even )?(start|launch|boot|open|load|run)"
     r"|can't even (play|get (in|into|past))|not responding|\bctd\b|to desktop|never worked",
     r"(?<!心态)崩溃|闪退|卡死|黑屏|打不开|进不去|无法启动|未响应|启动不了|进不了游戏"),
    ("save_progress", "Lost saves and progress", "Engine",
     r"\bsaves?\b.{0,30}\b(lost|corrupt\w*|gone|delet\w*|wiped|broke\w*|disappear\w*|vanish\w*)|corrupt\w*"
     r"|\b(lost|lose|losing|wiped|deleted|reset)\b.{0,25}\b(saves?|progress|everything|my (base|ship|freighter|inventory))\b"
     r"|lost \d+\+? hours|progress (reset|lost|gone|wiped)|(base|ship|freighter|inventory) (disappear\w*|vanish\w*|(was |got )?(deleted|wiped|gone))"
     r"|(blew away|wiped|deleted|erased|reset|ruined|destroyed) (my |all |our |all my )?(saved? (games?|files?)|saves?|progress|bases?)|lost (all )?(of )?(my )?progress|saves? (won't|wont|doesn't|didn't|will not|wouldn't) load|cloud saves?|no (auto-?save|manual save)",
     r"存档.{0,6}(丢了|没了|废了|坏了|损坏|消失|清空|读不|不见|被删|出错)|存档(丢|没|坏)|回到解放前|坏档|丢档|删档|档没了|读不了档|进度(丢|没了|清|重置)"),
    ("bugs", "Bugs and broken quests", "QA",
     r"\bbug(s|gy|ged)?\b|glitch\w*|game[- ]?breaking|\bbroken\b(?! promises?)|\bstuck\b|soft[- ]?lock\w*"
     r"|can't (complete|finish|progress)|(doesn't|does not|don't|isn't) work|not working|fell through|fall through",
     r"bug|漏洞|故障|任务卡|卡任务|无法完成|做不了|卡住|卡进"),
    ("multiplayer", "Multiplayer and online", "Network",
     near(r"multi[\s-]?player|\bco-?op\b|\bfriends?\b|\bonline\b|servers?\b|other players|\blobby|\bsession|cross-?play|\bnetwork")
     + r"|(no|not a|lack of|without|zero) (real |actual |proper )?(multi[\s-]?player|co-?op)\b|(lie[sd]?|lying|promised?) about (the )?multi[\s-]?player"
     + r"|(can't|cannot|couldn't|unable to) (join|see (each other|my friends?|other players)|find (each other|my friends?|other players)|connect|play with)|disconnect\w*|connection (issues?|problems?|errors?|lost)"
     + r"|network error|desync\w*|grief\w*|forced online|always online",
     near_zh(r"联机|多人|好友|朋友|服务器|组队") + r"|掉线|连不上|连接(失败|超时|不上)|没有联机|不能联机|无法联机"),
    ("controls_ui", "Controls, UI and maps", "UX",
     near(r"\bcontrols?\b|keyboard|\bmouse\b|controller|joystick|key ?binds?|\bui\b|interface|\bmenus?\b|\bhud\b|\bmaps?\b"
          r"|flight|flying|steering|camera|\bfov\b|field of view|inventory (screen|menu|ui|system|management|layout)|hold(ing)? (e|f|the button|to)")
     + r"|\bclunky|unintuitive|counter-?intuitive|(can't|cannot|no way to|unable to) (rebind|remap)|no (planet |galaxy |proper |real )?map\b"
     + r"|key ?binds?|rebind\w*|remap\w*",
     near_zh(r"操作|键位|手柄|键鼠|界面|菜单|视角|地图|飞行|驾驶") + r"|反人类|不能改键|无法改键"),
    ("vr", "VR", "UX",
     near(r"\bvr\b|virtual reality|headset|\bvive\b|oculus|\brift\b|valve index|\bpsvr\b|\bwmr\b") + r"|motion sick\w*|nause\w*",
     near_zh(r"vr|虚拟现实") + r"|晕3d|晕vr"),
    ("grind", "Grind, resources and inventory", "Design",
     r"\bgrind\w*|feels? like (a )?(job|work)|\bfarm(ing)? (for|resources|materials|units)"
     r"|(not enough|more|limited|small|tiny|lack of|tiny amount of) (inventory|slots|space|storage)|inventory (space|slots|management|limit\w*|is (too |so |very )?(small|limited|tiny))"
     r"|recharg\w*|refuel\w*|"
     + near(r"resources?\b|materials?|refin\w*|\bunits\b|currency|economy|inventory|\bslots?\b|gather\w*|mining|crafting",
            BAD + r"|forever|constantly|endless\w*|repetiti\w*|boring|again and again|over and over|too (much|many|long|slow)|grind\w*"),
     r"太肝|很肝|过肝|肝度|刷刷刷|刷资源|刷材料|重复刷|背包(太小|不够|格子)|格子(太少|不够)|"
     + near_zh(r"资源|材料|背包|库存|格子|收集|采集|挖矿|刷")),
    ("content_depth", "Boring, repetitive, shallow", "Design",
     r"\bbor(ing|ed)\b|repetiti\w*|tedious|shallow|\bempty\b|nothing (much |else |left |new |interesting |meaningful |really )?to do|same (thing|planets?|stuff)"
     r"|(no|lack of|little|not much|not enough|zero) (real )?(content|depth|purpose|goals?|point|story|direction|endgame|end game|reason|substance|variety)"
     r"|pointless|\bdull\b|\bbland\b|gets? (old|boring|stale|repetitive)|\bstale\b|copy[- ]?past\w*|same-?y\b|samey|lifeless|monoton\w*"
     r"|uninspired|meaningless|aimless|walking simulator|tech demo|mile wide|inch deep|nothing new"
     r"|(all|every|most) (the )?(planets?|creatures?|worlds?|systems?)[^.!?\n]{0,25}(same|alike|similar)",
     r"无聊|重复|单调|空洞|没意思|乏味|内容少|内容(太少|不够|匮乏)|没什么(可|好)玩|没(有)?目标|没(有)?深度|千篇一律|换皮"),
    ("combat", "Combat and enemies", "Design",
     near(r"\bcombat\b|sentinels?\b|pirates?\b|\bweapons?\b|\bshoot\w*|\bguns?\b|\bdogfight\w*|enem(y|ies)|fighting|space battles?"),
     near_zh(r"战斗|射击|武器|哨兵|海盗|敌人")),
    ("survival_onboarding", "Hazards, deaths and the start", "Design",
     near(r"\bsurviv\w*|hazard\w*|toxic|radiation|life support|\bstorms?\b|tutorial|starting planet|early game|\bintro\b|new players?|beginning|the start")
     + r"|(keep|kept|constantly|always) (dying|die)\b|died (again|instantly|immediately|repeatedly|constantly)"
     + r"|(die|died|dying|death) (from|to|of|because of) (the )?(cold|heat|toxic|radiation|storms?|hazards?|environment|freezing)|freez(e|ing) to death"
     + r"|(no|bad|terrible|poor|confusing|lack of|forced|long|boring|awful|useless) (tutorial|guidance|explanation|direction)"
     + r"|(don't|didn't|no idea|not sure|never) (know |knew |explain\w* |tells? you )?what to do|steep learning curve|hand-?holding",
     near_zh(r"生存|死亡|危险|教程|新手|开局|引导") + r"|不知道(该)?(干|做)什么|没有引导|没有教程"),
    ("localisation", "Translation and language", "Localisation",
     near(r"translat\w*|locali[sz]\w*|subtitles?\b|\bfonts?\b") + r"|(only|just) in english|no (chinese|russian|german|french|spanish|translation)",
     r"翻译(差|烂|很差|奇怪|错|不好|有问题|看不懂)|机翻|没有中文|无中文|不支持中文|中文(翻译)?.{0,6}(差|烂|错|不好|有问题|奇怪|看不懂)"
     r"|汉化(差|烂|不好|质量|太烂)|字体"),
    ("price_value", "Price and value", "Business",
     r"not worth|waste of (time and |time & |your |my )?(money|cash|\$|\d)|(wasted|waste) (my |your |any )?(money|\$|\d)|money wasted|price (should|is way|is too|was too)|overpriced|over-priced|too expensive|rip-?off\w*|cash grab"
     r"|(price|cost|price tag)[^.!?\n]{0,30}(too high|steep|ridiculous|absurd|outrageous|insane|too much|a joke)"
     r"|(\$ ?60|60 ?(\$|dollars?|bucks|usd)|full price|aaa price)[^.!?\n]{0,30}(for (this|a|an)|is|was|game)"
     r"|(wait|only|buy it|get it)[^.!?\n]{0,20}(sale|discount)|save your money|(want|wanted|give me|get) (my|a) (money back|refund)|money back"
     r"|refund\w* (was )?(refused|denied|rejected|declined)|(can't|cannot|couldn't|unable to|too late (to|for)( a)?) (get a )?refund",
     r"不值|太贵|好贵|很贵|退钱|浪费钱|白花|圈钱|骗钱|价格(太?高|贵)|想退款|要退款|退不了|申请退款|打折(再|时)?(买|入)"),
    ("trust_hype", "Lies, hype and trust", "Communications",
     r"\blie[sd]?\b|\blying\b|\bliars?\b|false advertis\w*|false promises?|broken promises?|empty promises?|over-?promis\w*|under-?deliver\w*"
     r"|(didn't|did not|never|failed to) (deliver|keep (their|his|its) promise)|promised[^.!?\n]{0,40}(but|never|not|didn't|missing)"
     r"|not what (was|they|we were|it was) (promised|shown|advertised)|overhyped|over-hyped|(bought|buy|fell for|believed?) (into )?the hype"
     r"|hype (train|machine)|\bscam\w*|misleading|deceiv\w*|decept\w*|betray\w*|\bfraud\w*|nominat\w*|"
     + near(r"sean murray|\bsean\b|hello games|\bdevs?\b|developers?|trailer|\be3\b|marketing|advertis\w*|support (team|ticket)|communication"),
     r"骗|欺诈|虚假宣传|宣传(片)?.{0,6}(不符|不一样|骗)|与宣传|承诺.{0,6}(没|未)(有)?(兑现|实现|做到)|没(有)?兑现|吹牛|吹嘘|吹得"),
]

# Not a topic: flags reviews that tie their verdict to a recent update or patch.
UPDATE_MENTION = (r"(since|after) (the |this |that |last |latest |recent |new )?(update|patch)"
                  r"|(update|patch) (broke|ruined|killed|destroyed|made)|(new|latest|recent|last) (update|patch)"
                  r"|\bnext update\b",
                  r"更新后|更新之后|新版本|这次更新|上次更新")

LANGS = {"english": 0, "schinese": 1}  # language -> index of the pattern to use
NAMES = [t[0] for t in TOPICS]
INFO = {t[0]: {"label": t[1], "team": t[2]} for t in TOPICS}


def compile_rx(topics):
    """Compiled patterns per topic, plus update_mention. topics_hd2.py reuses this for its codebook."""
    rx = {t[0]: (re.compile(t[3], re.I), re.compile(t[4], re.I)) for t in topics}
    rx["update_mention"] = tuple(re.compile(p, re.I) for p in UPDATE_MENTION)
    return rx


_RX = compile_rx(TOPICS)


def clean(text):
    """Lower case and straighten apostrophes so "don’t" matches "don't"."""
    return (text or "").replace("’", "'").replace("‘", "'").lower()


def label(df, rx=None):
    """Add one True/False column per topic (topic_<name>) plus update_mention and labelled.

    df needs columns "review" and "language". Reviews in other languages get False everywhere
    and labelled = False, so they can be left out of shares. rx is a codebook from compile_rx();
    the default is the No Man's Sky one.
    """
    rx_all = _RX if rx is None else rx
    out = df.copy()
    text = out["review"].map(clean)
    out["labelled"] = out["language"].isin(LANGS)
    for name, rx in rx_all.items():
        col = name if name == "update_mention" else f"topic_{name}"
        out[col] = False
        for lang, i in LANGS.items():
            m = out["language"] == lang
            if not m.any():  # an empty selection maps to a str array, which pandas 3 won't put in a bool column
                continue
            out.loc[m, col] = text[m].map(lambda t, r=rx[i]: r.search(t) is not None)
    out["n_topics"] = out[[f"topic_{n}" for n in rx_all if n != "update_mention"]].sum(axis=1)
    return out
