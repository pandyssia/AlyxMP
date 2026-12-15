# Alyx MP in VR: code review and improvement plan

Reviewed version: upstream v0.6.2 (commit 8468542). Scope: playing with every player in VR (no NoVR), the
setup the mod's author tests least. Line numbers in the findings refer to that commit. This plan is being
carried out in the fork pandyssia/AlyxMP: see **Fix status** and the progress column in **Order of work**.

Problems reported from several hours of two-player VR co-op on LAN:

1. A scripted door or sequence that one player sets off can leave the other player stuck on the wrong side, with
   no way to set it off again.
2. The health station only works for the host.
3. Whether a picked-up item is shared or duplicated seems random.
4. Wrist pockets disappeared a few levels in and never came back.

---

## 1. The root cause: the mod was built around NoVR

Several of the mod's core building blocks only work when NoVR is running. In VR they fail silently,
with no error:

| What the mod relies on | Where | What happens in VR |
|---|---|---|
| `held(e)` reads the `picked_up` attribute that NoVR sets on whatever the player carries | [world.lua:143-146](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L143) | It's always false: the mod never knows you're holding something, or that it's in your wrist pocket. |
| "Use" sync (`us`) is sent from a line the launcher adds to NoVR's `useextra.lua` | [world.lua:1064-1083](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L1064), [ModFiles.cs:23](../src/Common/ModFiles.cs#L23) | Never sent. Headsets, gloves, story items and stations that NoVR handles through that script aren't synced from VR players. |
| Quest items (batteries, keycards, health vials, reviver hearts) are copied to everyone through `us` | [world.lua:55-58](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L55), [world.lua:1098-1105](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L1098) | Never copied. The other player's copy stays where it was. |
| `physgun_pickup` marks an object as yours to simulate | [main.lua:1825](../mod/game/hlvr/scripts/vscripts/alyxmp/main.lua#L1825), [world.lua:1925](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L1925) | NoVR's pickup event; VR uses `item_pickup` / `grabbity_glove_catch` instead. |
| Shot tracers trace from the eye along the view | [main.lua:1314](../mod/game/hlvr/scripts/vscripts/alyxmp/main.lua#L1314) | Skipped in VR: other players see no tracer or impact from VR shots. |
| Chat, `/tp`, `/stuck`, the settings menu, the HUD | MenuKeys, ChatOverlay, menu code | NoVR-only. In the headset a VR player has no way to type a command. |
| Avatars send position, head yaw/pitch, eye height, weapon | [Wire.cs:394-405](../src/Launcher/Wire.cs#L394) | No hand data: a VR player's avatar can't show where their hands are. |

**The game already reports most of what's missing.** HL:Alyx's own event list
(`hlvr/pak01_dir.vpk` → `resource/game.gameevents`) has VR events the mod doesn't listen to:

| Event | Fields | Use |
|---|---|---|
| `item_pickup` / `item_released` | `item` (class), `item_name`, `wasparentedto` | Holding: replaces `held()` |
| `grabbity_glove_pull` / `grabbity_glove_catch` | `entindex`, `item`, `item_name` | Glove pulls, with the exact entity |
| `player_stored_item_in_itemholder` / `player_removed_item_from_itemholder` | `item`, `item_name` | Wrist pockets |
| `player_drop_ammo_in_backpack` / `player_drop_resin_in_backpack` / `player_retrieved_backpack_clip` | `ammotype` | Backpack pickups: a reliable "taken" signal |
| `player_health_pen_used`, `player_armed_grenade` | | Consumables used |
| `player_using_healthstation`, `health_station_open` | | Health stations |
| `player_teleport_finish` | position, map | Teleport locomotion (pose jumps) |
| `player_gestured` | `item` | Could be used to show gestures on avatars |
| `save_game_loaded`, `game_saved` | | Better than parsing console lines |

These are the basis of most fixes below.

---

## 2. Findings

Each finding lists its severity, what goes wrong, and where. The issue numbers match the problems you reported.

### Critical: breaks VR play

**C1. Items in your hand or wrist pocket can be deleted by the other player's pickup (issues 3 and 4).**
When the other player picks up a shared item (health pen, grenade, ammo, resin), your game deletes its copy unless
`held(e)` says you're holding it ([world.lua:1849-1855](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L1849)). In VR
that check is always false, so an item in your pocket or hand gets deleted. The pocket's slot then points at a
deleted item, and the broken state is saved. The saves that go to everyone are the host's, so it spreads to both
players and survives level changes. This is very likely why your pockets disappeared.

**C2. The other player can move or freeze items in your hand or pocket.**
`onPropMsg` ([world.lua:583-608](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L583)) and the host's
resting-position audit `onPropAudit` ([world.lua:1701-1713](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L1701))
only skip items that `held()` reports. In VR they can grab an object out of your hand, or call `DisableMotion()` on
it and move it. Only items that are parented to something are protected
(`propClass`, [world.lua:391-394](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L391)).

**C3. Story triggers replay wherever the other player is standing (issue 1).**
`onTrigger` ([world.lua:1017-1026](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L1017)) fires the trigger's
outputs with the local player as activator, then **deletes** a `trigger_once`. So when one player sets off a sequence
that closes a door behind them, the other player's door closes too, on the wrong side, and the trigger is gone.
Because the trigger fires with the local player as activator, outputs aimed at `!activator` (teleports, scenes, speed
changes) also act on the player who wasn't there.

The user's examples, checked in the map data (`devtools/ents.py`; the full list is in
`docs/agent/SCRIPTED_MOMENTS.md`: 36 such triggers and 25 one-shot interactables across the campaign):
- Russell's lab entrance (a1_intro_world_2): a `func_physical_button` opens the lockers (`func_movelinear`);
  `locker_close_trigger`, 95 units past them, closes them and enables `locker_clip`. Pressing the button again
  reopens the lockers but leaves the clip on, so a player caught outside is stuck.
- The gravity glove room (same map): Russell's scene opens `mover_door_entry`; an unnamed trigger 87 units inside
  closes it and enables its clip.
- Crank-driven roller doors (a2_pistol, a2_hideout, a2_drainage): the crank drives the door through its
  `Position` output, springs back to 0 when let go (`returntocompletion`), and disables itself on completion. The
  replayed completion disabled the other player's crank while their door, following a crank that had sprung
  back, was shut (C3b).

**C4. Quest items aren't copied in VR (issues 2 and 3).**
Batteries, keycards, health vials and reviver hearts are left out of pickup and physics sync on purpose
([world.lua:393](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L393),
[world.lua:626](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L626)) and rely on `us` to give everyone a copy,
which VR never sends.

### High: frequent problems

**H1. Pickup detection is a guess.**
`scanItems` ([world.lua:613-630](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L613)) assumes that an item within
220 units that disappears was taken by you, and it reports that only if the item was last seen within 160 units. It
checks 4 times a second. The guess fails in several ways:
- Glove pulls from farther away are missed, so the other player keeps a duplicate.
- Items that disappear for other reasons (a script removes them, a crate breaks) are reported as picked up.
- Items you pocket don't disappear at all in VR, so nothing is reported.

**H2. Health stations aren't synced at all (issue 2).**
`item_healthcharger`, `item_health_station_charger`, `item_healthcharger_internals` and the vial aren't in `IO_HOOKS`
([world.lua:645-695](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L645)). In NoVR the station was handled
through `useextra.lua`; in VR nothing handles it. Why it works *only for the host* isn't proven yet. The likely
reason: every guest respawn, resync and join loads the **host's** save (H3), which puts the station and vial back to
the host's state. This needs a repro with logging (phase 0).

**H3. Respawning, resyncing and joining replace the guest's whole player state with the host's.**
`RequestSync` loads the host's `.sav` ([Session.cs:942-968](../src/Launcher/Session.cs#L942)). A save holds a single
player, the host's, so the guest takes on the host's health, ammo, resin, weapon upgrades, wrist-pocket contents and
backpack. That loses the guest's own progress, and it spreads any broken state the host has (C1). It also happens
automatically 2.5 s after every guest death ([Session.cs:1035-1042](../src/Launcher/Session.cs#L1035)), at the same
time as the game's own death reload.

**H4. Triggers created after the level loads are never hooked.**
`trigger_once` is hooked once, in `hookAll` ([world.lua:840-846](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L840)).
The round-robin `hookSome` only covers `IO_HOOKS` classes, which don't include `trigger_once`. Triggers spawned later
by templates or scripts never sync.

**H5. VR players have no in-headset way to get unstuck.**
`/tp`, `/stuck` and `/checkpoint` exist ([Session.cs:1207-1336](../src/Launcher/Session.cs#L1207)), but in VR they can
only be typed into the launcher's chat box on the desktop, and the README doesn't mention them.

**H6. The host's game saves itself every time a guest joins, dies or resyncs.**
That causes a visible hitch mid-fight ([Session.cs:1443-1448](../src/Launcher/Session.cs#L1443)). In VR a hitch causes
discomfort, not just annoyance.

### Medium: gaps in VR presence and polish

- **M1. Avatars have no hands.** VR players' hands aren't sent or shown, so pointing, handing things over and aiming
  can't be seen.
- **M2. VR shots aren't shown.** There are no tracers or impacts from VR players' shots (M1 is needed to know where
  the gun points). Only the muzzle flash and sound play.
- **M3. Teleport locomotion isn't smoothed.** A teleport jump is interpolated like walking whenever it's shorter
  than `TELEPORT_DIST` (260), so other players see the avatar slide instead of blink. `player_teleport_finish` could
  mark the jump.
- **M4. Notices may not be visible in VR.** Zone labels use `DebugDrawText` and messages use `game_text`. Whether
  either shows in the headset needs checking (the name tags were already moved to world panels for this reason).
- **M5. The enemy list is hand-written.** `HOSTILE_NPCS` ([world.lua:47-48](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L47))
  should be checked against every enemy class the game has. For example, the blind zombie in the distillery chapter
  probably isn't covered.
- **M6. The `IO_HOOKS` list was generated for NoVR's interactions.** VR-only interactions (two-handed lifts, combine
  consoles worked by hand, puzzles solved by hand) need checking chapter by chapter.

### Low: engineering

- **L1. The data path is slow.** Everything travels as text through the game console, with 480-character world
  messages and console commands capped near 900 characters ([Session.cs:1173-1189](../src/Launcher/Session.cs#L1173)).
  That's fine today, but it limits adding hand data at 20 Hz unless it's packed tightly.
- **L2. There are no tests and no debug log of world events.** Desyncs can't be diagnosed after the fact.
- **L3. Behavior differs between VR and NoVR, but the code doesn't spell it out.** `A.isVR` checks are scattered
  through the code with no list of which features exist in which mode.

---

## 3. The plan

The work is split into phases. Each phase can be tested on its own on LAN with two headsets. Rough effort:
S = an evening, M = a few days, L = a week or more.

### Phase 0: diagnostics first (S)
Goal: when something goes wrong, be able to see why.
- Add an `amp_debug 1` switch. While it's on, each game writes every world message it sends, receives, applies or
  drops, and why, to `alyxmp_debug.log`. Include the ref, the class, the name, the distance to the player and the
  result (applied, couldn't find the entity, ignored as a repeat, out of range).
- Add a `/why` launcher command that writes the last 200 entries of that log.
- Log every VR game event from section 1 with its fields, to confirm what each one really carries.
- **Use it to settle the health station question (H2) before fixing it.**

### Phase 1: stop the mod from damaging VR players' items (S-M), critical
Goal: fix C1, C2 and the pocket loss.
1. Replace `held(e)` with a VR-aware check:
   - Hands: on `item_pickup`, find the entity of that `item` class (and `item_name`, if any) nearest a VR hand
     (`GetHMDAvatar():GetVRHand(i)`) and mark it held. Clear the mark on `item_released`. For glove catches, use the
     `entindex` from `grabbity_glove_catch`.
   - Pockets: on `player_stored_item_in_itemholder`, mark the matching item as pocketed. Clear the mark on
     `player_removed_item_from_itemholder`.
   - As a fallback, treat anything parented to the player, the HMD avatar or a hand as held.
   - Keep the NoVR `picked_up` check alongside, so NoVR keeps working.
2. Never delete, move or freeze an item that's held, pocketed or parented to anything. Apply this in the `pg`,
   `p`/`pr` and `pa` handlers.
3. Recovery: document that the host should load a save from before the pockets broke. Also research whether the
   pocket state can be repaired by script (wrist-pocket script functions, or the player's attributes and context).

### Phase 2: dependable pickups, quest items and consumables (M)
Goal: fix issue 3 and C4/H1.
1. Detect pickups from events instead of guessing from disappearance:
   - `player_drop_ammo_in_backpack`, `player_drop_resin_in_backpack`, pocket storing, `player_health_pen_used`,
     `player_armed_grenade` and `grabbity_glove_catch` say what was taken. Send `pg` for the item that was just
     in the hand (from the phase 1 tracking).
   - Keep the disappearance check only as a fallback, and only for items that had been in your hand or tracked by
     the glove.
2. Copy quest items in VR without `us`. When you take a battery, vial, keycard or heart (pickup or pocket event),
   send a new `qt ref` message. The other games either leave their own copy in place for that player to take, or
   spawn a fresh copy next to that player if theirs is already gone. Give everyone their own copy and never delete
   anyone's.
3. Write down the item rules (shared / personal / copied) in one table in the code and the README, so the
   behavior stops looking random.

### Phase 3: sequences and one-way doors (M-L)
Goal: fix issue 1 (C3, H4, H5).
1. **Group triggers.** When a `trigger_once` (or a `trigger_multiple` that feeds a sequence) fires for one player,
   don't replay it in the other games right away. Instead:
   - Hold the trigger in a "waiting" state for that player and show a world-space "waiting for <name>" marker at the
     trigger.
   - Replay it in every game once every player is within N units of the trigger (or inside it), or once a timeout
     passes. After the timeout, bring the late players to the player who set it off (use `amp_near`) before
     replaying.
   - Better still: block the trigger in the first player's own game too, until everyone is there, the way loading
     zones already work ([world.lua: zones](../mod/game/hlvr/scripts/vscripts/alyxmp/zones.lua)). This keeps both
     worlds identical, at the cost of making players wait at story beats. Make it a setting, with "wait for
     everyone" as the default.
2. Replay outputs with the right activator. When a replayed output targets `!activator`, use the player who is
   actually inside the trigger, or skip outputs that teleport the activator for anyone outside it.
3. Hook triggers that appear later: add `trigger_once` to the round-robin `hookSome`, with the same flag check.
4. **Unstuck from the headset.** Use `player_looking_at_wristhud` (or a long press on a free controller button) to
   open a small world-panel menu on the wrist, with *Go to <player>*, *Bring <player> to me* (host), *Resync* and
   *Checkpoint* (host). This reuses the panorama world-panel setup the name tags already use. Also document the
   chat commands in the README.

### Phase 4: health stations and VR interactions (M)
Goal: fix issue 2 (H2, M6).
1. Based on the phase 0 log, decide how stations should work. Recommended: **each player heals in their own world
   and nothing about a station is shared**, except that a station already used up stays used up for everyone.
   That means:
   - stop the host's save from putting a station or vial back on guests (see phase 5), and
   - hook `player_using_healthstation`, and the station's own outputs once the log shows which ones fire, so a
     station that's finished in one world is finished in all of them.
2. Go through the interactions you only do with your hands in VR, chapter by chapter. Make a checklist from the
   game's entity classes and test each one in VR with two players. Add the missing classes and outputs to
   `IO_HOOKS`, and missing named story steps to a table like `NOVR_DONE`.
3. Check `HOSTILE_NPCS` and `STATIC_NPCS` against the game's enemy classes (M5).

### Phase 5: keep each player's inventory (L), research needed
Goal: fix H3. Guests stop losing their own items, and stop getting the host's.
- **Downed and revive (phase 11.1) removes most of this problem**, since deaths stop loading saves. Do that first;
  what's left here is joining and real desyncs.
- Option A: on a guest's death, don't load the host's save. Let the game's own death reload happen,
  then bring the guest next to the host and let the world sync and audit correct the world. Use the full save only
  for joining, and when the world has really drifted.
- Option B: before loading the host's save, record the guest's inventory (health, ammo counts, resin, weapons and
  upgrades, pocket contents) through script. Then restore it after the load. Which parts of the player state can be
  read and written from VScript in VR needs research.
- Either way, the host's game saves itself less often (H6): only on join and on a real desync, never on a guest's
  death.

### Phase 6: VR presence (M-L)
Goal: VR players can see each other properly (M1-M4).
1. **Hands.** Add both hands' positions and angles to the player state, about 15-20 Hz, packed as short integers so
   the console line stays small (L1). Show them as hand or glove models at those positions. Bending Alyx's arms to
   reach them (IK) on the current animated avatar is a stretch goal.
2. **Shots.** Use the gun hand's position and direction to trace VR shots and send `sh`, so tracers and impacts
   show.
3. **Teleports.** On `player_teleport_finish`, send a flag that tells the other games to snap the avatar instead of
   sliding it.
4. **Notices.** Check `game_text` and `DebugDrawText` in the headset. Move notices, chat and zone labels to world
   panels if they don't show.

### Phase 8: tune for LAN, with low latency and bandwidth no concern (S-M)
Goal: make everyone's view of the other players, objects and enemies as fresh as the network allows.

**Where the delay comes from now.** A movement in one game reaches the other game through these steps:

1. The mod's Lua script prints an `[AMP]` line.
2. The game passes it to the launcher through its console connection (VConsole).
3. The launcher sends it over TCP to the host; a guest's message is relayed by the host.
4. The other launcher queues it. World messages wait up to 15 ms for the batch timer
   ([Session.cs:168](../src/Launcher/Session.cs#L168)).
5. It's sent to the other game as a console command.
6. The other game deliberately shows it **late**, so movement looks smooth over the internet:

| What | Sent at | Shown this far behind | Where |
|---|---|---|---|
| Players | 20 Hz (+2 Hz heartbeat) | 100-350 ms (`INTERP_MIN`/`INTERP_MAX`) | [main.lua:51-57](../mod/game/hlvr/scripts/vscripts/alyxmp/main.lua#L51) |
| Physics objects | 15 Hz (30 Hz markers) | 120 ms (`PROP_INTERP`) | [world.lua:61-72](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L61) |
| Wheels and levers | 15 Hz | 120 ms (`AI_INTERP`) | [world.lua:108-109](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L108) |
| Enemy positions | checked 4 Hz, sent after 24 units moved or 25° turned | steered or snapped | [world.lua:77-81](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L77), [world.lua:1799-1803](../mod/game/hlvr/scripts/vscripts/alyxmp/world.lua#L1799) |
| Enemy audit (which enemies are alive) | every 4 s | | `AUDIT_EVERY` |
| Pickups noticed | 4 Hz | | `W.nextItems` |

On LAN the network adds about 1 ms. **Almost all the delay is the built-in display delay (100-350 ms) and the
low send rates.** These are deliberate choices for internet play, and they can be much tighter on LAN.

**Changes:**
1. **A "LAN mode" setting**, switched on automatically when every player connected from a private address
   (the launcher already has `IsPrivate`, [MainForm.cs:384](../src/Launcher/MainForm.cs#L384)). The launcher sends
   it with the other settings (`amp_cfg lan 1`), and the Lua scripts pick their timing from it instead of from
   constants:
   - players: 45 Hz, shown 35-60 ms behind, extrapolating for at most 100 ms
   - physics objects: 30 Hz, shown 40 ms behind; held objects re-sent at 10 Hz
   - wheels and levers: 30 Hz, shown 40 ms behind
   - enemies: checked at 15 Hz, sent after 8 units or 10°, so steering is gentler and fights look more alike in
     both games
   - enemy audit: every 1 s, so ghosts and drift are fixed sooner
   - send world messages straight away instead of waiting for the 15 ms batch
2. **Measure before and after.** Add an `amp_lat` round trip that goes game → launcher → other launcher → other
   game → back. Show it in the player list next to the network ping, so the console path's real cost is visible.
   VConsole's own delay is the unknown. If it's large (for example, if the game only sends console output once
   per frame or in batches), the next step is reading the state straight from shared memory or a file. That's a big
   change, so only do it if the measurement says so.
3. **Joining and resyncing load faster on LAN.** A 5-15 MB save transfers in well under a second, so the time goes
   to the host's save and the guest's load. Only the host's save hitch (H6) is worth fixing; see phase 5.
4. Keep TCP. On LAN it isn't the bottleneck, and switching to UDP would add complexity for no visible gain.

### Phase 9: find LAN games automatically (S)
Goal: the guest picks the host from a list, with no address to type.
1. **Host announces itself.** While hosting, the launcher broadcasts a small UDP packet once a second, both to the
   subnet broadcast address and to a multicast group, on a fixed port (for example 27421). It carries:
   - the protocol and mod version
   - the host's name, current level and player count
   - the TCP port
   - whether a password is needed
2. **The guest's launcher listens** on that port while it isn't in a session. It shows a **"Games on your
   network"** list above the address box: name, level, players, a padlock if there's a password, and a version
   warning if they differ. Double-click or **Join** fills in the address and joins.
3. **The join code.** Joining currently needs the host's 6-character code. Two options:
   - Recommended: a host setting **"Let players on my network join without the code"** (on by default when the
     host's address is private). The code goes in the announcement only then. A password, if the host set one,
     is still asked for.
   - Otherwise the list still saves typing the address, but the guest types the 6-character code.
4. **Practical details:**
   - Windows Firewall will ask once for the new UDP port, the same way it already does for the TCP port. The
     installer could add both rules.
   - Broadcasts don't cross VPNs like Tailscale, so typing an address stays available for internet play.
   - Ignore announcements from a different protocol version, rather than showing a game that would refuse to let
     the guest join.
5. Optional: **reconnect automatically** if the link drops (Wi-Fi blip, launcher restart): retry the last host for
   about 30 s before giving up.

### Phase 10: launcher buttons for everything the chat commands do (S)
Goal: no typing needed. In VR, the launcher is reachable in the SteamVR dashboard's desktop view, or by lifting the
headset.

The launcher already has **RESYNC MY WORLD** and **LEAVE SESSION**
([MainForm.cs:32-33](../src/Launcher/MainForm.cs#L32)) and a player list. Add:

1. **Buttons under the player list, for the selected player** (also in a right-click menu):
   - **Go to player**: runs `/tp <name>`. Available to everyone.
   - **Bring to me**: runs `/tp <name> to me`. Host only, as now.
   - **Bring everyone to me**: host only; moves each other player to the host.
2. **Session buttons:**
   - **Save now**: `session.SaveGame()` already exists and is wired to the NoVR menu
     ([MainForm.cs:104](../src/Launcher/MainForm.cs#L104)).
   - **Sync everyone**: host only; sends the host's world to every guest. The NoVR menu's `syncall` does this.
   - **Restart from checkpoint**: host only, with a confirmation box (it's `/checkpoint`).
   - **I'm stuck**: guest only; it's `/stuck` (load the host's world and stand next to the host). It's close to
     Resync, but labeled for the situation.
3. **Make buttons reflect what's possible:** grey out and explain buttons that don't apply, for example "Bring
   to me" for a guest, or "Go to" when that player is on another level.
4. **A LAN-friends option:** a host setting **"Let anyone teleport anyone"**, for trusted LAN sessions. With it on,
   a guest can bring the host to them. In the reported door trap, that's the quickest way out.
5. **Optional global hotkeys** on the desktop, for example Ctrl+Alt+R for resync and Ctrl+Alt+T to go to the host.
   They work without bringing up the launcher window. The VR wrist menu (phase 3.4) is the real fix inside the
   headset.

Buttons call the same code as the chat commands, so the security checks stay in one place.

### Phase 11: co-op gameplay (M-L)
Goal: make the game play like a co-op game, not two single-player games side by side.
1. **Downed and revive instead of death reloads (L), high value.** When a player would die, keep them at 1 HP
   instead: they're downed, can't act, the screen fades to grey, and a world-space "Revive <name>" marker shows
   to the others. A partner revives them by touching them with a health pen, or by holding a hand on them for a
   few seconds. If everyone is down, the host reloads its last checkpoint for everyone.
   - This removes the most common reason a guest loads the host's save, so it also fixes most of H3 (lost
     inventory, broken pocket state spreading) and the save hitch (H6).
   - Research: how to stop death in VR by script (raise health on `player_hurt` before it reaches zero, or limit
     damage), and how to block input and movement while downed without breaking the VR hands.
2. **Difficulty scaling (S-M).** Enemies are tuned for one player. Add host settings: enemy health and damage
   multipliers (set on the host's enemies, since the host runs them), and optionally extra enemies at spawners.
3. **Loot rules (M).** A host setting with three choices:
   - shared, as now: whoever picks something up first gets it
   - **each player gets their own copy** of every ammo, resin and health pickup (uses the quest-item copying
     from phase 2)
   - shared, but resin is split between players
4. **Upgrade stations (S-M).** Weapon upgrades are personal, but the station's animation and state are shared.
   Mark a station as "in use by <name>" while one player is at it, and keep the other player from opening it
   meanwhile.
5. **Handing items over (M).** Pass a battery, clip or grenade from hand to hand. Give the receiving player's
   game control of the item as soon as they grab it (`item_pickup` / glove catch), without the item dropping or
   jumping between the two worlds.

### Phase 12: chapters and features known to break (M-L)
Goal: get through every chapter. Make each item a test case in the phase 16 route.
1. **Jeff (the distillery chapter).** Jeff is run by the host's game and hunts by sound, and the other player's
   noise doesn't exist in the host's world. Options:
   - send the guest's noises to the host (thrown objects, shots, coughing; `player_covered_mouth` tells when a
     player covers their mouth) and play them as sounds at the guest's avatar, so Jeff can hear them
   - or, simpler: have Jeff target the nearest player's avatar while he's searching
2. **Barnacles.** A barnacle only grabs the local player. Use `player_grabbed_by_barnacle` /
   `player_released_by_barnacle` to:
   - show the grabbed player's avatar being lifted
   - let a shot at that barnacle in either world free them, by sending its damage to the grabbed player's game
3. **Elevators, lifts and moving platforms** (`func_tracktrain`, `func_movelinear`, `func_door` used as lifts, the
   vault's tractor beam):
   - sync the platform's position from whoever set it moving
   - send player positions relative to the platform the player stands on, so the avatar doesn't jitter or float
     while riding
4. **Grenades.** When a grenade the other player threw goes off, play the explosion effect and sound in your world,
   with no damage (the host handles enemy damage). Also check that an armed grenade isn't deleted or frozen
   mid-throw by the pickup sync.
5. **Multitool hacking puzzles.** Show "<name> is hacking..." at the puzzle while the other player solves it, and
   keep the puzzle from being started twice.
6. **Cutscenes and story scenes** (`logic_choreographed_scene`, Russell's radio lines, G-Man, the vault ending):
   - list every scene that starts from a trigger near only one player
   - play the voice lines for every player, or move everyone into range first (group triggers, phase 3)
7. **The chapter 1 intro** (headset, gloves, balcony) assumes one player. Offer to start co-op from right after the
   gloves, or let the guest join once the host has them.

### Phase 13: VR presence and communication (S-M each)
Goal: help players coordinate when they can't easily hear each other.
1. **Pings.** Point and press a button to drop a short-lived marker your partner sees, with a sound. Use the hand
   data from phase 6 for where it points.
2. **Gestures.** Show `player_gestured` on the avatar's hands once phase 6 adds hands.
3. **Climbing and mantling.** Add avatar animations for ladders and mantles (`player_grabbed_ladder`,
   `player_continuous_mantle_finish`, `player_continuous_jump_finish`).
4. **Telling avatars apart.** A color tint per player (gloves or jacket), set in the launcher, or a choice of
   character model.
5. **Watching your partner** while waiting to load or while downed: a camera that follows the partner's avatar.
6. **Proximity voice chat (L, optional).** Voice through the launcher, coming from the avatar's position. Lower
   priority if you already use Discord.

### Phase 14: sessions and reliability (S-M each)
1. **Co-op campaign saves.** Add a "Continue co-op" button in the launcher and a chapter picker for the host. Keep
   co-op saves apart from single-player saves.
2. **Recovering from a host crash.** If the host's game crashes, keep the session open in the guest's launcher and
   rejoin everyone automatically when the host is back. A guest taking over as host is possible later, but needs
   the world authority to move between games.
3. **A "Report a problem" button** that zips the launcher log, the debug log (phase 0), the mod version and the last
   sync save.
4. **Settings that change how the avatar should behave.** Respect seated play, single-controller mode and
   left-handed players (`single_controller_mode_changed`, `primary_hand_changed`, `movement_hand_changed`) in the
   avatar's gun hand and height detection.
5. **Warnings about differences between players.** Warn when players have different Workshop addons enabled, or
   different game versions (the game version is already compared).

### Phase 15: performance in VR (S-M)
1. **Measure the mod's cost per frame.** Time `W.Tick` and the main tick with `Time()` checks and report the slowest
   frames in the debug log. VR gives about 11 ms per frame; stutter in VR is worse than in flat games.
2. Spread the heavy scans (`walk`, `scanProps`, `stampNewNpcs`, `hookSome`) further over frames if they show up in
   the measurement.
3. Make the faster LAN mode timings (phase 8) back off on their own when frames run long.

### Phase 16: testing and release (ongoing)
- Write a VR test route: one save per chapter at a known sequence, a station, a battery puzzle and a glove-pull
  spot. Two-player LAN runs with `amp_debug` on.
- Keep a list of known story beats that break, with the log entry for each.
- The project is GPL-3.0 and actively developed upstream, so fixes can be offered back to
  [Requiem-Software/AlyxMP](https://github.com/Requiem-Software/AlyxMP) as pull requests.

---

## Fix status

Done in `world.lua`. Each fix passes the fake-engine tests (`devtools/luatest`) but **hasn't been played in
VR yet**:

| Finding | What changed | Still to confirm in VR |
|---|---|---|
| C1, C2 | Items in a VR hand or wrist pocket are tracked from the game's events and from what they're attached to, and are never deleted, moved or frozen for another player. Pocketed items aren't streamed. | That the events name the item's class, and that the item is near the hands when they fire |
| C3 | A story trigger another player set off waits until you are **inside** it, then fires (first version: within 160 units, which still shut the door in your face: the map data puts these triggers 60-95 units past the door). A remote door close is never replayed, for any door class. | That nothing important hangs on a trigger nobody else reaches |
| C3b (user report, map data) | Wheels and cranks finished by another player: yours is settled where theirs ended (completion value, `Position`, return-to-completion amount) before the level's completion outputs lock it. Before, the roller-door crank sprang back, the door dropped shut, and the crank was then disabled. | That `ent_fire_output <name> Position <v>` passes the value to what the wheel drives (the debug log shows "settled at") |
| H4 | Triggers created after the level loads are hooked within 5 s | |
| Phase 0 (Lua part) | A debug log: launch option `-ampdebug` (plus `-condebug` to write it to a file) | |
| Phase 2 (part) | A shared item the game says you grabbed or glove-caught is tracked from then on. When it goes (backpack, used, thrown grenade exploding far away), the others lose their copy, wherever you were | That the item disappears from the world when it goes into the backpack |
| Phase 2 (part) | Quest items in VR (battery, keycard, health station vial...): taking one sends it once, and each other player gets their own copy put in front of them. Not when they're holding theirs, it's fitted into something, or on a catch-up after loading | That moving the copy in front of the player is what you want for batteries and vials |
| Phase 8 | LAN mode: the other player is shown 50 ms behind instead of 100+, players are sent at 30 Hz instead of 20, objects at 30 Hz instead of 15. A host in LAN mode takes 360 world messages a second from each guest (against 120). Switched on and off while playing (`amp_cfg lan`): the launcher's **LAN: Auto** turns it on once every guest's ping has been under 15 ms for 3 s, off after 3 s over 30 ms (On/Off override it) | How it feels, and the pings it sees on your network |
| (new, map data) | Push buttons (`func_physical_button`) sync: the campaign wires them through `OnIn` (69 connections, 6 on `OnPressed`, which was the only one hooked). Each output is replayed as itself. Buttons hooked by a save from an older version get the new outputs once | That the buttons fire `OnIn` in VR as the map data says |
| 13.x (part) | VR shot tracers: shots are traced from the gun's `muzzle` attachment along the barrel and sent like NoVR's | That `GetHandAttachment`/`GetAttachmentForward` give the gun and its barrel direction |
| 15.1 (part) | The heavy periodic scans run at most one per frame instead of landing together | Frame times (not measured) |
| H5 (logging) | Health stations, their vials and the station events are written to the debug log on both PCs. Nothing about stations is synced yet | One session's log, guest using a station |
| (logging) | The gun in hand and its child entities are logged on weapon switch and upgrade, to learn how upgrades sit on a gun before showing them on avatars | One session's log |
| Review CRITICAL-1 | `trigger_multiple` and `trigger_look` aren't shared any more: each player's own copy fires when they walk in or look. Replayed, they welded the other player to reviver sockets and lifts (`!activator`), teleported them with a fade, and locked the a5_vault exit door. A `trigger_once` set off by something carried (a reviver heart) fires on the other side with no activator, and so does a catch-up replay | That nothing needed hangs on a look or touch trigger only one player sets off |
| Review HIGH-3 | Ambush triggers fire on the other side at once, wherever that player is (342 `trigger_once` in the campaign that only spawn or wake enemies, listed per map in `trigger_rules.lua`, generated from the map data). A guest's enemies aren't removed as "ghosts" for 90 s after the guest set off a trigger, and a guest isn't resynced as "behind" while a trigger is waiting for them | That both worlds get each ambush together |
| Review HIGH-4 | **Go to them**, **Bring here** and **Bring everyone** fire the triggers that were waiting for you, in order: you're past them | That the story moves on after a teleport (Russell's scene, the glove room door) |
| Review HIGH-1 | Held marks that outlive the grip (saved with the game, or a release event that never came) are cleared: a hand mark once the item isn't near a hand, a pocket mark once the item is far away and moving. A held item that hasn't moved for 10 s stops streaming | Where the game keeps pocketed items (the debug log shows marks being cleared) |
| Review HIGH-2 | Putting a shared item (ammo, resin, health pen, grenade) in a wrist pocket takes it from the others at once, like the backpack. Before, their copy dropped to the floor under your avatar for them to take too | |
| Review MEDIUM-6 | The debug log writes each streamed object or enemy at most once every 2 s; one-off events are always logged | |
| Review MEDIUM-7 | Protocol 5: builds from before these fixes (and upstream) can't join this one by mistake | |

### First two-headset session (2026-12-14, a2_quarantine_entrance, ~25 min, LAN)

What the players saw, and what both debug logs show:

| Observed | Log evidence | Status |
|---|---|---|
| **Go to them** didn't work for the guest | The command arrived each time, but while SteamVR's dashboard had the game paused (the launcher is pressed from the dashboard). All 12 spots beside the target traced as blocked, and the player didn't move. The host's **Bring here** (guest in game, not paused) and the teleport after **I'm stuck** both worked | **Fixed (untested in VR):** the teleport waits for the next think, which runs only once the game is unpaused. The debug log now writes where the player was, where they were put, and where they ended up |
| Crates floated on the guest | Objects the host moved are put where they rest over there (`pr`, and the host's audit `pa` every few seconds). They were placed with zero velocity: physics left them asleep, in mid-air where the guest's world had nothing under them | **Fixed (untested):** placed objects are woken with a tiny push so they fall onto what's really there; an object the audit keeps finding elsewhere is left alone after 3 tries. Audit moves are logged |
| Resin doesn't seem shared | Resin is a shared pickup: whoever takes it gets it, the other's copy is removed (8 resin `pg` each way, all matched). Working as designed | **Kept shared** (the user's choice, 2026-12-14) |
| Ammo unclear | Clips are shared like resin (`pg` matched both ways, including the ammo locker) | As designed |
| Batteries shareable | `us` + "quest copy ... put in front of us" | Works |
| Hacking puzzle unlocks sync | Station `io` replays | Works |
| Health stations work, separately per player | Both players' stations logged `OnStationOpenReady`/`OnHealingPlayerStart`; each world keeps its own vial | Works (H5 closed for now) |
| (not reported) Only 1 of 8 host shots sent a tracer | During the later shots the hand reported the multitool, so no gun was found | **Fixed (untested):** falls back to the nearest gun to either hand; logs what the hands hold if none |

Facts the session settled:
- The console log is `<HLA>\game\hlvr\console.log`, prefixed `MM/DD HH:MM:SS`, appended across launches.
- `item_pickup`, `item_released` and `player_stored_item_in_itemholder` carry `item` (class) **and**
  `item_name` (targetname); `player_removed_item_from_itemholder` has no `item_name` (the `item_pickup` in the
  same frame marks the item). `grabbity_glove_catch` has `item`, `hand_is_primary`, `vr_tip_attachment`.
- A battery put in a wrist pocket is marked 2, and taken out again marked 1: the C1 tracking works in VR.
- Auto LAN switched on at ping 0 ms; the guest followed the host.
- The HP Reverb controllers make the game print "Unknown controller type name 'hpmotioncontroller'" every frame:
  harmless, but it's most of the log's size.
- Opening SteamVR's dashboard pauses the game for that player only.

### Second two-headset session (2026-12-14, a2_quarantine_entrance to a2_pistol, ~20 min, LAN)

**Go to them** worked this time (the dashboard fix held).

| Observed | Log evidence | Status |
|---|---|---|
| Item sync lost after the host died and reloaded | The host's launcher pushed its reloaded world to the guest, but the guest's launcher drops a save it didn't ask for: the guest stayed in the old world for 3 minutes, until a resync | **Fixed (untested):** a guest takes the host's save unasked too (not during a level change) |
| (same) Messages lost generally | The guest's game threw away 378 batches of world messages: the launcher packed up to 900 characters into one console command; the console drops over ~512 ("Command too long") and cuts at 64 words ("overflows the argument buffer") | **Fixed (untested):** at most 480 characters and 60 words per command |
| Resin pickup not synced | Resin the guest picked up far from the host was "MISSING" on the host: things the level makes after it loads are only stamped once a player comes near them | **Fixed (untested):** an unknown ref stamps whatever is unstamped at its spot, then looks again |
| The health station's bug canister (`item_hlvr_health_station_vial`, named `catch_health_charger` in a2_pistol) floated for the host and couldn't be grabbed, after the guest used theirs | The host had carried and put down their canister; the guest picking up theirs moved the host's up in front of the host ("quest copy") | **Fixed (untested):** canisters are never moved (each world keeps its own for its own station), nor any quest item you've had in hand; a moved copy is woken so it doesn't hang |
| Guest walked past a held-shut loading zone and fell out of the level; **Go to them** put them back but they kept falling | Six teleports each reported done, then the guest was back on the falling path | **Fixed (untested):** a player more than 600 units below their last ground and still dropping fast is put back where they stood. Every teleport is checked 0.2 s later; if it didn't hold, the engine's `point_teleport` is used, up to 3 tries |
| Glowing blue eyes on one avatar | Nothing in the logs (the flashlight was never on) | Needs where/when |
| Saved logs are huge | HP Reverb controllers: "[VR] Unknown controller type name" several times a frame | **Save logs** leaves those lines out |
| (found in the logs) Each gun's hand-pose helper sends a use to the other game every time it's held | 35 `io` messages for `prop_handpose 'Conform Helper'` (a child of the gun in hand) that could never match | **Fixed (untested):** nothing on a player's own gun or hands is sent |
| (found in the logs) "Bad key for entity amp_target_2 ... spawnflags" on every level | The avatar's enemy target was given its flag as a number, which the engine never took | Key removed (same behavior as before, no warning) |
| Guest installed a reflex sight on the pistol; the host's avatar of them showed a plain gun | `player_upgraded_weapon` fired; the sight is a child entity `reflex_sights` with `vr_alyxgun_attach_shroud.vmdl` | **Built (untested):** each player sends which upgrade models are on the gun in their hand and where (`gu`); avatars show them on the pistol and shotgun |
| (found in the logs) Other misses | Moving objects and enemies that exist in only one world (crate contents, enemies from spawners): `p`/`pr`/`np` misses | Expected with separate worlds; not changed |



| Phase | What changed |
|---|---|
| 9 | **Games on your network** list in the Join box (`src/Launcher/Lan.cs`). A host with "Show on my network" ticked (on by default) broadcasts its name, level, player count, password flag, port and join code once a second on UDP 27421. Every launcher listens. Click fills in the address, double-click joins. The join code is shared with the local network only (broadcasts don't cross routers or VPNs), and the password still applies. Checked on this PC: announcements are heard, junk and malformed packets are dropped, a host heard on several adapters is listed once. Not yet checked between two PCs, or with Windows Firewall's first-run prompt. |
| 10 | Buttons under the player list: **Go to them**, **Bring here** (host), **I'm stuck** (guest), **Save now**. In the Game box: **Bring everyone here** and **Restart checkpoint** (host, asks first). They run the same code as `/tp`, `/stuck` and `/checkpoint`, so the host still decides every teleport. The "let anyone teleport anyone" host option wasn't needed: any player can now use **Go to them**, including a host trapped behind a door. |
| 0, 8 (launcher part) | **LAN: Auto/On/Off** button and **Debug log** checkbox in the Game box (`amp_cfg lan`, `-ampdebug -condebug`), and **Save logs**, which copies the game's `console.log` and the launcher's log to a dated folder on the desktop. Not yet checked: where the game actually writes `console.log` (the launcher looks in likely places, then searches the game folder). |
| (fork) | Setup no longer offers NoVR, the launcher has no NoVR/Windowed checkbox and always starts in VR, the version shows as `0.6.2-vr`, and the updater checks pandyssia/AlyxMP's releases. |
| Review HIGH-5 | A guest's streamed updates (objects moving, wheels turning) and one-off events (pickups, triggers, kills) have separate allowances on the host: a pile of boxes knocked over can't crowd out a pickup or get the guest disconnected. The host decides LAN mode and tells its guests (`Msg.Lan`); a guest on Auto follows it. |

The rest of the December 2026 code review ([docs/agent/REVIEW_2026-12.md](agent/REVIEW_2026-12.md)) is still open: health station vial
insertion (HIGH-6), backpack clip refs (MEDIUM-1), props left frozen after a reload (MEDIUM-2), quest copies moving
items too often (MEDIUM-3), world events lost during a guest's load (MEDIUM-4), lift buttons (MEDIUM-5),
`settleAnim`'s assumptions (MEDIUM-8), and the low ones.

Still to do:
- Phase 0: the launcher's `/why` command, the latency round trip, and the per-frame cost (phase 15.1).
- Phase 2: driving pickups for items that never pass through a hand (backpack events), and checking the
  quest-copy behavior in play.
- Gun upgrades on avatars: send which upgrades a player's gun has and add the matching parts to their avatar's
  gun (`GUNS.spawn` already adds child models). Needs the gun log first. See VR_FACTS.md "Upgrades and
  resources".
- Keeping each player's own ammo, resin and upgrades when a guest loads the host's save (phase 5): the game
  has console commands to set them (VR_FACTS.md), but reading them and whether the commands need `sv_cheats`
  are unknown.

## 4. Order of work

The work is grouped into four stages. Finish a stage, play through a chapter or two with it, then start the next.

Progress: **built** = written, passes the tests, not yet played in VR. **next** = what to pick up after the
first logged play session.

**Stage 1: usable on LAN (all small)**

| Order | Work | Fixes | Effort | Progress |
|---|---|---|---|---|
| 1 | Phase 10: launcher buttons (go to, bring, sync, checkpoint) | Trapped players can get out today | S | built |
| 2 | Phase 0: debug log, the latency measurement (phase 8) and the per-frame cost (phase 15.1) | (finding the causes) | S | debug log built; measurements to do |
| 3 | Phase 1: VR-aware held/pocket check, never touch held items | Lost pockets, items taken from hands | S-M | built |
| 4 | Phase 9: LAN game list | No typing addresses | S | built |
| 5 | Phase 8: LAN mode timing | Smoother players, objects and enemies | S-M | built (automatic from the ping) |
| 6 | Phase 3.3: hook later triggers | Missed sequences | S | built |

**Stage 2: the reported problems, and dying without loading a save**

| Order | Work | Fixes | Effort | Progress |
|---|---|---|---|---|
| 7 | Phase 2: event-driven pickups, VR quest-item copies | Duplication, missing batteries/vials | M | mostly built |
| 8 | Phase 11.1: downed and revive | Most save loads, lost inventory on death, save hitches | L | next |
| 9 | Phase 3.1-3.2: group triggers | Trapping at sequences | M-L | first part built (C3: a remote trigger waits until you're in it; remote door closes never replayed; C3b: cranks settle before locking) |
| 10 | Phase 4: health stations, VR interactions audit | Station host-only | M | needs a debug log from a session |

**Stage 3: getting through every chapter**

| Order | Work | Fixes | Effort |
|---|---|---|---|
| 11 | Phase 12.3: elevators and moving platforms | Floating or jittering avatars on lifts | M |
| 12 | Phase 12.1-12.2: Jeff, barnacles | Two chapters' worth of broken mechanics | M |
| 13 | Phase 12.4-12.7: grenades, hacking, cutscenes, intro | Smaller story and combat gaps | M |
| 14 | Phase 5: keep guest inventory on join and resync | What's left of H3 after revive | M-L |
| 15 | Phase 14.1-14.3: co-op saves, host crash recovery, problem reports | Smoother sessions | S-M |

**Stage 4: feel and presence**

| Order | Work | Fixes | Effort |
|---|---|---|---|
| 16 | Phase 13.1 + 13.4: pings, telling avatars apart | Coordination | S |
| 17 | Phase 3.4 + 6: wrist menu, hands, VR tracers, teleport snapping | In-headset controls, presence | M-L |
| 18 | Phase 11.2-11.5: difficulty, loot rules, upgrade stations, handing items over | Balance for two players | S-M each |
| 19 | Phase 13.2-13.6, 14.4-14.5, 15.2-15.3 | Gestures, climbing, spectating, voice, settings, performance | S-M each |

Stage 1 makes the mod usable on LAN right away: you can get unstuck from the desktop, pockets stop
breaking, joining needs no typing and everything feels more responsive. Stage 2 fixes the problems you
reported. Downed and revive is there because it removes most save loads, and save loads cause a large share of
the other problems. Stages 3 and 4 are about getting through the whole campaign and making it feel like
co-op.

## 5. Limits that stay

- Every player still runs their own copy of the game. Physics chain reactions, ragdolls and scripted enemy
  behavior will still drift, and the audits and resyncs only correct the drift afterwards.
- Changes can't be tested here: every fix needs a two-headset LAN session to confirm.
