# Alyx MP in VR: findings, plan and status

Reviewed version: upstream v0.6.2 (commit 8468542); line numbers in the findings refer to that commit, so grep
the symbol if one doesn't match. Scope: playing with every player in VR (no NoVR) on LAN. The work happens in the
fork pandyssia/AlyxMP.

**Status words used here:** **built** = written and passing the fake-engine tests (`devtools/luatest`), not yet
played in VR. **seen working** = confirmed in a two-headset session. **open** = not started.

## Where it stands

| The user's report | Cause | Status |
|---|---|---|
| Wrist pockets disappeared a few levels in, for good | C1: the other player's pickup deleted the pocketed item; the broken state spread through the host's saves | Built; pocket tracking seen working |
| Pickup duplication seems random | H1: pickups were guessed from what disappeared nearby | Built (event-driven pickups, unknown refs found at their spot) |
| Trapped behind scripted doors (Russell's lab, the glove room) | C3: the other player's trigger replayed wherever you stood, closing the door on you | Built |
| A crank-driven roller door the second player couldn't open | C3b: the replayed completion locked a crank that had sprung back | Built |
| Stuck at the vent before Eli's hallway and the window into Russell's: open, shut or unusable depending on who opened it (2026-12-15) | The vent cover has no friction and only the level holds it up: handed back to physics in the other game it dropped shut, and could then be pulled shut and stuck for the opener too. The window: the level shutting it behind the first player was sent on as if they had done it, and the host ignored the guest's hand for 20 s after touching it | Built (`HK.PANELS`, `HK.SHUT_BEHIND`); the same fix covers the two sliding windows (station street, hotel) and the processing plant's vent |
| Stuck in the crashed van (chapter 1, remembered 2026-12-15) | Putting Russell's headset on opens the van, and wasn't shared; grabbing it was, which told the other player's drone that theirs was gone | Built (`HK.LOOSE`, `relay_put_on_headphones`), not seen in VR |
| More places like those (a scan of the whole campaign, 2026-12-15: `docs/agent/BLOCKERS.md`) | Some ways through opened only for whoever opened them: nine padlocked doors (shooting the padlock broke it for both but unlocked one door), bars shot off a train's doors, the train yard console's handle, keycard doors, the first reviver's door. Four others shut in front of a player who wasn't in yet | Built (`HK.LOOSE`, `HK.KEEP_OPEN`), not seen in VR |
| Health station worked only for the host | (first session: works, separately per player) | Seen working |
| Bug canister floated for the host after the guest used theirs | The quest copy moved the host's canister | Built (canisters never moved) |
| **Go to them** didn't work for the guest | The game is paused while SteamVR's dashboard is open | Seen working |
| Crates floating on the guest | Placed objects were left asleep in mid-air | Built |
| Resin not shared | It was shared; some pickups missed their match | Replaced (the user's choice, 2026-12-14): ammo, resin, health pens and grenades are each player's own, nothing about them is synced. Built |
| Guest fell out of the level past a held loading zone | Teleports didn't hold while falling | Built (fall rescue, checked teleports) |
| Items out of sync after the host died | The guest dropped the host's pushed save; over-long console commands were thrown away | Built |
| Other player's gun upgrades not shown | Not synced | Built (`gu`) |
| Glowing blue eyes on one avatar | Unknown: nothing in the logs | Needs where and when |

Sessions so far: two on 2026-12-14 (see "Two-headset sessions" below).

---

## 1. The root cause: the mod was built around NoVR

Several of the mod's core building blocks only worked when NoVR was running. In VR they failed silently:

| What the mod relied on | What happened in VR | Now |
|---|---|---|
| `held(e)` reads the `picked_up` attribute NoVR sets | Always false: the mod never knew you held or pocketed something | VR-aware (C1) |
| "Use" sync (`us`) is sent from NoVR's `useextra.lua` | Never sent | Quest items send it from VR events; other uses still NoVR-only |
| Quest items are copied to everyone through `us` | Never copied | Built (C4) |
| Shot tracers trace from the eye along the view | Skipped in VR | Built (from the gun's muzzle) |
| Chat, `/tp`, `/stuck`, settings menu, HUD | No way to type in a headset | Launcher buttons |
| Avatars send position, head, eye height, weapon | No hand data | Open (phase 6) |

The game's own event list (`hlvr/pak01_dir.vpk` → `resource/game.gameevents`) has the VR events the fixes use:
`item_pickup`/`item_released`, `grabbity_glove_pull`/`grabbity_glove_catch`, `player_stored_item_in_itemholder`/
`player_removed_item_from_itemholder`, the backpack events, `player_health_pen_used`, `player_armed_grenade`,
`player_using_healthstation`, `player_teleport_finish`, `player_upgraded_weapon`. Fields: `docs/agent/VR_FACTS.md`.

---

## 2. Findings

### Critical: broke VR play

**C1. Items in your hand or wrist pocket could be deleted by the other player's pickup.** *Built; tracking seen
working.* The `pg` handler deleted the local copy unless `held(e)`, always false in VR. The pocket then pointed at
a deleted item, the broken state was saved, and the host's saves spread it to everyone.

**C2. The other player could move or freeze items in your hand or pocket** (`onPropMsg`, the host's audit
`onPropAudit`). *Built,* with C1.

**C3. Story triggers replayed wherever the other player stood.** *Built.* `onTrigger` fired the trigger's outputs
with the local player as activator, then deleted a `trigger_once`: a door closing behind one player closed for
the other on the wrong side, and `!activator` outputs (teleports, lifts, sockets) acted on whoever wasn't there.
In the map data: 36 such triggers and 25 one-shot interactables (`docs/agent/SCRIPTED_MOMENTS.md`). The user's
examples:
- Russell's lab entrance (a1_intro_world_2): a `func_physical_button` opens the lockers; `locker_close_trigger`,
  95 units past them, closes them and enables `locker_clip`.
- The gravity glove room (same map): an unnamed trigger 87 units inside closes `mover_door_entry`.
- **C3b.** Crank-driven roller doors (a2_pistol, a2_hideout, a2_drainage): the crank drives the door through
  `Position`, springs back when let go, and disables itself on completion. The replayed completion disabled the
  other player's crank while their door, following a crank that had sprung back, was shut.

**C4. Quest items weren't copied in VR.** *Built.* They're left out of pickup and physics sync on purpose and
relied on `us`.

### High: frequent problems

**H1. Pickup detection was a guess** (`scanItems`: an item within 220 units that disappears, last seen within
160, checked 4 times a second). *Built:* items the VR events say you grabbed are tracked until they go; an unknown
ref stamps what's at its spot and looks again. Items that never pass through a hand still use the guess.

**H2. Health stations aren't synced.** *Seen working without it:* each world keeps its own station and canister.

**H3. Respawning, resyncing and joining replace the guest's whole player state with the host's** (health, ammo,
resin, upgrades, pockets, backpack), including 2.5 s after every guest death. *Kept as it is, by the user's
choice (2026-12-14):* loads stay a full sync with the host. Revive (phase 11.1) would still make loads rarer.

**H4. Triggers created after the level loads were never hooked.** *Built.*

**H5. VR players had no in-headset way to get unstuck.** *Built:* launcher buttons, reached through SteamVR's
desktop view. A wrist menu is phase 3.4.

**H6. The host's game saves itself every time a guest joins, dies or resyncs** (a hitch). *Open.*

### Medium: VR presence and polish
- **M1. Avatars have no hands.** *Open* (phase 6).
- **M2. VR shots weren't shown.** *Built* (from the gun's muzzle).
- **M3. Teleport locomotion slides instead of blinking** under `TELEPORT_DIST` (260). *Open.*
- **M4. Notices don't show in VR** (they're screen text). *Closed (2026-12-15): the user wants no text in VR but the
  players' names. Notices are drawn for NoVR only, and loading zones are colored floors without a label.*
- **M5. The enemy list (`HOSTILE_NPCS`) is hand-written.** *Open:* check against the game's classes (Jeff).
- **M6. `IO_HOOKS` was built for NoVR's interactions.** *Partly built* (push buttons' `OnIn`); the rest needs a
  chapter-by-chapter check.

### Low: engineering
- **L1. Everything travels as text through the game console.** World commands are now kept under 480 characters
  and 60 words, the console's real limits (second session).
- **L2. No tests and no debug log.** *Built* (`devtools/luatest`, `-ampdebug`).
- **L3. VR/NoVR differences aren't listed in the code.** `docs/agent/VR_FACTS.md` lists them.

---

## 3. The plan

Effort: S = an evening, M = a few days, L = a week or more. Phases that are done are summarized; the open ones
keep their detail.

### Done or mostly done
- **Phase 0, diagnostics.** Built: the debug log (`-ampdebug`, the launcher's **Debug log**), **Save logs**.
  Open: a `/why` command, the latency round trip (8.2), the per-frame cost (15.1).
- **Phase 1, stop damaging VR players' items (C1, C2).** Built. Recovery for pockets already broken: the host
  loads a save from before they broke.
- **Phase 2, pickups and quest items (C4, H1).** Built: event-driven pickups, VR quest copies, pocketing counts as
  taking, unknown refs found at their spot. Open: driving pickups for items that never pass through a hand.
- **Phase 8, LAN timing.** Built: LAN mode (players 30 Hz, shown 50 ms behind; objects 30 Hz), switched
  automatically from the measured ping (**LAN: Auto/On/Off**), the host deciding for its guests. Open: the latency
  measurement (8.2); enemies and the audit at LAN rates.
- **Phase 9, LAN game list.** Seen working.
- **Phase 10, launcher buttons.** Built and seen working (**Go to them**). The "let anyone teleport anyone"
  option wasn't needed: anyone can use **Go to them**.
- **Avatar gun upgrades** (from 11.4 / 13): built (`gu`).

### Phase 3: sequences and one-way doors (M-L) — first part built
Built: a remote trigger waits until you're inside it; remote door closes are never replayed; cranks settle before
locking; touch and look triggers aren't shared; ambush triggers fire for everyone at once; **Go to them** fires the
triggers that were waiting for you. Still open:
1. **Group triggers:** block a story trigger in the first player's own game too until everyone is there, the way
   loading zones work (shown with color, not text). A setting, "wait for everyone" by default.
2. **Unstuck from the headset:** a wrist menu (`player_looking_at_wristhud` or a long press) with *Go to*,
   *Bring* (host), *Resync* and *Checkpoint*, on the panorama world panels the name tags use.

### Phase 4: VR interactions audit (M)
1. Go through the interactions you only do with your hands in VR, chapter by chapter, from the game's entity
   classes. Add missing classes and outputs to `IO_HOOKS`.
2. Check `HOSTILE_NPCS` and `STATIC_NPCS` against the game's enemy classes (M5).

### Phase 5: keep each player's inventory — dropped (the user's choice, 2026-12-14)
A guest takes the host's whole player state on every load of the host's save, on purpose. Keeping only the
guest's upgrades was tried and dropped: the host's save refunds the resin the guest spent, so the upgrades came
free, and wrist pockets must never be restored by script. What a script can read and set is in VR_FACTS.md
("Upgrades and resources"), in case this comes back. The options considered:
- Option A: on a guest's death, let the game's own death reload happen, bring the guest next to the host, and let
  the world sync and audit correct the world. The full save only for joining and real desyncs.
- Option B: record the guest's inventory before loading the host's save and restore it after. The game has
  `hlvr_setresources` and the `*_grant_upgrade` commands, but no script getter for ammo, resin or upgrades has been
  found, and the commands may need `sv_cheats` (VR_FACTS.md).
- Either way the host saves less often (H6).

### Phase 6: VR presence (M-L)
1. **Hands:** both hands' positions and angles in the player state at 15-20 Hz, packed tightly; shown as hand
   models. Bending Alyx's arms to them (IK) is a stretch goal.
2. **Teleports:** on `player_teleport_finish`, snap the avatar instead of sliding it (M3).
3. **Notices:** dropped (M4): players' names are the only text in VR.

### Phase 11: co-op gameplay (M-L)
1. **Downed and revive instead of death reloads (L), high value.** A player who would die is downed at 1 HP; a
   partner revives them with a health pen or by holding a hand on them; if everyone is down, the host reloads its
   checkpoint. Removes most of H3 and H6. Research: stopping death in VR by script, and blocking input while
   downed without breaking the hands.
2. **Difficulty scaling (S-M):** host settings for enemy health and damage, optionally extra enemies.
3. **Loot rules (M):** *decided 2026-12-14 and built:* a copy for each player (`W.ownItem`). A guest takes
   the host's counts on every load, so anything only the guest had picked up was lost to both players. Supplies come
   to about twice the single-player amount; if it's too easy, raise the difficulty (11.2) rather than sharing again.
4. **Upgrade stations (S-M):** mark a station "in use by <name>" while one player is at it.
5. **Handing items over (M):** hand to hand, the receiver's game taking control as soon as they grab it.

### Phase 12: chapters and features known to break (M-L)
1. **Jeff (distillery):** he hunts by sound, and the other player's noise doesn't exist in the host's world. Send
   the guest's noises to the host (`player_covered_mouth` too), or have him target the nearest avatar.
2. **Barnacles:** *built:* the others are told who is caught (`bg`), and killing the barnacle in either world makes
   the other's let go and die. Left: a busy barnacle's tongue still hangs free in the other world.
3. **Elevators and moving platforms:** *built:* `HK.LIFTS`, from the map data. A lift doesn't leave without you; riders
   are shown in your own cab (`lp`); held controls (the plant's hoist, the water tower's cranes) lose no presses.
   Left: the distillery's lift (a scripted teleport, with Jeff), and the trains.
4. **Grenades:** *built:* the other player's grenade is shown as a stand-in with no physics, and its
   explosion played without damage (`gn`/`gx`). Left: enemies' grenades, the shotgun's grenade launcher.
5. **Hacking puzzles:** "<name> is hacking..." at the puzzle; keep it from being started twice.
6. **Cutscenes and story scenes:** list scenes started near only one player; play the lines for everyone or
   gather everyone first.
7. **The chapter 1 intro** assumes one player: start co-op after the gloves, or let the guest join then.

### Phase 13: communication and presence (S-M each)
1. **Pings:** point and press to drop a marker your partner sees.
2. **Gestures** on the avatar's hands (`player_gestured`), once phase 6 adds hands.
3. **Climbing and mantling** animations (`player_grabbed_ladder`, the mantle events).
4. **Telling avatars apart:** a color per player, set in the launcher.
5. **Watching your partner** while loading or downed.
6. **Proximity voice chat (L, optional).**

### Phase 14: sessions and reliability (S-M each)
1. **Co-op campaign saves:** "Continue co-op" and a chapter picker, apart from single-player saves.
2. **Recovering from a host crash:** keep the session open and rejoin when the host is back.
3. **Report a problem:** zip the logs, version and last sync save (Save logs covers most of it).
4. **Seated, single-controller and left-handed play** in the avatar's gun hand and height detection.
5. **Warn about different Workshop addons** between players.

### Phase 15: performance in VR (S-M)
1. Measure the mod's cost per frame (`W.Tick`, the main tick) and log the slowest frames. Built so far: the heavy
   scans run at most one per frame.
2. Spread scans further if the measurement shows a need.
3. Back off LAN timings when frames run long.

### Phase 16: testing and release (ongoing)
- The user's sessions are normal play with **Debug log** on: `docs/PLAYTEST.md`.
- A VR test route: a save per chapter at a known sequence, a station, a battery puzzle, a glove-pull spot.
- Fixes can be offered upstream to [Requiem-Software/AlyxMP](https://github.com/Requiem-Software/AlyxMP) as pull
  requests, if the user asks.

---

## 4. What's built, and what each still needs confirmed in VR

| Area | What changed | Still to confirm |
|---|---|---|
| C1, C2 held and pocketed items | Tracked from the VR item events (exact entity from `physgun_pickup` in the same frame, the last released item for pockets, else the nearest of the class) and from attachment; never deleted, moved or frozen for another player; not streamed while pocketed. Stale marks are swept (review HIGH-1); pocketing a shared item takes it from the others (HIGH-2) | Where the game keeps pocketed items (the log shows marks cleared) |
| C3 triggers | A remote `trigger_once` waits until you're inside it; remote door closes never replayed; `trigger_multiple`/`trigger_look` not shared (review CRITICAL-1); object-set and catch-up triggers fire with no activator; 342 ambush triggers fire for everyone at once (`trigger_rules.lua`, HIGH-3); **Go to them** fires the triggers waiting for you (HIGH-4) | That the story moves on after a teleport; that nothing needed hangs on a trigger only one player reaches |
| C3b cranks | A crank finished elsewhere is settled where theirs ended before the completion outputs lock it | The debug log's "settled at" |
| H4 late triggers | Hooked within 5 s | |
| Push buttons | `func_physical_button` `OnIn`/`OnOut` hooked (69 connections in the campaign, 6 on `OnPressed`) and replayed as themselves | That `OnIn` fires in VR |
| Pickups (phase 2) | Grabbed shared items tracked until they go; unknown refs stamp what's at their spot (second session's resin) | Other shared items in the next session |
| Own supplies | `W.ownItem`: clips, resin, health pens, grenades and ammo bags send and accept no `pg`/`p`/`pr`/`pa`/`bk`; a smashed `item_item_crate` breaks the other's instead of deleting it | Both can take the same supplies; crates drop for both |
| Lifts (phase 12.3) | A cab button pressed without us aboard is held; a teleport to them sends it. `lp` places riders in our cab | `we're aboard` shows in the log when they step in (a disabled trigger may give no size); nobody is left behind; the host can save on the hotel street; riders stand on the floor; the cranes end up in the same place |
| Barnacles (phase 12.2) | `bg`; `LetGo` before the kill | The right barnacle is named (log: `caught by a barnacle`); a shot from the other player frees the one caught |
| Grenades (phase 12.4) | `gn`/`gx`: a grenade we armed or threw is streamed to a stand-in over there; when it's gone, the explosion's effect and sound play | The arming event fires and finds the right grenade; how it looks; whether a xen grenade that fizzles wrongly explodes over there |
| Quest copies | A battery or keycard taken by one player is put in front of each other player. Never a health station canister, an item the player has had in hand, one they hold, or one fitted into something; a moved copy is woken | That it feels right |
| Moved objects | Woken after placing so they don't hang; the host's audit gives up on an object after 3 tries in a row | No floating crates |
| Teleports | Wait while the game is paused (dashboard); checked 0.2 s later, with `point_teleport` as a fallback, up to 3 tries | Seen working for **Go to them**; the fallback is untested |
| Falling out of the level | A player 600 units below their last ground and still dropping is put back there | |
| Host reloads | A guest takes the host's pushed save unasked (not during a level change) | The guest's launcher says "The host loaded a save" |
| Console limits | World commands under 480 characters and 60 words | No "Command too long" in the console log |
| VR tracers | From the gun's muzzle; the gun nearest the hands if the hand reports the multitool | Every shot shows |
| Gun upgrades | `gu`: the upgrade models on the gun in hand and where, shown on the avatar's pistol and shotgun | That they sit right |
| Gear filter | Nothing on a player's own gun or hands sends a use (the gun's hand-pose helper did, 35 times) | |
| LAN | **LAN: Auto/On/Off**, timing switched live, the host deciding for guests; separate allowances for streamed and one-off world messages (HIGH-5) | Seen working (on at 0 ms) |
| Launcher | **Games on your network**, large in-game buttons for the host or the guest, confirmations, no chat or **Save now**, **Debug log**, **Save logs** (without the controller spam), no NoVR options, the fork's updater | Seen working (list, buttons, logs) |
| Debug log | `-ampdebug`: every world message, VR item event, held mark, held trigger, station event, gun switch; streamed kinds at most once per object every 2 s (MEDIUM-6) | Seen working |
| Frame budget | The heavy scans run at most one per frame | Frame times not measured |
| Protocol | 7: older builds can't join | |

Still open from the December 2026 code review ([agent/REVIEW_2026-12.md](agent/REVIEW_2026-12.md)): backpack clip
refs (MEDIUM-1), props left frozen after a reload (MEDIUM-2), world events lost during a guest's load (MEDIUM-4),
lift buttons (MEDIUM-5), `settleAnim`'s assumptions (MEDIUM-8), and the low ones. HIGH-6 (station canister) is
settled by the canister rule above; MEDIUM-3 (quest copies moving items too often) by the had-in-hand rule.

---

## 5. Two-headset sessions

### First session (2026-12-14, a2_quarantine_entrance, ~25 min, LAN)

| Observed | Log evidence | Result |
|---|---|---|
| **Go to them** didn't work for the guest | The command arrived while SteamVR's dashboard had the game paused; every spot beside the target traced as blocked | Fixed; seen working in the second session |
| Crates floated on the guest | Objects the host moved were placed with zero velocity and stayed asleep in mid-air | Fixed (built) |
| Resin doesn't seem shared | Resin is shared (8 `pg` each way, all matched) | Kept shared then; separate per player since 2026-12-14 |
| Ammo unclear | Clips were shared like resin | Same |
| Batteries shareable | `us` and the quest copy | Works |
| Hacking puzzle unlocks sync | Station `io` replays | Works |
| Health stations work, separately per player | Both stations logged `OnStationOpenReady`/`OnHealingPlayerStart` | Works |
| (in the logs) 1 of 8 host shots sent a tracer | The hand reported the multitool | Fixed (built) |

### Second session (2026-12-14, a2_quarantine_entrance to a2_pistol, ~20 min, LAN)

| Observed | Log evidence | Result |
|---|---|---|
| **Go to them** worked | | Seen working |
| Item sync lost after the host died and reloaded | The guest's launcher dropped the host's pushed save; the guest stayed in the old world for 3 minutes | Fixed (built) |
| (same) | The guest's game threw away 378 world batches: up to 900 characters per command; the console drops over ~512 and cuts at 64 words | Fixed (built) |
| Resin pickup not synced | Resin the level made after loading was "MISSING" on the host: never stamped | Fixed (built) |
| Bug canister floated for the host, couldn't be grabbed | The guest taking theirs moved the host's (already handled) canister in front of the host | Fixed (built) |
| Guest fell out of the level; **Go to them** didn't hold | Six teleports reported done, then back on the falling path | Fixed (built) |
| Glowing blue eyes on one avatar | Nothing in the logs | Needs where and when |
| Saved logs are huge | "[VR] Unknown controller type name" (HP Reverb) several times a frame | **Save logs** leaves them out |
| Guest's reflex sight not on their avatar | `reflex_sights` (`vr_alyxgun_attach_shroud.vmdl`) is a child of the gun | Built (`gu`) |
| (in the logs) Hand-pose helper uses | 35 `io` from `prop_handpose` on the gun in hand, never matched | Fixed (built) |
| (in the logs) "Bad key ... spawnflags" every level | The avatar target's flag was a number the engine never took | Key removed |
| (in the logs) Other misses | Objects and enemies that exist in one world only (crate contents, spawner enemies) | Expected |

---

## 6. Order of work

Finish a stage, play a chapter or two with it, then start the next.

**Stage 1: usable on LAN** — done

| Work | Progress |
|---|---|
| Phase 10: launcher buttons | seen working |
| Phase 0: debug log, Save logs | seen working; latency and frame-cost measurements open |
| Phase 1: VR-aware held/pocket check | built; tracking seen working |
| Phase 9: LAN game list | seen working |
| Phase 8: LAN mode timing | seen working (auto) |
| Phase 3 (part): late triggers | built |

**Stage 2: the reported problems, and dying without loading a save**

| Work | Progress |
|---|---|
| Phase 2: event-driven pickups, VR quest copies | built |
| Phase 3: trigger and door fixes | built; group triggers and the wrist menu open |
| Health stations | seen working |
| Phase 11.1: downed and revive | **next** |

**Stage 3: getting through every chapter**

| Work | Progress |
|---|---|
| Phase 12.2-12.3: barnacles, lifts | built |
| Phase 12.1: Jeff | open |
| Phase 12.4: grenades | built |
| Phase 12.5-12.7: hacking, cutscenes, intro | open |
| Phase 4: VR interactions audit | push buttons built |
| Phase 5: keep guest inventory on join and resync | dropped (the user's choice) |
| Phase 14.1-14.3: co-op saves, host crash recovery, problem reports | Save logs built |

**Stage 4: feel and presence**

| Work | Progress |
|---|---|
| Phase 13.1 + 13.4: pings, telling avatars apart | open |
| Phase 3.4 + 6: wrist menu, hands, teleport snapping | VR tracers and gun upgrades built |
| Phase 11.2-11.5: difficulty, loot rules, upgrade stations, handing items over | open |
| Phase 13.2-13.6, 14.4-14.5, 15: gestures, climbing, spectating, voice, settings, performance | open |

## 7. Limits that stay

- Every player runs their own copy of the game. Physics chain reactions, ragdolls, random crate contents and
  scripted enemy behavior still drift; the audits and resyncs only correct the drift afterwards.
- Nothing can be tested in VR from here: every fix needs a two-headset LAN session to confirm.
