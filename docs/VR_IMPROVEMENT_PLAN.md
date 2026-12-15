# Alyx MP in VR: status and plan

For two or more players, all in VR (no NoVR), on LAN, in the fork pandyssia/AlyxMP (based on upstream v0.6.2,
commit 8468542). How each fix works is in [agent/ARCHITECTURE.md](agent/ARCHITECTURE.md); this file says what was
reported, where it stands and what comes next.

**Status words:** **built** = written and passing the fake-engine tests (`devtools/luatest`), not yet confirmed in VR.
**seen working** = confirmed in a two-headset session. **open** = not started.

Finding numbers (C1, H1, M1...) and phase numbers are cited from the code and the other docs: don't renumber them.

## 1. Where it stands

### What the user reported

| Report | Cause | Status |
|---|---|---|
| Wrist pockets disappeared a few levels in, for good | C1: the other player's pickup deleted the pocketed item; the broken state spread through the host's saves | Built; pocket tracking seen working |
| Pickup duplication seems random | H1: pickups were guessed from what disappeared nearby | Built |
| Trapped behind scripted doors (Russell's lab, the glove room) | C3: the other player's trigger replayed wherever you stood, closing the door on you | Built |
| A crank-driven roller door the second player couldn't open | C3b: the replayed completion locked a crank that had sprung back | Built |
| Stuck at the vent before Eli's hallway and the window into Russell's, depending on who opened it | The vent cover was handed back to physics in the other game and dropped shut. The level shutting the window behind the first player was sent on as if they had done it | Built, with the two sliding windows (station street, hotel) and the processing plant's vent |
| Stuck in the crashed van (chapter 1) | Putting Russell's headset on opens the van and wasn't shared; grabbing it was, so the other player's drone thought theirs was gone | Built |
| More places like those (campaign scan, [agent/BLOCKERS.md](agent/BLOCKERS.md)) | Nine padlocked doors, a train's barred doors, the train yard console, keycard doors and the first reviver's door opened only for whoever opened them; four ways in shut on a player who wasn't in yet | Built |
| The hanging corpse with the shotgun stretched while the other player worked its winch (upstream's build) | The wheel's animation (`GetCycle`, 0 to 1 again every turn) was sent as its completion (0 to 8 turns) and as `Position` (0 to 1 over the whole way). The roller doors' cranks (3, 4 and 25 turns) had the same fault | Built: `HK.WINDERS` |
| Black headcrabs after the flashlight came late for the other player (upstream's build) | Taking the flashlight lets them loose and arms the ambushes after it; it wasn't shared. The same for the soldiers a health station brings in (`a4_c17_tanker_yard`) | Built: `HK.LOOSE` |
| Tripmines: one player's disarmed or exploded mine was still armed for the other (found in the code) | A hack replayed only the mine's outputs, and an explosion wasn't shared | Built: `HK.mineHeard`. Once disarmed, each player has their own to take |
| Health station worked only for the host | Worked in the sessions, separately for each player | Seen working |
| Bug canister floated for the host after the guest used theirs | The quest copy moved the host's canister | Built (canisters never move) |
| **Go to them** didn't work for the guest | The game is paused while SteamVR's dashboard is open | Seen working |
| Crates floating on the guest | Placed objects stayed asleep in mid-air | Built |
| Resin not shared | Some pickups missed their match | Replaced: supplies are each player's own. Built |
| Guest fell out of the level past a held loading zone | Teleports didn't hold while falling | Built |
| Items out of sync after the host died | The guest dropped the host's pushed save; over-long console commands were thrown away | Built |
| Other player's gun upgrades not shown | Not synced | Built |
| Glowing blue eyes on one avatar | Unknown: nothing in the logs | Needs whose, where and when |

### The user's decisions

- **Supplies** (ammo, resin, health pens, grenades) are each player's own (2026-12-14). That's about twice the
  single-player amount: if it's too easy, raise the difficulty (11.2) rather than share them again.
- **A guest takes the host's whole player state on every load** of the host's save (2026-12-14). Keeping only the
  guest's upgrades was tried and dropped: the host's save refunds the resin, so they came free. Wrist pockets must never
  be restored by script.
- **No text in VR except player names** (2026-12-15). State is shown with color or objects; loading zones are colored
  floors.
- **No chat**, and no NoVR options on the surface.

### What the next session needs to confirm

[PLAYTEST.md](PLAYTEST.md) is the players' checklist. For whoever reads the logs:

| Area | Look for |
|---|---|
| Held and pocketed items (C1, C2) | Where the game keeps pocketed items: "isn't with us any more" lines show marks cleared, rightly or wrongly. The engine's own "deleted while in the wrist pocket" line must not appear |
| Held-back triggers (C3) | The story moves on after a teleport; nothing needed hangs on a trigger only one player reaches |
| Cranks (C3b), the winch | "worked to": how far up (0 to 1) against the cycle, which shows how `GetCycle` runs on a wheel of several turns; the other log's "settled at" |
| Push buttons | `OnIn` fires in VR |
| Tripmines | `OnHackSuccess` / `OnExplode` / `OnExplodeTaken` in the `io` lines (does the mine or its socket say it, or only the event: "no output said which"); `DeactivateMine` really disarms; `OnExplode` arrives before the mine is gone; after a load a disarmed mine stays so; the explosion is heard |
| Vent, windows, van, padlocks | The steps in PLAYTEST.md; `io` lines for the names in BLOCKERS.md |
| Lifts | `we're aboard` when they step in (a disabled trigger may give no size); nobody left behind; the host can save on the hotel street; riders stand on the floor; cranes end up in the same place |
| Barnacles | `caught by a barnacle` names the right one; a shot from the other player frees the one caught |
| Grenades | The arming event finds the right grenade; whether a Xen grenade that fizzles wrongly explodes over there |
| Falling, teleports | `fell:` and `tp:`; the `point_teleport` fallback is untested |
| Host reloads | The guest's launcher says "The host loaded a save" |
| Console limits | No "Command too long" |
| Enemies | How often "Your world drifted from the host's" comes up now that named enemies count |
| Joining after playing alone | No pause ("Stopped waiting for the others to load") |
| Frame times | Not measured (15.1) |

---

## 2. Findings

The root cause: upstream was built around NoVR. Its core parts (what's held, uses, quest copies, shot tracers, chat,
menus) relied on NoVR's scripts or a keyboard, and failed silently in VR.

| # | Finding | Status |
|---|---|---|
| **C1** | Items in your hand or wrist pocket could be deleted by the other player's pickup | Built; tracking seen working |
| **C2** | The other player could move or freeze them | Built |
| **C3** | Story triggers replayed wherever the other player stood: doors closed on the wrong side of them, lifts, sockets and teleports grabbed them. 36 such triggers and 25 one-shot interactables ([agent/SCRIPTED_MOMENTS.md](agent/SCRIPTED_MOMENTS.md)) | Built |
| **C3b** | A crank finished by one player locked the other's with its door shut (a2_pistol, a2_hideout, a2_drainage) | Built |
| **C4** | Quest items weren't copied in VR | Built |
| **H1** | Pickups were guessed from what vanished nearby | Built. Items that never pass through a hand still use the guess |
| **H2** | Health stations aren't synced | Not needed: each world keeps its own. Seen working |
| **H3** | Loading the host's save (join, death, resync) replaces the guest's whole player state | Kept, by choice. Revive (11.1) would make loads rarer |
| **H4** | Triggers created after the level loads were never hooked | Built |
| **H5** | No way to get unstuck from the headset | Built: launcher buttons, through SteamVR's desktop view. Wrist menu: 3.2 |
| **H6** | The host's game saves itself every time a guest joins, dies or resyncs (a hitch) | Open |
| **M1** | Avatars have no hands | Open (phase 6) |
| **M2** | VR shots weren't shown | Built |
| **M3** | Teleport locomotion slides instead of blinking under `TELEPORT_DIST` (260) | Open (6.2) |
| **M4** | Notices don't show in VR | Closed: no text in VR |
| **M5** | The enemy list (`HOSTILE_NPCS`) is hand-written | Open: check against the game's classes (4.2) |
| **M6** | The shared interactions (`IO_HOOKS`) were chosen for NoVR | Partly built: push buttons, and everything the blocker scan found. The rest: 4.1 |
| **L1** | Everything travels as text through the game console | Kept within its limits (480 characters, 60 words) |
| **L2** | No tests, no debug log | Built |
| **L3** | VR/NoVR differences weren't written down | [agent/VR_FACTS.md](agent/VR_FACTS.md) |

### From the code review (December 2026)

The code and docs cite these as "review HIGH-1" and so on. The original, with its evidence:
`git show 8a1d32d:docs/agent/REVIEW_2026-12.md`.

| # | Finding | Status |
|---|---|---|
| CRITICAL-1 | `trigger_multiple`/`trigger_look` replayed everywhere with the local player as `!activator` | Fixed: not shared |
| HIGH-1 | `amp_held` marks go stale and are saved | Fixed: swept |
| HIGH-2 | Pocketing a shared item left the other player a copy | Fixed: `pg` when pocketed |
| HIGH-3 | Held-back triggers against the enemy audit (ghost kills, resyncs) | Fixed: ambush list, audit guards |
| HIGH-4 | "Go to them" skipped held-back triggers | Fixed: they fire after the teleport |
| HIGH-5 | The rate limiter dropped one-off events and could disconnect a guest | Fixed: separate allowances |
| HIGH-6 | The guest's station canister | Settled: never copied or moved |
| MEDIUM-1 | Backpack clips matched clips on the floor | Settled: supplies aren't synced |
| **MEDIUM-2** | Props left frozen after a load | **Open** |
| MEDIUM-3 | Quest copies moved items too often | Settled: never one the player has had in hand |
| **MEDIUM-4** | World events lost during a guest's load | **Open** |
| MEDIUM-5 | A replayed lift button moved your lift without you | Fixed: `HK.leftBehind` |
| MEDIUM-6 | The debug log was heavy | Fixed: streamed kinds thinned |
| MEDIUM-7 | Different builds could join each other | Fixed: protocol bumped, builds compared on joining |
| **MEDIUM-8** | `settleAnim`'s assumptions | Fixed for the cranks and the winch; two wheels **open** |
| LOW-1 | Pending triggers fired in arbitrary order | Fixed: oldest first |
| **LOW-2, 3, 4, 5, 7** | Below | **Open** |
| LOW-6 | Docs were stale | Fixed |

### From the sweep by portions (2026-12-15)

| Finding | Status |
|---|---|
| `levelChange` stayed set after a level change made alone, or Stop: the first load after joining paused that game up to 75 s (`HoldTimeout`), and the host's reloads were ignored | Fixed: set only in a session, cleared by `DoStop` |
| The audit never counted missing enemies that have names (most do), so a guest without them never asked for a resync | Fixed: `onAudit`. May mean more resyncs (at most one per 3 minutes) |
| An object's last position (`pr`) was dropped when a guest moved a lot at once | Fixed: a one-off in `AllowedWorld` |
| Uninstalling without write access installed instead; a locked file left the hook behind | Fixed, but the administrator restart hasn't been run |
| A failed sync wasn't tried again in the host's level; a cancelled join could still connect; `$` let a final line break through `Clean.*`; gun upgrades left behind by an avatar; a router port left open; a typed address replaced | Fixed |

The open ones from the code review:
- **MEDIUM-2** (plausible). Following a remote prop calls `DisableMotion`, remembered only in `W.props`, which every map
  load and `script_reload_code` empties. A host save made while a guest moves a prop would keep it frozen, hanging in the
  air in every world loaded from it. Unconfirmed: that `DisableMotion` survives a save. Fix: set an `amp_frz` attribute
  when freezing, clear it on release, and in `W.Start` call `EnableMotion` on whatever still has it.
- **MEDIUM-4** (confirmed in the code). World messages sent to a guest between the host's save and the guest's `ready` are
  lost: a duplicate item, a live enemy, a shut door. Fix: buffer them from the `SyncRequest` and replay them as `J` lines,
  as `pendingJournal` does.
- **MEDIUM-8**, what's left (the cranks and the winch are in `HK.WINDERS`). `bridge_crank` (a4_c17_tanker_yard, 8 turns)
  still sends `GetCycle()` as its completion: it moves the animation of `driven_bridge`, not a `func_movelinear`, so there's
  nothing to measure by height. Its "worked to" lines will say what the cycle does. `11478_6233_tutorial_wheel`
  (a3_distillery) moves its gate through `PositionInitialLimitsRemap`, which isn't replayed.
- **LOW-2.** `Lan.cs`: an exception other than `SocketException`/`ObjectDisposedException` in the listener thread ends the
  launcher, and a persistent `SocketException` spins; overlapping `Announce` calls share the static `sender`; `games` has
  no size cap.
- **LOW-3.** `Updater.cs` installs without a hash check when GitHub gives no digest: refuse instead.
- **LOW-4.** LAN announcements are unauthenticated: any device on the network can list a fake game, and a guest who joins
  it loads that "host's" save. Show the host's address in the list. The installer could also add the firewall rules (UDP
  27421, TCP 27420): the prompt appears on the desktop while the players are in VR.
- **LOW-5.** `nearTrigger` ignores the trigger's rotation, so a yawed brush's box is wrong. Small impact: the engine fires
  the trigger itself when the player walks in.
- **LOW-7.** `held()` creates closures and runs `pcall` for every prop it checks: cache the hand handles once per frame.

---

## 3. Work order

Finish a stage, play a chapter or two with it, then start the next.

| Stage | Done | Left |
|---|---|---|
| **1. Usable on LAN** | Debug log and Save logs (phase 0), held and pocket protection (1), LAN timing (8), LAN game list (9), launcher buttons (10), late triggers | Latency and frame-cost measurements (8.2, 15.1) |
| **2. The reported problems, and dying without loading a save** | Pickups and quest copies (2), trigger and door fixes (3), health stations | **Next: 11.1 downed and revive.** Also group triggers (3.1) |
| **3. Getting through every chapter** | Barnacles (12.2), lifts (12.3), grenades (12.4), ways through the level (the blocker scan) | Jeff (12.1), hacking, cutscenes, intro (12.5-12.7), interactions audit (4), co-op saves and crash recovery (14.1-14.2) |
| **4. Feel and presence** | VR tracers, gun upgrades on avatars, separate supplies (11.3) | Wrist menu (3.2), hands and teleport snapping (6), pings and telling avatars apart (13.1, 13.4), difficulty, upgrade stations, handing items over (11), the rest of 13-15 |

---

## 4. Open work, by phase

Effort: S = an evening, M = a few days, L = a week or more. Phases 1, 2, 9 and 10 are done; phase 5 (keeping each
player's inventory) was dropped by the user's choice.

**Phase 3: sequences and one-way doors** (M-L)
1. **Group triggers:** block a story trigger in the first player's own game too until everyone is there, as loading
   zones do (shown with color). A setting, "wait for everyone" by default.
2. **Wrist menu** (`player_looking_at_wristhud` or a long press): *Go to*, *Bring* (host), *Resync*, *Checkpoint*, on the
   panorama world panels the name tags use. Its labels would be text in VR: ask the user first.

**Phase 4: VR interactions audit** (M)
1. Go through what's only done by hand in VR, chapter by chapter, from the game's entity classes; add what's missing
   to `IO_HOOKS`. The blocker scan covers what can stop a player, not the rest.
2. Check `HOSTILE_NPCS` and `STATIC_NPCS` against the game's enemy classes (M5).

**Phase 6: VR presence** (M-L)
1. **Hands:** both hands' positions and angles in the player state at 15-20 Hz, shown as hand models. Bending Alyx's
   arms to them (IK) is a stretch goal.
2. **Teleports:** on `player_teleport_finish`, snap the avatar instead of sliding it (M3).

**Phase 8: LAN timing**
- 8.2: measure the round trip. Also enemies and the audit at LAN rates.

**Phase 11: co-op gameplay** (M-L)
1. **Downed and revive instead of death reloads (L), high value.** A player who would die is downed at 1 HP; a partner
   revives them with a health pen or by holding a hand on them; if everyone is down, the host reloads its checkpoint.
   Removes most of H3 and H6. Research first: stopping death in VR by script, and blocking input while downed without
   breaking the hands.
2. **Difficulty scaling (S-M):** host settings for enemy health and damage, optionally extra enemies.
3. Loot rules: done (separate supplies).
4. **Upgrade stations (S-M):** show a station as in use while one player is at it.
5. **Handing items over (M):** hand to hand, the receiver's game taking control as soon as they grab it.

**Phase 12: chapters and features known to break** (M-L)
1. **Jeff (distillery):** he hunts by sound, and the other player's noise doesn't exist in the host's world. Send the
   guest's noises to the host (`player_covered_mouth` too), or have him target the nearest avatar.
2. **Barnacles, left over:** a busy barnacle's tongue still hangs free in the other world.
3. **Lifts, left over:** the distillery's (a scripted teleport, with Jeff), and the trains.
4. **Grenades, left over:** enemies' grenades, the shotgun's grenade launcher.
5. **Hacking puzzles:** show one as taken while someone works on it; keep it from being started twice.
6. **Cutscenes and story scenes:** list the scenes started near only one player (their outputs aren't shared, so a door
   a scene opens depends on each world running it); play them for everyone, or gather everyone first.
7. **The chapter 1 intro** assumes one player: start co-op after the gloves, or let the guest join then.

**Phase 13: communication and presence** (S-M each)
1. **Pings:** point and press to drop a marker your partner sees.
2. **Gestures** on the avatar's hands (`player_gestured`), once phase 6 adds them.
3. **Climbing and mantling** animations (`player_grabbed_ladder`, the mantle events).
4. **Telling avatars apart:** a color per player, set in the launcher.
5. **Watching your partner** while loading or downed.
6. **Proximity voice chat (L, optional).**

**Phase 14: sessions and reliability** (S-M each)
1. **Co-op campaign saves:** "Continue co-op" and a chapter picker, apart from single-player saves.
2. **Recovering from a host crash:** keep the session open and rejoin when the host is back.
3. Problem reports: done (Mark problem, Save logs).
4. **Seated, single-controller and left-handed play** in the avatar's gun hand and height detection.
5. **Warn about different Workshop addons** between players.

**Phase 15: performance in VR** (S-M)
1. Measure the mod's cost per frame (`W.Tick`, the main tick) and log the slowest frames. The heavy scans already run at
   most one per frame.
2. Spread scans further, or back off LAN timings when frames run long, if the measurement shows a need.

**Phase 16: testing and release**
- A VR test route: a save per chapter at a known sequence, a station, a battery puzzle, a glove-pull spot.
- Offer fixes upstream as pull requests, if the user asks.

---

## 5. Two-headset sessions

What they taught about the engine is in [agent/VR_FACTS.md](agent/VR_FACTS.md).

**First (2026-12-14, a2_quarantine_entrance, about 25 min).** Worked: batteries, hacking puzzle unlocks, health
stations, the LAN list, buttons and logs. Found and since fixed: **Go to them** while the dashboard pauses the game,
floating crates, 1 of 8 host shots showing a tracer (the hand reported the multitool).

**Second (2026-12-14, a2_quarantine_entrance to a2_pistol, about 20 min).** Worked: **Go to them**, LAN mode switching on
(0 ms), pocket tracking. Found and since fixed: the guest's launcher dropping the host's pushed save; 378 world batches
lost to the console's length limit; resin made after loading never matched; the floating bug canister; teleports not
holding while falling; gun upgrades not shown; controller-name spam in the logs; 35 uses sent by the gun's own hand-pose
helper. Expected and left alone: misses for things that exist in one world only (crate contents, spawner enemies).

Nothing built since (separate supplies, lifts, barnacles, grenades, colored loading zones, the vent, window, van and
blocker fixes) has been played yet.

## 6. Limits that stay

- Every player runs their own copy of the game. Physics chain reactions, ragdolls, random crate contents and scripted
  enemy behavior still drift; the audits and resyncs only correct the drift afterwards.
- Nothing can be tested in VR from here: every fix needs a two-headset LAN session to confirm.
