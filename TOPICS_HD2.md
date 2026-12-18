# Topic definitions: Helldivers 2

The 14 complaint topics for Helldivers 2 reviews. The keyword patterns for each topic are in `topics_hd2.py`. This file says what each topic means, so hand labels and keyword labels measure the same thing. The general rules are the same as for No Man's Sky (`TOPICS_NMS.md`).

The review window is 19 Jul to 16 Nov 2026. Most of the negative reviews in it came after the switch to Easy Anti-Cheat (EAC) on 20 Oct 2026, which broke most mods. Chinese reviews use nicknames: 箭头 is Arrowhead, 小蓝熊 or 蓝熊 is Easy Anti-Cheat, and 债券 are warbonds.

## General rules

- Label a topic when the review **complains** about it. A plain mention is not enough: "the warbonds got better" is not `monetisation`.
- A review can have several topics, or none.
- Label what the review says, not what you think caused it.
- No topic for reviews that only say the game is bad or ruined without saying why ("Arrowhead moment", "Was good, now bad").
- Judge the whole review, including later edits written into it.
- Use the topic names exactly as written below, separated by `;`.

## Topics

| Topic | Team | Definition | Include | Exclude |
|---|---|---|---|---|
| `anti_cheat` | Security | The anti-cheat itself is the problem | Easy Anti-Cheat in a PvE game, kernel-level access, privacy and "rootkit" worries, locked out on Linux or Steam Deck by the anti-cheat, false or unfair bans | Lost mods (`mods`). Lower FPS after the anti-cheat (`performance`, plus `anti_cheat` if the anti-cheat is blamed) |
| `mods` | Community | Mods stopped working, were banned or are not supported | Mods broken by the anti-cheat, banned for using mods, QOL or bug-fix mods gone, wanting official mod support or a modded mode | Cheat mods and cheaters (`cheaters`) |
| `cheaters` | Security | Cheaters still get into games | Cheaters or hackers in lobbies, free super credit drops from hackers, "the anti-cheat does not stop cheaters" | Complaints about the anti-cheat software itself (`anti_cheat`) |
| `performance` | Engine | The game runs worse than it should | Low or dropping FPS, stutter, poor optimisation, long loading or start-up, high CPU use, worse performance since an update | Crashes and freezes (`crashes`). Network lag and desync (`connection`) |
| `crashes` | Engine | The game stops working or will not start | Crash to desktop, freezes that need a restart, crashes on mission end, cannot start or log in to the game | Getting stuck while the game still runs (`bugs`) |
| `bugs` | QA | Something does not work as intended | Glitches, bugs that stay unfixed for years, stratagem bouncing, hellpod steering, broken weapons or warbond items, wrong mission rewards, clipping | Crashes (`crashes`). Things that work but are badly balanced (`balance`, `enemies_difficulty`). The enemy faction "bugs" |
| `connection` | Network | Problems playing together online | Matchmaking and quickplay, disconnects, cannot join friends, host and client desync, crossplay problems, server outages | Toxic or griefing teammates (`players`) |
| `balance` | Design | Weapons, stratagems and armour are badly balanced | Nerfs, shadow nerfs, weapons that feel weak or useless, buffs that are too small, loadouts that stop working after a patch | Enemy strength and spawns (`enemies_difficulty`) |
| `enemies_difficulty` | Design | Enemies and difficulty are unfair or not fun | Endless spawns and patrols, enemies that one-shot, stagger, stun-lock or ragdoll the player, bullet sponges, difficulty too hard or too easy | Weak player weapons (`balance`). Enemies glitching through walls (`bugs`) |
| `content` | Design | Not enough to do, or it is always the same | Boring, repetitive missions, no new content, delayed content, a stale galactic war, weak major orders or story | Content you have to pay for (`monetisation`) |
| `monetisation` | Business | Paid content, currency and the price | Warbonds and premium warbonds, super credits, paywalls, grinding for currency or medals, paid content that ships broken, not worth the price, wanting a refund | Just reporting a refund ("I refunded it", no topic) |
| `dev_trust` | Communications | The developers or publisher let players down | Arrowhead or Sony "do not listen", "hate the players", incompetence, lies and broken roadmaps, poor communication, the studio taking a break, arrogance towards the community | General disappointment with no target (no topic) |
| `account_platform` | Platform | Account and platform requirements block players | PSN account requirement, region locks and delisting, Linux, Steam Deck and Proton support | Linux players locked out by the anti-cheat (`anti_cheat;account_platform`) |
| `players` | Community | Other players spoil the game | Toxic players, team killing, griefing, being kicked from games, bad teammates | Arguments about the community's reaction to the developers (`dev_trust`) |

## Close calls

| Situation | Topics |
|---|---|
| EAC banned my mods | `anti_cheat;mods` |
| The new anti-cheat dropped my FPS by half | `anti_cheat;performance` |
| They added anti-cheat and there are still cheaters everywhere | `anti_cheat;cheaters` |
| Can't play on Steam Deck since the anti-cheat | `anti_cheat;account_platform` |
| Modders fixed stratagem bouncing and Arrowhead killed the fix | `mods;bugs` |
| The game crashes since the update and the devs don't care | `crashes;dev_trust` |
| They nerf every gun they sell in a warbond | `balance;monetisation` |
| Endless bot drops and my weapons do nothing | `enemies_difficulty;balance` |
| Bugs everywhere (meaning the enemies) | no topic |
| The devs went on holiday instead of fixing the game | `dev_trust` |
