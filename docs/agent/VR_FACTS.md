# VR facts, known bugs and HL:Alyx game events (for agents)

Upstream AlyxMP was developed mainly for NoVR (mouse and keyboard). This fork's user plays **both players in VR
on LAN, with no NoVR**. Line numbers below refer to upstream v0.6.2 unless a symbol is named; grep the symbol. Treat every NoVR-dependent path below as dead code in that setup. Plan and priorities:
`docs/VR_IMPROVEMENT_PLAN.md`.

## Telling VR and NoVR apart in code
- Lua: `IS_VR = not GlobalSys:CommandLineCheck("-novr")` (main.lua:81), exposed as `A.isVR`.
- Launcher: `GameLink.IsVR`, from the mod's `hello` reply. A remote player's `PlayerState` flag bit 1 means VR.
- VR API used: `p:GetHMDAvatar()`, `hmd:GetVRHand(0|1)`, `p:GetHMDAnchor()` (moved along with the player on
  teleport), `hmd:GetOrigin()/GetAngles()` for head pose.

## NoVR-only dependencies (silently broken in VR)
| Symbol | Where | Why it fails in VR |
|---|---|---|
| ~~`held(e)` reads `picked_up` attribute~~ | world.lua `held` | **Fixed (C1/C2):** now also checks the `amp_held` attribute (1 = hand, 2 = wrist pocket; set from VR item events, see "VR: what the local player holds" at the end of world.lua) and whether the item is parented to the player, the HMD or a hand |
| `AMP_OnUseExtra` (`us` messages) | world.lua `AMP_OnUseExtra`; hook line ModFiles.cs | It lives in NoVR's `useextra.lua`, which only runs with NoVR. Still true for everything except quest items (below) |
| ~~Quest-item copies~~ | world.lua `markHeld`, `runUses` | **Fixed (fork):** a VR grab of a quest item sends `us` once; the receiver puts its copy in front of the player (not if held, parented, or a journal replay) |
| ~~`W.OnPickup` via `physgun_pickup`~~ | main.lua:1825, world.lua `W.OnPickup` | **Not NoVR-only after all:** AlyxLib relies on it firing in VR (with `entindex`) in the same frame as `item_pickup`. The held fix now uses it to name the exact entity. Unconfirmed: whether `W.OnPickup`'s own ownership claim then runs in VR too (check the debug log). |
| Shot tracer (`W.LocalShot`) | main.lua:1314 `not IS_VR` | Skipped in VR |
| `animCompleted`, `NOVR_DONE`, `NOVR_POSITION` | world.lua:871-1015 | Return early in VR, which is fine: the VR game fires `Position` itself |
| Settings menu, HUD, chat overlay (Y), crosshair hint, `MenuKeys` | main.lua, launcher | NoVR-only UI; **a VR player has no in-headset UI for chat or commands** |

## Confirmed bugs (from reading the code; not reproduced in a debugger)
Bugs 1-4 and 9 are **fixed in the Lua and pass the fake-engine tests, but haven't been confirmed in VR yet.**
- 1-2: the `item` field being the class name is confirmed by AlyxLib. The fix names the item the way AlyxLib
  does: a grab is `physgun_pickup`'s entity from the same frame, and a pocketed item is the one just let go
  of. When those don't fire, it falls back to the nearest item of that class within 72 units of a hand (140 for
  pockets). Check in a real session that the debug log shows these firing as expected.
- 3: a remote `trigger_once` is held in `W.pendingTg` until the local player is inside its volume (16 units of
  slack; 40 of its middle when it has no volume), then fired. A first version used 160 units of its middle,
  which the map data showed still shut doors in the player's face: door-closing triggers sit 60-95 units past
  the door. A remote close of any door class (`OnClose`/`OnFullyClosed`) is never replayed. Catch-up journal
  replays are still applied immediately.
- 3b: a wheel or crank finished by another player is settled where theirs ended before its completion outputs
  (which often lock it) run: `settleAnim`. See bug 9.
- 4: `hookTriggers()` runs at load and every 5 s.
- 3 (review CRITICAL-1, map data): `trigger_multiple` and `trigger_look` are no longer shared. In the campaign
  their outputs do things to `!activator`: reviver power-unit triggers (13) parent it to the socket, lift triggers
  `SetAnchorParent` it to the lift, the zombie-clip triggers teleport `!player` with a fade, and a5_vault's
  `corridor2_looktrigger` closes and locks `upsidedownroom_exitdoor`. Replayed with the local player as activator,
  wherever they were, they did all that to the other player. A `trigger_once` set off by an object (`tg ref o`)
  and catch-up replays fire with no activator. Ambush-only `trigger_once` (342, `trigger_rules.lua`) fire at once.
  Unconfirmed in the engine: that `FireOutput` with a nil activator skips `!activator` targets rather than erroring.
- 1-2 (review HIGH-1/2): held marks are swept (hand: away from the hands; pocket: far and moving), and pocketing
  a shared item sends `pg` once. Unknown: where the game keeps an item in a wrist pocket (attached to the wrist,
  or parked somewhere): the debug log's "isn't with us any more" lines will show whether pocket marks get cleared
  wrongly.

- 7: partly fixed. An item the VR events say we grabbed is tracked (`trackTaken`) and reported when it goes,
  wherever it was. Items that never pass through a hand still use the old guess.

**Debug log:** the launcher's **Debug log** checkbox launches with `-ampdebug -condebug`; **Save logs** collects
the console log. In a running game, `amp_cfg debug 1` also turns it on. It prints `[AMPDBG]` lines: every world message sent (`out ...`) and
received (`in <from> <kind> ... -> <class 'name' HELD|free at <dist>> | MISSING`), every VR item event with all
its fields, held marks, and held-back triggers.

1. **Items in a hand or wrist pocket get deleted.** The `pg` handler (world.lua:1849-1855) kills the item
   unless `held(e)`, which is always false in VR. This is the likely cause of the user's wrist pockets
   disappearing for good: the pocket points at a deleted entity, and that state is saved into the host's saves,
   which spread to every player.
2. **Held or pocketed items can be moved or frozen** by `onPropMsg` (world.lua:583-608) and `onPropAudit`
   (world.lua:1701-1713). Only parented items are excluded (`propClass`, world.lua:391-394).
3. **Remote trigger replay traps players.** `onTrigger` (world.lua:1017-1026) fires a trigger's outputs with the
   local player as activator wherever they are, then kills a `trigger_once`. A door that closes behind the
   player who set it off closes for the other player too, on the wrong side. Reported by the user.
4. **Triggers created after load are never hooked.** `trigger_once` is only hooked in `hookAll`, and `hookSome`
   only goes through `IO_HOOKS` classes.
5. **Health stations aren't synced.** No station class is in `IO_HOOKS`. The user reports stations only work
   for the host. The exact mechanism is unproven; the leading suspect is bug 6.
6. **Guest death, join and resync load the host's save**, so the guest takes on the host's whole player state:
   health, ammo, resin, upgrades, pockets, backpack (Session.cs:942-968, 1035-1042).
7. **Pickups are detected by guessing from what disappeared nearby** (`scanItems`, world.lua:613-630). It misses
   long glove pulls and pocketed items, and counts items that disappear for other reasons as picked up.
   Duplicates look random as a result.
8. **The host's game saves itself every time a guest joins, dies or resyncs**, which causes a hitch.
9. **A crank finished by another player locks yours with its door shut** (reported by the user: a roller door).
   The crank (`prop_animinteractable`, `hand_crank_wheel.vmdl`) drives the door through its `Position` output,
   returns to 0 when let go (`returntocompletion`), and `OnCompletionA` disables it through a relay. The replayed
   completion disabled the other player's copy after it had sprung back and lowered the door. Fixed (3b), not
   confirmed in VR.

Scripted moments of these kinds across the whole campaign (from the map data): `docs/agent/SCRIPTED_MOMENTS.md`.

## HL:Alyx VR game events (from `hlvr/pak01_dir.vpk:resource/game.gameevents`)
Listen with `ListenToGameEvent(name, fn, nil)`. The mod's own `listen()` wrapper is at main.lua:1789.
Events the mod uses today: `entity_killed`, `player_hurt`, `change_level_activated`, `weapon_switch`,
`player_shoot_weapon`, `player_shoot`, `break_prop`, `break_breakable`, `physgun_pickup` (NoVR, and per AlyxLib
also VR hand grabs).

Unused events relevant to the plan, with their fields:
| Event | Fields |
|---|---|
| `item_pickup` | userid, item (class), item_name, wasparentedto, vr_tip_attachment, otherhand_vr_tip_attachment, controller_type |
| `item_released` | userid, item, item_name, vr_tip_attachment |
| `item_attachment` | userid, item |
| `grabbity_glove_pull` | userid, item, item_name, **entindex**, hand_is_primary, vr_tip_attachment, wasparentedto |
| `grabbity_glove_catch` | userid, **entindex**, item, hand_is_primary, vr_tip_attachment |
| `player_stored_item_in_itemholder` | userid, item, item_name (wrist pocket) |
| `player_removed_item_from_itemholder` | userid, item, vr_tip_attachment |
| `player_drop_ammo_in_backpack` | userid, ammotype |
| `player_drop_resin_in_backpack` | userid |
| `player_retrieved_backpack_clip` | userid |
| `player_health_pen_used`, `player_armed_grenade` | userid |
| `player_using_healthstation` | userid |
| `health_station_open` | (none) |
| `player_teleport_finish` | userid, positionX/Y/Z, map_name |
| `player_gestured` | userid, item |
| `player_covered_mouth`, `close_to_blindzombie` | userid (Jeff chapter) |
| `player_grabbed_by_barnacle` / `player_released_by_barnacle` | userid |
| `player_grabbed_ladder`, `player_continuous_mantle_finish`, `player_continuous_jump_finish` | userid |
| `player_looking_at_wristhud` | userid (possible trigger for a VR wrist menu) |
| `primary_hand_changed` | is_primary_left |
| `movement_hand_changed`, `single_controller_mode_changed` | (not printed; extract the file to check) |
| `save_game_loaded` | sub_directory |
| `game_saved` | (none) |

Notes:
- Only the glove events carry `entindex`. For the others, find the entity of class `item` (and `item_name`, if
  set) nearest the VR hand.
- The full list has about 140 events; extract the file (below) to see all of them.
- Other event files: `core/pak01_dir.vpk:resource/core.gameevents` (engine events).

## Upgrades and resources (from `hlvr/bin/win64/server.dll` strings, December 2026)
Console commands, with their help text:
- `hlvr_setresources <pistol ammo> <rapid fire ammo> <shotgun ammo> <crafting currency>` (sets ammo and resin);
  `hlvr_addresources` (same, adds).
- `hlvr_energygun_grant_upgrade X`: 0 Laser Sight, 1 Reflex Sight, 2 Bullet Hopper, 3 Burst Fire.
- `hlvr_shotgun_grant_upgrade X`: 0 AutoLoader, 1 Grenade Launcher, 2 Laser Sight, 3 Quick Fire.
- `hlvr_rapidfire_grant_upgrade X`: 4 Reflex Sight, 5 Laser Sight, 6 Extended Magazine (0-3 marked UNUSED).
- `hlvr_give_flashlight`.
- **Unknown:** whether these need `sv_cheats 1` (Valve's usual for such commands; if so the mod can't use them
  without side effects), and how a script reads the current ammo, resin and upgrades (no getter found in the
  scripting API so far).

Upgrade models are separate from the gun's (`vr_alyxgun_attach_shroud`, `vr_alyxgun_hopper_addon`,
`vr_alyxgun_stock_addon`, `shotgun_laser_upgrade`, `shotgun_grenade_attach_upgrade`, `ipistol_holosight`,
`ipistol_laser_sight`...); the server has `upgrade_attach`/`upgrade_attachment` names. Whether they're child
entities of the gun in the hand is unconfirmed: `W.LogGun` logs it. Game event `player_upgraded_weapon`:
`weapon` (string), `num_upgrades` (short), a count, not which. Avatar guns (`GUNS.spawn`, main.lua) already
support extra part models.

A VR hand's `GetHandAttachment()` is the gun or tool in it. The pistol, shotgun and SMG models
(`vr_alyxgun`, `vr_shotgun`, `vr_ipistol`) all have a `muzzle` attachment.

## Learned from the first two-headset session (2026-12-14)

- Opening SteamVR's dashboard pauses the game for that player. Console commands still run while paused, but a
  teleport done then didn't take (every spot beside the target traced as blocked; the player stayed put). Do
  anything that moves the player or traces the world from a think, which runs only when unpaused.
- A physics object placed with `SetAbsOrigin` and zero velocity can stay asleep in mid-air: wake it
  (`ApplyAbsVelocityImpulse`) after placing it (`W.settle`).
- `GetHandAttachment` can report the multitool while the player is shooting the pistol: find guns near the hands
  too.
- `item_pickup`, `item_released`, `player_stored_item_in_itemholder` carry `item` and `item_name`;
  `player_removed_item_from_itemholder` carries only `item`. Full results: plan, "First two-headset session".
- The game console drops a command over ~512 characters and cuts one past 64 words: the launcher's `amp_w`
  batches stay under 480 characters and 60 words (`Session.MaxConsoleChars/MaxConsoleWords`).
- Moving a player who is falling out of the level with `SetOrigin` (and the HMD anchor) doesn't hold: they were
  back on the falling path next frame. `A.MovePlayer` checks and falls back to `point_teleport`, unconfirmed.
- Things a level makes after loading are stamped only when someone comes near: `resolve` stamps what's at a ref's
  spot before giving up.

## Verified against outside sources (December 2026)

**Valve's HL:Alyx Scripting API page**
(developer.valvesoftware.com/wiki/Half-Life:_Alyx_Workshop_Tools/Scripting_API) lists every engine call the
fixes use, with these signatures:
- `GetBoundingMins()`/`GetBoundingMaxs()`: "centered on object", i.e. relative; add the origin, as `nearTrigger`
  and the zone code do.
- `GetMoveParent()`, `GetChildren()`, `GetCenter()` (absolute)
- `SetParent(handle, attachmentName)`
- `Attribute_Get/SetIntValue`
- `FireOutput(outputName, activator, caller, args, delay)`
- `RedirectOutput(output, functionName, entity)`
- `Entities:FindAllByClassname`, `FindAllByClassnameWithin`, `FindByClassnameNearest(class, origin, radius)`,
  `FindAllInSphere`, `GetLocalPlayer`
- `ListenToGameEvent(name, fn, context)`, which the page notes takes event names from `core.gameevents`; `hlvr`
  events like `item_pickup` are from `game.gameevents` and are used the same way by AlyxLib
- `StopListeningToGameEvent`, `EntIndexToHScript`, `DoEntFireByInstanceHandle(target, action, value, delay,
  activator, caller)`, `GlobalSys:CommandLineCheck`, `Convars:RegisterCommand(name, fn, help, flags)`
- `GetHMDAvatar()`, `GetHMDAnchor()`, `CPropHMDAvatar:GetVRHand(0|1)`, `CPropVRHand:GetHandID()`,
  `GetLiteralHandType()` and `GetHandAttachment()` (the attached weapon or tool, not a grabbed item)

The page has **no method that returns a held or pocketed item**, and doesn't state the Lua version. The wiki
refuses automated fetches (403); read it with the built-in browser.

**AlyxLib** (github.com/FrostSource/alyxlib, the main community VR scripting library) settles the item events:
- `data.item` is the **class name**.
- Hand from `vr_tip_attachment`: 1 = primary, 2 = secondary.
- `item_pickup`: the entity is taken from `physgun_pickup`'s `entindex` in the same frame, falling back to the
  nearest match to the palm. Their docs: pickup/release are "typically accurate, but may have to be estimated
  or not fire at all in some cases".
- `player_stored_item_in_itemholder`: the item is the last one let go of. `player_removed_item_from_itemholder`
  is inferred from what a hand then holds.
- The wrist pocket holder is entity class `hlvr_hand_item_holder`, a child of the hand (or of the HMD avatar in
  one-handed mode). AlyxLib parents its own wrist props to the glove `hlvr_prop_renderable_glove` at attachment
  `item_holder_l`/`item_holder_r`.
- Hand indexes: `GetVRHand(0)` = left, `GetVRHand(1)` = right. Primary hand: convar `hlvr_left_hand_primary`.
- `player_drop_ammo_in_backpack.ammotype`: "Pistol" | "SMG1" | "Buckshot" | "AlyxGun"; some builds may spell it
  `ammoType`.
- Not covered by AlyxLib: whether the engine parents a held or pocketed item, and `grabbity_glove_catch` (its
  `entindex` comes from `game.gameevents`).

**`-condebug`** writes the console to `console.log` according to Valve's general launch-options page. No
Alyx-specific confirmation was found, and the log's location hasn't been checked.

## Reading game files
`devtools/vpkgrep.py` (in this repo; `tools/` is gitignored upstream) reads VPK v2 directories with no
dependencies:
```
python -I devtools/vpkgrep.py "<HLA>/game/hlvr/pak01_dir.vpk" list gameevents
python -I devtools/vpkgrep.py "<HLA>/game/hlvr/pak01_dir.vpk" get resource/game.gameevents <outfile>
```
Most map and model files are compiled (`*_c`). Text resources (`.gameevents`, `.txt` scripts, `.cfg`) extract as
plain text. Use this to check entity classes, outputs and event fields instead of guessing.

**Map entities** (what a door, button or crank is actually wired to): `devtools/ents.py` reads a map's compiled
entity lumps straight from `<HLA>/game/hlvr/maps/<map>.vpk` (single-file VPKs) and prints every entity's class,
name, origin, keyvalues and outputs:
```
python -I devtools/ents.py "<HLA>/game/hlvr/maps/a1_intro_world_2.vpk" locker
```
- Format: `maps/<map>/entities/*.vents_c` (one `default_ents` plus one lump per spawn template) is a resource whose
  DATA block is binary KV3 v1 (`01 33 56 4B`, LZ4). Its root has `m_entityKeyValues[]`, each with
  `m_keyValuesData` (a blob of MurmurHash2-keyed values, seed 0x31415926; names in `KNOWN_KEYS`, others print as
  `#hash`) and `m_connections` (`m_outputName`, `m_targetName`, `m_inputName`, `m_overrideParam`, `m_flDelay`,
  `m_nTimesToFire`).
- Names print with the compiler's `[PR#]` prefab marker, in connections too. What the runtime name looks like
  (with or without it) hasn't been checked: compare with `ent_find` or the debug log before matching names in Lua.
- Brush volumes (triggers, clips) are models (`maps\<map>\entities\*.vmdl`): their size isn't in the keyvalues.
- `devtools/scan_scripted.py <maps folder>` lists the moments that can shut out a second player; its output is
  `docs/agent/SCRIPTED_MOMENTS.md`. All maps take a few minutes.
- `func_physical_button` (Russell's lab) has its map connections on `OnIn`, not `OnPressed`. The mod hooks
  `OnPressed` and replays `Press`; whether the button also fires `OnPressed` is unconfirmed (check the debug log).

## NoVR reference
NoVR's script handling of uses and pickups: `https://raw.githubusercontent.com/HLANoVR/HLA-NoVR/main/game/hlvr/scripts/vscripts/useextra.lua`
(~75 KB). Useful for VR because it lists the classes, models and named entities behind the game's story
interactions. Examples: `item_health_station_charger`, `item_healthcharger_internals`, `item_healthcharger`
(charges attribute), `item_hlvr_health_station_vial` (`bDrain` graph parameter), and `WristPockets_*` helpers.
