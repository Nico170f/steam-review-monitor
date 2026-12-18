# Topic definitions

The 14 complaint topics for No Man's Sky reviews. The keyword patterns for each topic are in `topics.py`. This file says what each topic means, so hand labels and keyword labels measure the same thing.

## General rules

- Label a topic when the review **complains** about it. A plain mention is not enough: "no crashes so far" is not `crashes`.
- A review can have several topics, or none.
- Label what the review says, not what you think caused it.
- No topic for reviews that only say the game is bad, disappointing or garbage without saying why ("Bad, just don't do it", "Biggest disappointment").
- Judge the whole review, including later edits written into it.
- Use the topic names exactly as written below, separated by `;`.

## Topics

| Topic | Team | Definition | Include | Exclude |
|---|---|---|---|---|
| `performance` | Engine | The game runs or looks worse than it should | Low or unstable FPS, stutter, lag spikes, poor optimisation, long loading or shader compiling, pop-in, low resolution, poor graphics quality, high memory use | Crashes and freezes (`crashes`). Network lag in multiplayer (`multiplayer`) |
| `crashes` | Engine | The game stops working or will not start | Crash to desktop, freezes that need a restart, black or white screen, will not launch, "never worked for me", driver or Vulkan errors that block play | Getting stuck in a quest or in terrain while the game still runs (`bugs`) |
| `save_progress` | Engine | The player loses saved progress or things they owned | Corrupt or missing saves, save will not load, cloud save lost, base, ship, freighter or inventory gone, progress reset, no autosave | Losing items on death as designed (`survival_onboarding`). Choosing to restart (no topic) |
| `bugs` | QA | Something in the game does not work as intended | Glitches, broken or stuck quests, falling through terrain, settings that do not apply, broken base parts, "buggy mess" | Crashes (`crashes`). Features that work but are badly designed (the design topic) |
| `multiplayer` | Network | Problems with playing together or online | Co-op bugs, cannot join or see friends, server and connection problems, griefing, cross-platform problems, multiplayer too limited or missing, forced online | Single-player bugs (`bugs`). "Play it with friends" as advice (no topic) |
| `controls_ui` | UX | Hard to control or navigate | Keyboard and mouse, controller, key binding and remapping, flight and ship handling, camera, menus, HUD, inventory screens and layout, no planet map | Not enough inventory space (`grind`). Not knowing what to do next (`survival_onboarding`) |
| `vr` | UX | Problems specific to playing in VR | VR performance, VR controls, VR bugs, VR motion comfort | The same problem outside VR (the matching topic) |
| `grind` | Design | Progress takes too much repeated work | Resource gathering, refining, recharging tools, economy and prices in the game, nerfs to ways of earning, not enough inventory slots, "feels like a job" | Content that is boring but quick (`content_depth`). Inventory screens (`controls_ui`) |
| `content_depth` | Design | Not enough to do, or it is the same everywhere | Boring, repetitive, shallow, empty, pointless, no goals or story, planets and creatures all look alike, nothing new after a few hours, updates that add little | Repetition because of grinding for resources (`grind`) |
| `combat` | Design | Fighting is bad or annoying | Space and ground combat, sentinels, pirates, weapons, enemies, being attacked too often | Dying to the environment (`survival_onboarding`) |
| `survival_onboarding` | Design | The start of the game or the survival layer is too harsh or unclear | Hazards, storms, toxic or radiation damage, life support, bad starting planet, deaths that feel unfair, weak or confusing tutorial, no guidance, too hard for new players, lost after returning to the game | Deaths caused by a bug (`bugs`). Controls that are hard to learn (`controls_ui`) |
| `localisation` | Localisation | Problems with language support | Bad or missing translation, subtitles, text or guides only in English, font problems in other languages | Reviews written in another language without mentioning translation (no topic) |
| `price_value` | Business | The game costs too much for what it is | Price too high, not worth the money, only buy on sale, wanting money back, refund refused, "waste of money" | Just reporting a refund ("I refunded it", no topic). Money inside the game (`grind`) |
| `trust_hype` | Communications | The developers or marketing let players down | Lies, broken promises, false advertising, hype, Sean Murray or Hello Games criticised, no communication or support replies, "scam", pre-order regret | General disappointment with no target (no topic) |

## Close calls

| Situation | Topics |
|---|---|
| A bug wiped my base | `bugs;save_progress` |
| The game crashed and I lost my progress | `crashes;save_progress` |
| An update broke the game and it will not start | `crashes` |
| Loading takes 20 minutes and then the game freezes | `performance;crashes` |
| I fell through the ground and died | `bugs` |
| The new inventory screen is bad | `controls_ui` |
| Not enough inventory slots | `grind` |
| Every planet is the same and all you do is mine | `content_depth;grind` |
| Not worth $60, they lied about multiplayer | `price_value;trust_hype;multiplayer` |
| Refunded after an hour, boring | `content_depth` |
