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
| ~~Shot tracer (`W.LocalShot`)~~ | main.lua `localShot` | **Fixed (fork):** traced from the gun's `muzzle` attachment; the gun nearest the hands if the hand reports the multitool |
| `animCompleted`, `NOVR_DONE`, `NOVR_POSITION` | world.lua:871-1015 | Return early in VR, which is fine: the VR game fires `Position` itself |
| Settings menu, HUD, chat overlay (Y), crosshair hint, `MenuKeys` | main.lua, launcher | NoVR-only UI. **fork:** the launcher's buttons cover the commands (reached through SteamVR's desktop view); no in-headset menu yet |

## Bugs found by reading the code, and their status
**Fixed** = built and passing the fake-engine tests; **seen** = confirmed in a two-headset session. Upstream line
numbers; grep the symbol.

1. **Items in a hand or wrist pocket got deleted** (the user's lost pockets). The `pg` handler killed the item
   unless `held(e)`, always false in VR; the pocket then pointed at a deleted entity, and the host's saves spread
   that to everyone. **Fixed; tracking seen** (a pocketed battery marked 2, taken out marked 1). The item is
   named as AlyxLib does: a grab is `physgun_pickup`'s entity from the same frame, a pocketed item the one just
   let go of, else the nearest of the class within 72 units of a hand (140 for pockets). Stale marks are swept
   (review HIGH-1), and pocketing a shared item sends `pg` once (HIGH-2). Unknown: where the game keeps a pocketed
   item (the "isn't with us any more" log lines show whether pocket marks get cleared wrongly).
2. **Held or pocketed items could be moved or frozen** by `onPropMsg` and `onPropAudit`. **Fixed** with 1.
3. **Remote trigger replay trapped players.** `onTrigger` fired a trigger's outputs with the local player as
   activator wherever they were, then killed a `trigger_once`. **Fixed:**
   - a remote `trigger_once` waits in `W.pendingTg` until the local player is inside its volume (16 units of
     slack; 40 of its middle without a volume). A first version used 160 units, which still shut doors in the
     player's face: door-closing triggers sit 60-95 units past the door.
   - a remote close of any door class (`OnClose`/`OnFullyClosed`) is never replayed.
   - `trigger_multiple` and `trigger_look` aren't shared (review CRITICAL-1): reviver power-unit triggers parent
     `!activator` to the socket, lift triggers `SetAnchorParent` it, zombie-clip triggers teleport `!player`, and
     a5_vault's `corridor2_looktrigger` locks `upsidedownroom_exitdoor`.
   - a `trigger_once` set off by an object (`tg ref o`) and catch-up replays fire with no activator; the 342
     ambush-only triggers (`trigger_rules.lua`) fire at once.
   - Unconfirmed in the engine: that `FireOutput` with a nil activator skips `!activator` targets.
4. **Triggers created after load were never hooked.** **Fixed:** `hookTriggers()` at load and every 5 s.
5. **Health stations aren't synced.** **Seen working without it:** each world keeps its own station and
   canister. The second session's floating canister was the quest copy moving it: canisters are never moved now.
6. **Guest death, join and resync load the host's save**, so the guest takes on the host's player state:
   health, ammo, resin, upgrades, pockets, backpack. **Kept, by the user's choice**
   (plan phase 5); revive (11.1) would make loads rarer.
7. **Pickups were detected by guessing from what disappeared nearby** (`scanItems`). **Partly fixed:** an item
   the VR events say we grabbed is tracked (`trackTaken`) and reported when it goes; an unknown ref stamps what's
   unstamped at its spot and looks again (`resolve`). Items that never pass through a hand still use the guess.
8. **The host's game saves itself every time a guest joins, dies or resyncs** (a hitch). **Open.**
9. **A crank finished by another player locked yours with its door shut** (the user's roller door). The crank
   (`prop_animinteractable`, `hand_crank_wheel.vmdl`) drives the door through `Position`, returns to 0 when let go
   (`returntocompletion`), and `OnCompletionA` disables it through a relay. **Fixed** (`settleAnim`: ours is set to
   where theirs ended before the completion outputs run).

10. **A vent cover or window opened by one player was shut or stuck for the other** (the user's report, 2026-12-15). An
   object another player moves is frozen here while it follows, then `EnableMotion` gives it back to physics; one the
   *level* froze with `DisableMotion` must stay frozen (Lua has no way to read that state). **Fixed** for the panels
   in `HK.PANELS` and Russell's window (`HK.SHUT_BEHIND`); see SCRIPTED_MOMENTS.md. Needs confirming in VR.

11. **A padlock shot off unlocked the door for the shooter only** (found in the map data, 2026-12-15). Nine doors are
   unlocked by the padlock's `OnTakeDamage`, which wasn't shared, while the padlock breaking was. **Fixed**, with
   the other single things of that kind (`HK.LOOSE`) and the shared ones that shut a way in (`HK.KEEP_OPEN`); see
   BLOCKERS.md. Needs confirming in VR.

Scripted moments of these kinds across the campaign: `docs/agent/SCRIPTED_MOMENTS.md`.

**Debug log:** the launcher's **Debug log** checkbox launches with `-ampdebug -condebug`; **Save logs** collects
the console log. In a running game, `amp_cfg debug 1` also turns it on. It prints `[AMPDBG]` lines: every world
message sent (`out ...`) and received (`in <from> <kind> ... -> <class 'name' HELD|free at <dist>> | MISSING`),
every VR item event with all its fields, held marks, held-back triggers, quest copies, teleports, falls, station
events and the gun in hand.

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
| `player_health_pen_used`, `player_armed_grenade` | userid (the armed event sits by the pin grenades' `ArmGrenade` in server.dll; unconfirmed for xen ones) |
| `player_using_healthstation` | userid |
| `health_station_open` | (none) |
| `player_teleport_finish` | userid, positionX/Y/Z, map_name |
| `player_gestured` | userid, item |
| `player_covered_mouth`, `close_to_blindzombie` | userid (Jeff chapter) |
| `player_grabbed_by_barnacle` / `player_released_by_barnacle` | userid (not which barnacle; `npc_barnacle` has a `LetGo` input in server.dll) |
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
Not used: the user chose to have guests take the host's whole player state on loads (plan, phase 5). Kept for
reference.
Console commands, with their help text:
- `hlvr_setresources <pistol ammo> <rapid fire ammo> <shotgun ammo> <crafting currency>` (sets ammo and resin);
  `hlvr_addresources` (same, adds).
- `hlvr_energygun_grant_upgrade X`: 0 Laser Sight, 1 Reflex Sight, 2 Bullet Hopper, 3 Burst Fire.
- `hlvr_shotgun_grant_upgrade X`: 0 AutoLoader, 1 Grenade Launcher, 2 Laser Sight, 3 Quick Fire.
- `hlvr_rapidfire_grant_upgrade X`: 4 Reflex Sight, 5 Laser Sight, 6 Extended Magazine (0-3 marked UNUSED).
- `hlvr_give_flashlight`.
- **Cheats: unconfirmed, probably not needed.** No source says either way (Valve's command list refused
  fetches). AlyxLib, a library for ordinary addons, calls `hlvr_addresources` and `hlvr_setresources` through
  `SendToServerConsole` (player/core.lua, v4.3.0), and a community guide that marks cheat-only commands doesn't mark
  any `hlvr_` one. `hlvr_setresources` takes **rounds**, not clips (AlyxLib passes pistol clips x10, SMG x30).
  Whether `sv_cheats` costs achievements: community posts disagree. Check in game: `find hlvr_` shows the flags.
- **Resin can be read:** `player:GatherCriteria(t)` fills `t.current_crafting_currency` (AlyxLib's `GetResin`).
  Other criteria keys (ammo?) are unknown: dump the table once to see.
- **Upgrades can be read** from the gun entity's children (AlyxLib `GetPistolUpgrades`/`GetShotgunUpgrades`):
  pistol `reflex_sights` (reflex sight), `hlvr_upgrade_hopper` (hopper), a child named
  `hlvr_weapon_upgrade_burst_fire` (burst fire), model `vr_alyxgun_attach_base` (laser sight); shotgun a child named
  `shotgun_autoloader`, model `shotgun_grenade_attach_upgrade` (grenade launcher), a child named
  `shotgun_lasersight`. Quick Fire can't be detected. Ammo has no reliable read (AlyxLib only counts events).

**Upgrades on the gun in a VR hand are child entities** with models of their own (second session: a reflex
sight is `reflex_sights` with `vr_alyxgun/vr_alyxgun_attach_shroud.vmdl`; the gun also carries `prop_handpose`,
the clip, the slide, a bullet and `vr_alyxgun_upgrade_decor`). The game files have the pistol's (`attach_shroud`,
`attach_base`, `attach_zap`, `hopper_addon`, `hopper_pips`, `stock_addon`, `upgrade_decor`) and the shotgun's
(`shotgun_grenade_attach_upgrade`, `shotgun_hopper`, `shotgun_hopper_slide_part`, `hopper_shellrack`,
`shotgun_laser_upgrade`), each with an `_lhand` variant. Game event `player_upgraded_weapon`: `weapon` (class),
`num_upgrades` (a count, not which). **fork:** `gu` sends these to the avatar (ARCHITECTURE.md).

A VR hand's `GetHandAttachment()` is the gun or tool in it. The pistol, shotgun and SMG models
(`vr_alyxgun`, `vr_shotgun`, `vr_ipistol`) all have a `muzzle` attachment.

## Learned from the two-headset sessions (2026-12-14)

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
- `npc_bullseye`'s `spawnflags` given as a Lua number is rejected ("No conversion from float64 to uint", "Bad key
  ... spawnflags"): pass integer keyvalues as strings if they must apply.
- The gun's `prop_handpose` fires `OnHandPosed` whenever it's held: anything parented to a player's gun or hands
  is skipped by the output hooks (`W.onPlayersGear`).
- A guest's launcher used to drop a save the host pushed after reloading (died): it now takes it unasked.
- The rest of a session's game warnings (missing old weapon models and scripts, fog lights, captions) are the
  game's own, not the mod's.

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
- Names print with the compiler's `[PR#]` prefab marker, in connections too. In the game
  the names come without it (session logs: `=4075_portaloo_door@...`); a leading `@` stays.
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
