# VR facts and HL:Alyx game data (for agents)

What's different in VR, what the engine does, the game's VR events, and how to read the game's files. Upstream was
developed mainly for NoVR; this fork's user plays with **both players in VR, on LAN**. What was reported and where each
fix stands: [../VR_IMPROVEMENT_PLAN.md](../VR_IMPROVEMENT_PLAN.md). How the fixes work:
[ARCHITECTURE.md](ARCHITECTURE.md). The wider API: [GAME_REFERENCE.md](GAME_REFERENCE.md).

## VR and NoVR in code
- Lua: `IS_VR = not GlobalSys:CommandLineCheck("-novr")` (main.lua), exposed as `A.isVR`.
- Launcher: `GameLink.IsVR`, from the mod's `hello`. A remote player's `PlayerState` flag bit 1 means VR.
- VR API used: `p:GetHMDAvatar()`, `hmd:GetVRHand(0|1)` (0 left, 1 right), `p:GetHMDAnchor()` (moved along with the
  player on a teleport), `hmd:GetOrigin()/GetAngles()` for the head pose.

Still NoVR-only, so dead code in VR:

| Symbol | Why |
|---|---|
| `AMP_OnUseExtra` (the general `us` message) | Called from NoVR's `useextra.lua`. In VR only a quest item's grab sends `us` (`markHeld`) |
| `animCompleted`, `NOVR_DONE`, `NOVR_POSITION` | Return early in VR, which is right: the VR game fires `Position` itself |
| `screenText` and all it draws (`A.Note`, `amp_msg`, the HUD, settings menu, crosshair hint), `MenuKeys` | Screen text doesn't show in a headset, and the user wants no text in VR but the players' names |

## What goes wrong between two worlds
The patterns behind the bugs found so far. Check new work against them.
- **An output replayed with our player as `!activator`** acts on us wherever we are: reviver sockets `SetParent` it,
  lift triggers `SetAnchorParent` it, zombie-clip triggers teleport `!player`, a5_vault's `corridor2_looktrigger` locks
  `upsidedownroom_exitdoor`. Unconfirmed: that `FireOutput` with a nil activator skips `!activator` targets.
- **The level shutting something behind one player** looks like that player's doing, and shuts out the other. The
  triggers that do it sit only 60-95 units past the door, so "near the trigger" is too loose: it has to be inside it.
- **An object followed from another game is frozen here**, then given back to physics. One the *level* froze with
  `DisableMotion`, or that only friction holds up, falls when that happens. Lua can't read whether an object was
  frozen.
- **A crank** (`prop_animinteractable`, `hand_crank_wheel.vmdl`) drives its door through `Position`, returns to 0 when
  let go (`returntocompletion`), and is disabled by its completion through a relay. Replaying only the completion locks
  it with the door shut.
- **A `prop_animinteractable`'s numbers:** completion counts turns, 0 to `limitforward` (`SetCompletionValue`,
  `SetReturnToCompletionAmount`, `targetcompletionvalue*`); `Position` is 0 to 1 over that range (it feeds
  `func_movelinear.SetPosition`, and a `math_remap` from 0-1 behind a wheel of 25 turns); `GetCycle` is the fraction
  of the current turn (seen: completion 2.054, cycle 0.054). They only agree when `limitforward` is 1. `HK.WINDERS` measures what the wheel moves instead.
- **A save carries `RedirectOutput` connections and attributes, not the Lua functions they name.** A function defined only
  when its hook is made is missing in every world loaded from a save ("attempted to invoke unknown private or global script
  function" in console.log), and the saved mark keeps it from being made again. Define them when the script loads.
- **Most ambushes are a trigger and a `point_template`.** The trigger is often a `trigger_multiple` whose `ForceSpawn` has a
  limit of one ("x1" in `devtools/ents.py`), not a `trigger_once`.
- **`npc_proxy` is an NPC to `IsNPC()`** (health 0, a new one every few steps of the player), but not an enemy.
- **A trace from inside a trigger can start in, or land on, the player standing there:** pass `ignore`.
- **Things spawned from a template** (`ForceSpawn`, also at `OnMapSpawn`) aren't there yet when the load's hooks run.
- **An output in a class that isn't shared** can be what opens the way: a padlock's `OnTakeDamage` unlocks the door,
  while its breaking (shared) only removes it. Wiring that looks fine isn't enough: check what the mod really does with
  each object in the chain.
- **Replaying an object's outputs doesn't change the object:** a replayed `OnHackSuccess` left the other player's tripmine
  armed. Use its inputs too.
- **What VR deletes from a pocket breaks the pocket for good**, and the host's saves spread it. Never delete, move or
  restore a pocketed item.

Where the campaign has these: [SCRIPTED_MOMENTS.md](SCRIPTED_MOMENTS.md) and [BLOCKERS.md](BLOCKERS.md).

## Learned from the two-headset sessions (2026-12-14)
- Opening SteamVR's dashboard pauses the game for that player. Console commands still run, but a teleport done then
  didn't take (every spot beside the target traced as blocked). Move the player and trace the world from a think, which
  runs only when unpaused.
- Moving a player who is falling out of the level with `SetOrigin` (and the HMD anchor) doesn't hold: they're back on
  the falling path next frame.
- A physics object placed with `SetAbsOrigin` and zero velocity can stay asleep in mid-air: wake it
  (`ApplyAbsVelocityImpulse`, `W.settle`).
- `GetHandAttachment()` is the gun or tool in the hand, but can report the multitool while the player is shooting the
  pistol: look for guns near the hands too.
- The gun's `prop_handpose` fires `OnHandPosed` whenever it's held.
- The game console drops a command over ~512 characters and cuts one past 64 words.
- `npc_bullseye`'s `spawnflags` given as a Lua number is rejected ("No conversion from float64 to uint"): pass integer
  keyvalues as strings if they must apply.
- Names come without the compiler's `[PR#]` marker in the game (`=4075_portaloo_door@...`).
- The other warnings in a session's log (missing old weapon models and scripts, fog lights, captions) are the game's.

## Assumed, not confirmed
Check these against a session's log, or in the game, before building on them.
- The item events fire reliably, with the item near the hands (`HELD_FIND` 72, `POCKET_FIND` 140). The engine's "has been
  deleted while in the wrist pocket" line in console.log shows directly if pockets still break.
- What happens to an item in the hand across a save and load (stays, or drops).
- `FireOutput` on a *disabled* trigger still runs its connections, and redirected hooks run on `FireOutput` (echo
  suppression depends on it).
- Batteries and vials fitted into a combine console are parented, so quest copies leave them alone. (Confirmed: a power
  unit's battery is killed instead.)
- `GetCycle()` is the completion value for an interactable whose `limitforward` is 1 (sent as such), and for the two wheels
  still open in review MEDIUM-8.
- Tripmines: `DeactivateMine` and `PreventTripping` disarm one that nobody hacked; whether a save keeps that; `OnExplode`
  fires before the mine is gone; the sound event `Tripmine.Explode` (named in server.dll, not heard yet).
- `GetBoundingMins/Maxs` don't follow the entity's rotation.
- A shot's trace starts 4 units past the muzzle and ignores only the player: it could hit their own hand or gun.

## HL:Alyx VR game events
From `hlvr/pak01_dir.vpk:resource/game.gameevents`; every event's fields are in
GAME_REFERENCE.md, section 5; here is only what the fields don't say. Listen with
`ListenToGameEvent(name, fn, nil)`; the mod's own wrapper is `listen()` in main.lua.

| Events | Notes |
|---|---|
| `item_pickup`, `item_released`, `item_attachment` | `item` is the class name, `item_name` may be empty |
| `grabbity_glove_pull`, `grabbity_glove_catch` | These and `physgun_pickup` are the only ones here with an `entindex` |
| `player_stored_item_in_itemholder`, `player_removed_item_from_itemholder` | The wrist pockets; the second has no `item_name` |
| `player_drop_ammo_in_backpack`, `player_drop_resin_in_backpack`, `player_retrieved_backpack_clip` | `ammotype`: "Pistol", "SMG1", "Buckshot" or "AlyxGun"; some builds may spell it `ammoType` |
| `player_armed_grenade` | Sits by the pin grenades' `ArmGrenade` in server.dll; unconfirmed for Xen ones |
| `player_health_pen_used`, `player_using_healthstation`, `health_station_open` | Don't say which pen or station |
| `player_grabbed_by_barnacle`, `player_released_by_barnacle` | Don't say which barnacle; `npc_barnacle` has a `LetGo` input |
| `player_upgraded_weapon` | `num_upgrades` is a count, not which |
| `player_covered_mouth`, `close_to_blindzombie` | Jeff's chapter |
| `player_teleport_finish`, `player_gestured`, `player_grabbed_ladder`, `player_continuous_mantle_finish`, `player_looking_at_wristhud`, `primary_hand_changed` | Not used yet; the plan's open phases want them |

For an event without an `entindex`, find the entity of class `item` (and `item_name`, if set) nearest the VR hand.

**What AlyxLib settles about them** (github.com/FrostSource/alyxlib, the main community VR scripting library):
- `physgun_pickup` fires in VR, in the same frame as `item_pickup`, and names the exact entity. Pickup and release are
  "typically accurate, but may have to be estimated or not fire at all in some cases".
- `vr_tip_attachment`: 1 = primary hand, 2 = secondary. Primary hand: convar `hlvr_left_hand_primary`.
- A stored item is the last one let go of; a removed one is inferred from what a hand then holds.
- The wrist pocket holder is `hlvr_hand_item_holder`, a child of the hand (or of the HMD avatar in one-handed mode).
- Not covered: whether the engine parents a held or pocketed item. Valve's API has no method that returns one.

## Upgrades and resources
From `hlvr/bin/win64/server.dll` strings and AlyxLib. Setting them isn't used (the user's choice: guests take the host's
player state), kept for reference.
- `hlvr_setresources <pistol> <rapid fire> <shotgun> <crafting currency>` sets ammo and resin, in **rounds**, not clips;
  `hlvr_addresources` adds.
- `hlvr_energygun_grant_upgrade X`: 0 Laser Sight, 1 Reflex Sight, 2 Bullet Hopper, 3 Burst Fire.
  `hlvr_shotgun_grant_upgrade X`: 0 AutoLoader, 1 Grenade Launcher, 2 Laser Sight, 3 Quick Fire.
  `hlvr_rapidfire_grant_upgrade X`: 4 Reflex Sight, 5 Laser Sight, 6 Extended Magazine (0-3 marked UNUSED).
  `hlvr_give_flashlight`.
- Whether they need `sv_cheats` is unconfirmed, probably not (AlyxLib calls them from ordinary addons). In game,
  `find hlvr_` shows the flags.
- **Resin can be read:** `player:GatherCriteria(t)` fills `t.current_crafting_currency`. Ammo has no reliable read.
- **Upgrades can be read:** they're child entities of the gun in hand, with models of their own. Pistol:
  `reflex_sights` (`vr_alyxgun_attach_shroud.vmdl`), `hlvr_upgrade_hopper`, a child named
  `hlvr_weapon_upgrade_burst_fire`, model `vr_alyxgun_attach_base` (laser sight). Shotgun: children named
  `shotgun_autoloader` and `shotgun_lasersight`, model `shotgun_grenade_attach_upgrade`. Quick Fire can't be detected.
  Each model has an `_lhand` variant. The gun also carries `prop_handpose`, the clip, the slide, a bullet and
  `vr_alyxgun_upgrade_decor`.
- The pistol, shotgun and SMG models (`vr_alyxgun`, `vr_shotgun`, `vr_ipistol`) all have a `muzzle` attachment.

## Engine calls, checked against Valve's API page
(developer.valvesoftware.com/wiki/Half-Life:_Alyx_Workshop_Tools/Scripting_API: refuses automated fetches, so read it
with the built-in browser. All signatures: GAME_REFERENCE.md.)
- `GetBoundingMins()`/`GetBoundingMaxs()` are relative to the origin: add it. `GetCenter()` is absolute.
- `FireOutput(outputName, activator, caller, args, delay)`; `RedirectOutput(output, functionName, entity)`.
- `DoEntFireByInstanceHandle(target, action, value, delay, activator, caller)`.
- `Entities:FindByClassnameNearest(class, origin, radius)`; `SetParent(handle, attachmentName)`.
- `ListenToGameEvent`: the page says names come from `core.gameevents`; the `hlvr` ones from `game.gameevents` work the
  same way.

## Reading the game's files
`devtools/vpkgrep.py` reads VPK v2 directories with no dependencies. Text resources (`.gameevents`, `.txt` scripts,
`.cfg`) extract as plain text; most map and model files are compiled (`*_c`).
```
python -I devtools/vpkgrep.py "<HLA>/game/hlvr/pak01_dir.vpk" list gameevents
python -I devtools/vpkgrep.py "<HLA>/game/hlvr/pak01_dir.vpk" get resource/game.gameevents <outfile>
```
`devtools/ents.py` prints every entity's class, name, origin, keyvalues and outputs from a map (what a door, button or
crank is really wired to):
```
python -I devtools/ents.py "<HLA>/game/hlvr/maps/a1_intro_world_2.vpk" locker
```
- Format: `maps/<map>/entities/*.vents_c` (one `default_ents` plus one lump per spawn template) is a resource whose DATA
  block is binary KV3 v1 (`01 33 56 4B`, LZ4). Its root has `m_entityKeyValues[]`, each with `m_keyValuesData` (a blob
  of MurmurHash2-keyed values, seed 0x31415926; names in `KNOWN_KEYS`, others print as `#hash`) and `m_connections`
  (`m_outputName`, `m_targetName`, `m_inputName`, `m_overrideParam`, `m_flDelay`, `m_nTimesToFire`).
- Names print with the compiler's `[PR#]` marker, in connections too; a leading `@` stays in the game.
- Brush volumes (triggers, clips) are models (`maps\<map>\entities\*.vmdl`): their size isn't in the keyvalues, but the
  `.vphys_c` beside it has their sides and corners (`gen_exit_volumes.hull`). A box can be turned inside the brush with
  `angles` 0: the bounds Lua gets are then too big.
- A player outside the landmark's `trigger_transition` at a level change arrives without hands, and stays so in later saves
  (third session: 2 of 2 outside lost them, 8 of 8 inside kept them; the cause isn't confirmed in the game itself).
  Exits mostly outside theirs are left as the game has them: a5_vault (26% inside), a2_train_yard back to a2_drainage (0%).
- `func_physical_button`: 69 of the campaign's connections are on `OnIn`, 6 on `OnPressed`.
- Whole-campaign scans: `devtools/scan_scripted.py` (SCRIPTED_MOMENTS.md), `devtools/scan_blockers.py` (BLOCKERS.md),
  `devtools/gen_trigger_rules.py` (`trigger_rules.lua`).

## NoVR reference
NoVR's script for uses and pickups lists the classes, models and named entities behind the game's story interactions:
`https://raw.githubusercontent.com/HLANoVR/HLA-NoVR/main/game/hlvr/scripts/vscripts/useextra.lua` (~75 KB). For example
`item_health_station_charger`, `item_healthcharger_internals`, `item_healthcharger` (charges attribute),
`item_hlvr_health_station_vial` (`bDrain` graph parameter), and the `WristPockets_*` helpers.
