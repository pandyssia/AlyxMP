# AlyxMP architecture reference (for agents)

Dense reference for working on the code. Written against upstream v0.6.2 (commit 8468542), plus the changes
in this fork (pandyssia/AlyxMP), which are called out as **fork:**. Line numbers drift: grep the quoted symbol
if a line doesn't match.

## Model in one paragraph
There is no engine netcode. Each player runs a full single-player Half-Life: Alyx. In-game Lua (VScript)
reports local events by `print("[AMP]...")`. A C# WinForms launcher reads them through the game's
VConsole2 TCP socket (127.0.0.1:29000), relays them over its own TCP protocol (port 27420, star topology
through the host), and injects them into the other games as `amp_*` console commands. The host is the
authority: it runs the enemies, decides level changes, and its `.sav` is the world guests load on join,
death and resync.

## Data path (one message)
```
Lua A.Emit(...) -> print "[AMP]<verb> ..."            main.lua:95
  -> VConsole PRNT packet (text at body offset 28)     VConClient.cs:91-108
  -> GameLink.OnLine -> HandleMod(verb)                GameLink.cs:101-212
  -> Session (single worker thread, queued Actions)    Session.cs:52-57
  -> Connection.Send(Msg, payload) TCP framed          Wire.cs:152-167
  == network: guest -> host -> other guests ==
  -> Session handler validates (Clean.*, rate limits, range checks)
  -> game.Send("amp_<cmd> ...") -> VConsole CMND       VConClient.cs:124-152
  -> Lua reg("amp_<cmd>") handler                      main.lua:1603-1613
```
- The game ignores CMND packets unless they carry the version from its AINF packet (VConClient.cs:87-90).
- On connecting, VConsole replays its backlog. The client skips it until "End VConsole Buffered Messages", or
  for the first 5 s.
- World messages are batched: `QueueWorld`, flushed by a 15 ms timer or at 24 entries, into `amp_w` commands.
  **fork:** each at most 480 characters and 60 words (`Session.MaxConsoleChars/MaxConsoleWords`): the console
  drops a command over ~512 ("Command too long... ignoring!") and cuts one past 64 words. Upstream's 900 lost
  hundreds of batches a session.

## Files
| File | Role |
|---|---|
| `mod/game/hlvr/scripts/vscripts/alyxmp/main.lua` (~98 KB) | Entry point; avatars ("puppets"), local state at 20 Hz (30 in LAN mode), zones, HUD/menu (NoVR), console command handlers, game event listeners |
| `.../alyxmp/world.lua` (~101 KB) | World sync: entity identity (refs), physics props, pickups, breakables, triggers/outputs, wheels and levers, enemies, audits. **fork:** VR held/pocket tracking, held-back remote triggers, event-driven pickups and quest copies, `[AMPDBG]` debug log |
| `.../alyxmp/zones.lua` | Generated table of the level-change triggers players can walk into, per map (generator not in the public repo) |
| `.../alyxmp/precache.lua` | Precache |
| `mod/game/hlvr/models/alyxmp/avatar.vmdl_c`, `animgraphs/alyxmp_avatar.vanmgrph_c` | Compiled avatar rig and animation graph (sources not in the repo) |
| `mod/game/hlvr/panorama/...alyxmp_nametag.*` | VR world-panel name tags |
| `mod/game/alyxmp_glowhud/` | NoVR HUD restyle (packed into a VPK at install, mounted first in gameinfo.gi) |
| `src/Launcher/Session.cs` (~65 KB) | Session state machine: host/guest, relay, validation, zones, level holds, save sync, chat commands. **fork:** `GoTo`/`Bring`/`BringAll`/`Stuck`/`Checkpoint` for the launcher's buttons (same paths as the chat commands) |
| `src/Launcher/Wire.cs` | `Msg` enum, framed `Connection`, `Clean` validators, `Bucket` rate limiter, `JoinProof` (HMAC join code), `PlayerState` |
| `src/Launcher/GameLink.cs` | Parses `[AMP]` lines into events; launches the game through `steam -applaunch` (`-vconsole -vconport`, plus `-novr` flags for NoVR, plus `Settings.LaunchExtras()`: the LAN mode / Debug log checkboxes and `settings.txt` `extra=`) |
| `src/Launcher/VConClient.cs` | VConsole2 protocol client |
| `src/Launcher/MainForm.cs` | WinForms UI. **fork:** the left side follows the session (`RefreshButtons`): name/host/join before one; during one, the host's buttons (go to, bring, send world, checkpoint) and join address, or the guest's (go to, reload host's world = `Session.Stuck`). `Target()` = the picked player, or the only other one. The Game box (launch, or the game's state and level, `GameState`: green only when the mod in it is ready and the same version; red after 60 s without a console link or without the mod; stop hosting / leave) and the right side (players, log, settings) stay put. `ConfirmForm` (large buttons, No is the default) asks before stopping, leaving, closing the window, sending the world and restarting the checkpoint. No chat, no Save now. `Session.Problem` (a failed join, a lost connection) shows in red at the top until the next try. "reset to defaults" (Settings box, only outside a session; `ResetDefaults`): port, UPnP, network listing, LAN mode, Debug log. "Games on your network" list, "Show on my network" host option, LAN mode / Debug log checkboxes and Save logs (`SaveLogs`, `FindConsoleLog`); no NoVR or Windowed checkbox (always launches in VR) |
| `src/Launcher/PlayLogs.cs` | **fork:** the launcher's log file, the build id, and what Save logs copies (see "tracing a report") |
| `src/Launcher/Lan.cs` | **fork:** LAN discovery. Host broadcast once a second on UDP 27421: `AMPLAN1\tproto\tname\tmap\tplayers\tmax\tpw\tport\tcode`, sent to each adapter's broadcast address, 255.255.255.255 and loopback. The listener validates every field, uses the sender's IP, expires entries after 4 s, and keeps one entry per port+code (preferring an address on one of our subnets). Driven from `MainForm.RefreshLan` (500 ms refresh). |
| `src/Launcher/Upnp.cs`, `Updater.cs`, `MenuKeys.cs`, `Settings.cs` | UPnP, self-update (GitHub SHA-256 check; **fork:** checks pandyssia/AlyxMP's releases, not upstream's), NoVR ESC key hook, settings |
| `src/Common/ModFiles.cs` | Everything written into the game folder (hooks, NoVR patches, HUD VPK, auto-reload weapon scripts) |
| `src/Common/GamePaths.cs`, `Vpk.cs`, `Theme.cs`, `ConfirmForm.cs` | Steam/HLA path discovery, VPK writer and reader, UI theme and the "are you sure" window (launcher and installer share both) |
| `src/Installer/*` | Installer that embeds the launcher and mod files. Upstream optionally downloads NoVR; **fork:** never does (no option), uninstall still offers to remove one that's there |
| `build.ps1` | `dotnet build` launcher, then installer -> `dist/AlyxMP-Setup.exe`. Needs a .NET SDK that targets net48 (.NET 10 works) |
| `devtools/luatest/`, `devtools/vpkgrep.py` | **fork:** offline two-game test harness for the Lua; VPK reader for the game's files |
| `devtools/gen_trigger_rules.py` | **fork:** writes `alyxmp/trigger_rules.lua` (the ambush triggers, see "Triggers and outputs") from the maps: `python -I devtools\gen_trigger_rules.py "<HLA>\game\hlvr\maps" mod\game\hlvr\scripts\vscripts\alyxmp\trigger_rules.lua` |
| `devtools/ents.py`, `devtools/scan_scripted.py` | **fork:** map entity dumper (compiled entity lumps: binary KV3 + LZ4, hashed keyvalues, outputs) and the scan behind `docs/agent/SCRIPTED_MOMENTS.md` |
| `devtools/scan_blockers.py` | **fork:** the other way round: what can block a player, traced back to what opens and shuts it, against what world.lua shares; `docs/agent/BLOCKERS.md` |

## How the mod loads
- The installer copies the Lua scripts to `<HLA>/game/hlvr/scripts/vscripts/alyxmp/` and appends
  `script_reload_code alyxmp/main` to `<HLA>/game/hlvr/cfg/skill_manifest.cfg`, which the engine runs on
  every map load.
- The launcher also runs `script_reload_code alyxmp/main` when it sees `Unknown command: amp_` (GameLink.cs:215-225).
- main.lua runs again on every map load and every launcher attach. It tears down its old avatar entities and
  game event listeners first (main.lua:192-266). Globals live in the `AMP` table (`A`), and `A.World` is world.lua's
  module `W`.
- Output hooks are global functions (`AMP_IO_<Output>`, `AMP_WorldTriggerFired`, `AMP_NpcSpawned`, ...),
  because `RedirectOutput` takes a function name. Connections are saved with the game, so the functions are
  defined up front (world.lua:796-799). Entities carry `amp_io`/`amp_ai`/`amp_spw`/`amp_ne` attributes so loads
  don't stack hooks.
- **Dev loop:** edit the repo Lua, copy it into the game folder above, then either change map or wait for the
  launcher to reattach (`script_reload_code alyxmp/main` reloads it live).

## TCP protocol (Wire.cs)
Each frame is 1 byte `Msg`, a 4-byte little-endian length, then the payload. Fields are tab-separated UTF-8.
Payloads are limited to 64 KB, except `SyncData`/`SyncMap` (48 MB) on a guest's link to its host only. A
connection is dropped if more than 160 MB is queued for it.

| Msg | Dir | Payload |
|---|---|---|
| 1 Hello | C>H | proto, modVersion, name, proof, gameBuild, novrVersion |
| 2 Welcome / 3 Reject | H>C | yourId / reason |
| 4 PlayerJoined / 5 PlayerLeft / 6 Roster | H>C | id, name / id / lines of id, name, map, ping |
| 7 State | both | PlayerState wire (see below); H>C is prefixed with the id |
| 8 Shot | both | weapon 0-3 |
| 9 Zone / 10 ZoneStatus / 11 ZoneGo | | loading-zone gating |
| 12 SyncRequest / 13 SyncData | C>H / H>C | reason, isVR / raw `.sav` bytes |
| 14 Kill | | legacy (replaced by world `kd`) |
| 15 Chat / 18 Notice | | text |
| 16 Ping / 17 Pong | | token |
| 19 World | both | world payload (below); H>C is prefixed with the sender's id |
| 20 SyncMap | H>C | map, then journal lines (VR guest of a NoVR host) |
| 21 Arrived / 22 Release | | level-change hold |
| 23 Teleport | H>C | x y z yaw -> `amp_near` |
| 24 Challenge | H>C | nonce; Hello's proof = HMAC-SHA256(code + "\n" + password, nonce + "\n" + proto) |
| 25 SaveRequest | C>H | a guest asks the host to save |
| 26 Lan | H>C | **fork:** `1`/`0`, the host's LAN mode; a guest on Auto follows it (sent on join and on every change) |

- `Session.Proto` must equal Lua `A.PROTO` (**fork:** 7; 7 added `lp`/`bg`; 6 `gn`/`gx`; 5: `tg` gained a field, `Msg.Lan`, the trigger rules
  below); `hello` reports a mismatch.
- `MaxPlayers` = 8. `DefaultPort` = 27420. Host is player id 1.
- `PlayerState` wire: `map time x y z yaw pitch eyeh flags weapon`. Flags: 1 = VR, 4 = dead, 16 = reloading
  (NoVR). Weapon: 0 none, 1 pistol, 2 shotgun, 3 SMG.
- **Security invariant:** everything a peer sends becomes part of console commands in other games. Validate
  and rebuild it with `Clean.*` and never forward raw text. Guest world messages go through `Clean.GuestWorld`
  (only player-caused kinds, exact field counts, at most 400 damage) plus range checks from the guest's position
  (`WorldRange`). Host-only kinds are `nh np ne na pa` (`Clean.HostOnlyWorld`).

## `[AMP]` verbs (Lua -> launcher)
`s` state · `hello proto ver map vr ready` · `ready map` · `z zone|-` · `f weapon` · `k ...` (legacy) ·
`died` · `chl` / `going` (level change) · `err ...` · `menu 0|1` · `cfg key 0|1` · `act save|syncall|resync|stophost|leave`
· `resync why` · `w <world payload>` · `tp x y z`.
The launcher also parses engine lines: `Saving game to`, `ExecuteSave(`, `Restoring Save (`, `Loading map`,
`CHANGE LEVEL`.

## `amp_*` console commands (launcher -> Lua)
`amp_cfg key value` (mp, role host|client, id, me, sw/sh screen size, settings switches) · `amp_p id name` ·
`amp_rm id` · `amp_clear` · `amp_s id <state>` · `amp_f id weapon` · `amp_w ~ from kind args ~ ...` ·
`amp_info text` · `amp_mark player clock` · `amp_zs` · `amp_go zoneId` · `amp_k` (legacy) · `amp_msg secs text` · `amp_chat name text` · `amp_hold 0|1 names` ·
`amp_near x y z yaw` · `amp_unload` · `amp_hello` · `amp_trigger` (NoVR fire alias) · `+amp_turn`/`-amp_turn`,
`amp_carry_drop` (NoVR) · `amp_menu`, `amp_menu_click`/`unclick` (NoVR).
Spaces inside text are sent as `_`. The console splits arguments at `:`, so payloads use `|`.

## World sync (world.lua)
**Identity ("ref").** Entity indexes differ between games, so entities are named by a stamp saved on the entity
as attributes: `amp_h` (a hash of class|model) and `amp_x/y/z` (where the entity was first seen).
- Refs look like `=name@x,y,z` (named entities), `hash@x,y,z`, or `hash#n@spawner_xyz` (the n-th enemy from a
  spawner).
- `resolve(ref, tol)` takes the closest match within `REF_TOLERANCE` 64 (`NPC_TOLERANCE` 200,
  `SPAWN_TOLERANCE` 4). A guest that loaded the host's save inherits the host's stamps, which is why matching
  works after a sync. **fork:** on a miss it stamps the unstamped entities within 64 of the ref's position (at
  most once a second per ref) and looks again (`W.resolveHash`): things a level makes after loading are only
  stamped once someone comes near.

**Message kinds** (header comment at world.lua:13-33):
`p`/`pr` prop moving or at rest · `pg` item gone (picked up) · `bk` broke · `kd` enemy died · `tg ref p|o` trigger
fired (**fork:** `p` the player walked in, `o` something they carried or threw set it off) ·
`io ref Output` an interaction output · `us` used (NoVR useextra only) · `ai ref value pos` wheel or lever
progress · `nh`/`np`/`ne` host enemy health/position/target · `nd` guest damage to an enemy · `sh` shot tracer ·
`na` host audit of living enemies · `pa` host resting position of moved props · `J <msg>` journal catch-up ·
**fork:** `gu` the upgrades on the gun in a VR hand (below) · `gn id kind x y z p y r` their live grenade ·
`gx id kind x y z` it went off · `lp ref 0|1|2 x y z` where their lift is (1 aboard, 0 not any more, 2 it stopped) ·
`bg ref 1|0` a barnacle caught them / let go.

**Ownership.** Whoever's game moves a prop simulates it and streams it at 15 Hz (30 in LAN mode; markers
30 Hz); the others call `DisableMotion()` and follow it, shown 120 ms behind (90 in LAN mode). **fork:** never
an item the local player holds or pockets (`held()`), and a pocketed item isn't streamed. When two players move the same prop, the lower id wins.
A guest only claims props that start moving within `CLAIM_RANGE` 200 of them; the host streams the rest.

**Enemies.** Every game keeps its own copy, steered toward the host's position (`NPC_STEER` 56, teleported past
`NPC_TELEPORT` 240), and only while the host's copy is in combat. Damage a guest deals is sent as `nd` and the
host applies it from that guest's avatar bullseye. Every 4 s the host sends an audit (`na`) of its living
enemies. Guests pair theirs with it (by name, then nearest of the kind, then any of the kind), remove ghosts
(enemies only they have), and request a resync after 3 audits that list 3 or more enemies they can't pair.

**Triggers and outputs.** `IO_HOOKS` (world.lua:645-695) lists, per class, the outputs that get redirected.
`localCause` decides whether the local player caused one (activator, or within `IO_RANGE` 220). Replays fire
the matching input (`Press`/`Open`/`Close`/`Break`) or `FireOutput`.
- Upstream: `trigger_once` is hooked only in `hookAll`. A remote `tg` fires `OnStartTouch` and `OnTrigger` with
  the local player as activator, then **kills** the trigger, wherever the player is.
- **fork:** `hookTriggers()` also runs every 5 s (late triggers). A remote `tg` for a `trigger_once` is held in
  `W.pendingTg` until the local player is inside its volume (`TG_PAD` 16; without a volume, `TG_NEAR` 40 of its
  centre), then fired (`checkPendingTriggers`, 4 Hz, oldest first). It's dropped if the trigger fires locally first.
  Remote `OnClose`/`OnFullyClosed` of any door class (`DOOR_CLASSES`) isn't replayed: another player can open a
  door for you, never shut one.
- **fork (review CRITICAL-1):**
  - `trigger_multiple` and `trigger_look` aren't shared at all (not sent, and dropped if an older build sends them):
    each player's own copy fires when they walk in or look. Their outputs attach `!activator` to lifts
    (`SetAnchorParent`) and reviver sockets, teleport them (`point_teleport`), or close doors.
  - A `trigger_once` set off by an object (`tg ref o`: a reviver heart in its socket) fires with **no activator**,
    so the local player isn't the `!activator` it welds or teleports. Journal replays fire at once, also with no
    activator.
  - Ambush triggers fire at once wherever the player is: `trigger_rules.lua` (`AMP_TRIGGER_RULES[map].now`,
    generated by `devtools/gen_trigger_rules.py`, 342 in the campaign) lists each map's `trigger_once` that only
    spawns or wakes enemies and closes, locks, enables a clip, teleports or parents nothing (followed through
    `logic_relay` two levels; scenes, cameras, fades and scripts count as harmful). Matched by origin within 4 units
    (`HK.ambushNow`).
  - `W.FirePendingTriggers` fires every held-back trigger, oldest first, after `A.TeleportNear` ("Go to them",
    "Bring here"): the player is past them now (review HIGH-4).
  - Enemy audit (review HIGH-3): a guest's enemies aren't removed as ghosts for `HK.AMBUSH_SETTLE` 90 s after the
    guest set off a trigger (`W.ownTgAt`), and "behind" doesn't request a resync while a trigger is held back or
    for `HK.AMBUSH_CATCHUP` 30 s after one fired here (`W.tgFiredAt`).
- **fork:** a remote `OnCompletion*` of a `prop_animinteractable` first runs `settleAnim`: ours is set to the
  sender's last streamed value (`st.lastRemoteV`), its `Position` fired, and `SetReturnToCompletionAmount` set so
  it doesn't spring back, before the completion outputs (which often lock it) run.
- **fork: panels** (`HK.PANELS`: 4 vent covers and windows climbed through). When ours gets to its trigger, we send
  `io <trigger> OnStartTouch` then `pr <panel>` (at once if the level freezes it, else 0.7 s later, still in the
  hand). The others mark theirs open (`amp_open`, saved), run the trigger's outputs and put the panel there; while it's
  open, `p`/`pr`/`pa` for it are ignored. Any other `trigger_multiple` output is still never shared.
- **fork: single things that open the way** (`HK.LOOSE`: map, class, name, outputs). For classes whose outputs aren't
  shared (a padlock's `OnTakeDamage`, a handle's `OnPhysGunPickup`...). Sent as `io` whatever caused it and from
  however far, run once per game (`amp_lo_<output>`, saved).
- **fork: ways kept open** (`HK.KEEP_OPEN`: map, what was worked, output, inputs). After replaying one of these for
  another player, 0.2 s later, inputs that undo it shutting the way in. `OnFullyOpen` of doors is never replayed.
- **fork: shut behind** (`HK.SHUT_BEHIND`: Russell's window). Once its trigger fired here, ours (`amp_shut`, saved) is
  neither streamed, followed nor replayed. `HK.LEVEL_ANIMS`: after we let go of an interactable, one of these
  sequences playing on it means the level is moving it, so it isn't streamed.
- **fork:** in VR the lower player id wins a tie over an interactable only while it's in their hand (`st.holding`);
  someone who grabs one while following another player's takes over once that stream ends.
- Which triggers and interactables in the campaign this matters for: `docs/agent/SCRIPTED_MOMENTS.md`.
- **fork:** `func_physical_button` hooks `OnIn`/`OnOut` too (the campaign wires 69 connections to `OnIn`, 6 to
  `OnPressed`) and replays each as that output, not `Press`. The `amp_io` mark holds the hook version
  (`HK.VERSION`): an entity from an older save gets only the outputs added since (`HK.ADDED`).

**fork: frame budget.** The heavy periodic jobs (`ensureRelationships`, `stampNewNpcs`, `scanItems` with
`checkPendingTriggers`, the 5 s hook pass, `hostSendNpcs`, `hostSendAudit`) go through `heavyDue`: at most one per
frame, a due one waits for the next frame.

**fork: VR shot tracers.** `localShot` (main.lua) traces from the gun's `muzzle` attachment along its forward
(the gun is `hand:GetHandAttachment()`, or the gun nearest either hand when the hand reports the multitool; all
three gun models have `muzzle`) and sends `sh`, as NoVR always did.

**fork: weapon upgrades on avatars (`gu`).** `gu <weapon 1|2> -|(<part> <slot> x y z pitch yaw roll)...`: main.lua
`A.GunUpgrades` walks the children of the gun in a VR hand, keeps those whose model is in `A.UPGRADE_MODELS`
(index `part`; `_lhand` variants folded in), and sends their local transform, parented to the gun (slot 0) or to
an earlier part (slot k). Sent on change, checked once a second, repeated every 15 s. `A.OnGunUpgrades` spawns the
same models on the avatar's gun (`GUNS.applyUpgrades`, rebuilt when the avatar's gun changes); precached in
precache.lua. `Clean.GuestWorld` "gu": weapon 1-2, at most 6 parts, part 1-12, slot 0-6, offsets within 64 units.
Not journalled. Only fixed model paths are ever spawned. The avatar's SMG is a different model, so not covered.

**fork: players' own gear.** Output hooks skip anything parented (up to 4 levels) to a weapon, the multitool, the
player, a hand or the HMD (`W.onPlayersGear`): the gun's `prop_handpose` fires `OnHandPosed` every time it's held.

**fork: moving the player.** `A.MovePlayer` (main.lua) moves the player and the HMD anchor, checks 0.2 s later,
and falls back to a `point_teleport` (up to 3 tries): a falling player's `SetOrigin` didn't hold. Teleports wait
for a think, which runs only while the game isn't paused (SteamVR's dashboard pauses it). `A.FallGuard` (4 Hz)
remembers the last spot the player stood and puts them back there, with a notice, once they're `A.FALL_DROP` 600
units below it and still dropping; with ground within `A.FALL_LOOK` 8192 below (a real drop?) only after
`A.FALL_DROP_MAX` 1800. Its state is reset on every load. Each `MovePlayer` retry uses a think name of its own.

**Lua 5.1 limit:** world.lua's main chunk is at the 200-locals limit. New helpers go in tables (`HK`, `W`),
not new top-level locals ("main function has more than 200 local variables" at load).

**Item categories:**
- supplies (`item_hlvr_clip*`, `item_hlvr_crafting_currency*`, `item_healthvial`, `item_hlvr_grenade*`,
  `item_hlvr_prop_ammobag`). **fork:** each player's own (`W.ownItem`): no `pg`, `p`, `pr`, `pa` or `bk` is sent or
  accepted for them. (Upstream: picked up by one player, gone for everyone.)
- `item_item_crate`: shared. **fork:** a `pg` for one fires its `Break` instead of `Kill`, so each player's crate
  drops its own contents
- any other `item_*`: picked up by one player, gone for everyone (`pg`)
- personal (`item_hlvr_weapon*`, multitool, flashlight): never removed from other players
- quest (battery, health station vial, reviver heart, keycard, vodka bottle model): copied to everyone through `us`.
  Upstream sends `us` only from NoVR's useextra hook. **fork:** a VR grab sends it once per item (`markHeld`), and
  the receiver puts its copy in front of the player (woken with `W.settle`) unless it's held, parented, a journal
  replay, one the player has had in hand (`amp_had`, set by `markHeld`), or a health station canister
  (`item_hlvr_health_station_vial`: each world keeps its own for its own station)
- pickups are detected by `scanItems`: an item that was within 220 units and disappears, reported only if it was
  last seen within 160 units, checked at 4 Hz. **fork:** an item the VR events say we grabbed is tracked with
  `mine` (`trackTaken`) and reported when it goes, wherever it was

**fork: VR held/pocket state.** `held(e)` = NoVR's `picked_up`, or attribute `amp_held` (1 hand, 2 pocket), or
parented to the player, HMD or a hand. `amp_held` is set from `item_pickup`/`item_released`/
`player_stored_item_in_itemholder`/`player_removed_item_from_itemholder`/`grabbity_glove_catch`. The entity is
`physgun_pickup`'s from the same frame for grabs, the last released one for pocketing, else the nearest of the
class (`HELD_FIND` 72, `POCKET_FIND` 140).
- **fork (review HIGH-1):** marks are saved with the game and the events don't always fire, so `HK.sweepMarked`
  (1 Hz; `HK.collectMarked` finds saved marks at load) clears a hand mark once the item isn't within
  `HK.STALE_HAND` 110 of a hand or the eyes, and a pocket mark once the item is over `HK.STALE_POCKET` 320 from the
  player **and** moved over 8 units since the last sweep (a pocketed item either moves with the player or stays put
  where the game keeps it: unconfirmed which). A held item that hasn't moved for `W.HELD_QUIET` 10 s stops
  streaming (`pr`).
- **fork (review HIGH-2):** pocketing a shared item (not supplies, `W.ownItem`) sends `pg` at once (`HK.pocketTaken`), once: its later use
  sends nothing (`W.suppressItem`), since the same ref could match another copy lying where it was.

**fork: lifts.** Each world moves its own; the level's logic runs from the replayed buttons (`io`). `HK.LIFTS` (per map,
from the map data) names each `func_tracktrain`, the trigger that attaches a player to it (`aboard`), the buttons
inside the cab (`cab`) and the controls worked by holding (`hold`, or `lever` by position). `HK.leftBehind` holds a cab
button back when we aren't aboard ours (`W.liftWaits`, with a note); pressing it ourselves clears that, and
`HK.sendLifts` (from `W.FirePendingTriggers`, after a teleport to a player) replays it; it's also dropped once our lift
moves or they bring theirs back. `HK.aboard`: the level attached us to it, or we're in the trigger, or (a disabled
trigger may give no size) within `CAB_HALF` 56 of its middle. While ours stayed behind or is moving, their cab door
(`door`) isn't mirrored (`HK.cabDoorApart`), and saving is turned back on (`proxy`, hotel street: the door turns it off
until the lift arrives). Held controls skip `IO_DUPLICATE`; each replay swallows one echo (`W.holdEcho`). Riders send `lp` (moving: at the prop rate; standing: every `LIFT_BEAT` 1 s); main.lua `updatePuppet`
asks `W.Riding` for the shift between the two cabs, used within `LIFT_SAME` 48 or when we're aboard too. "Go to them"
aims for our own cab when they're in theirs (`W.LiftSpot`). A crane that stopped 2-32 units from its operator's is
put right (`LIFT_FIX`) unless we're within 200 of it; the plant's lift is carried by an animated model, so it's only logged.

**fork: barnacles.** `player_grabbed_by_barnacle` doesn't name one: `HK.barnacleEvent` takes the living one nearest
straight above us and sends `bg`. If it's already dead in the other world, that world answers with `kd`. `onKilled`
fires `LetGo` on a barnacle before killing it.

**fork: grenades.** `HK.GRENADES` (kind 1 frag, 2 xen; model, glow, explosion effect and sound). `HK.trackGrenade`
notes each one we've had in hand (`markHeld`, `W.OnPickup`); it's live once `player_armed_grenade` fires (the one
nearest a hand). A xen one (no event seen for it in the files) is also live once thrown: faster sideways than
`THROW_SPEED` 150, over `THROW_REACH` 40 from the hands and within reach `THROW_WINDOW` 0.5 s before, so a drop or a
glove pull isn't; a dud is forgotten after `THROWN_LIVE` 10 s. Gone within `ARM_SWAP` 1 s of arming: no explosion
(logged: the game may swap the entity). `HK.sendGrenades` streams `gn`, and `gx` when the entity is gone while live and
not pocketed. The receiver draws a non-solid `prop_dynamic_override` named `amp_pp` (at most `GHOST_MAX` 6 per player, and
new stand-ins and explosions share a budget per player, `FX_BURST` 6 then `FX_RATE` 3 a second; dropped
after `GHOST_TIMEOUT` 2 s of silence). No damage: the real grenade's reaches others as `nd`/`kd`/`bk`. Never
journaled. The launcher counts `gn` as streamed, `gx` as a one-off.

**fork: debug log.** `-ampdebug` (or `amp_cfg debug 1`) prints `[AMPDBG]` lines: every world message out and in
(with what it resolved to; streamed kinds `p pr np ai nh` at most once per object every `W.LOG_EVERY` 2 s, review
MEDIUM-6), every VR item event's fields, held marks, held-back triggers, quest copies, teleports (`tp:`) and falls
(`fell:`). Also logged only: health stations (`item_healthcharger` outputs with the vials next to it, and the
`player_using_healthstation`/`health_station_open` events; stations aren't synced, each world uses its own), and
the gun in hand with its child entities on `weapon_switch` and `player_upgraded_weapon` (`W.LogGun`).

**fork: tracing a report through the logs** (2026-12-15). Start from a marker, then follow the event:
1. `MARK` lines: either player pressed **Mark problem** (`Session.Mark`, `Msg.Mark`, `amp_mark`). Both launcher logs
   and both console logs get it, with the presser's clock (`HH-mm-ss.fff`): compare it to the line's own time for the
   clocks' offset. The console also lists the entities within 300 units and the triggers waiting for us.
2. The sender's console: `out io ...`, or `io <ref> <output> skipped: <why>` (`W.skip`, the same one at most every 10 s).
3. The host's launcher log: `dropped from player N: <kind>, <why>` (`Session.Dropped`; 20 lines a minute, streamed
   kinds only counted), and the once-a-minute `status:` line (levels, positions, ping, drop counts).
4. The receiver's console: `in ...` with what it found, then `in io ... skipped: <why>` if nothing was done with it.
- `session role=... build=...` is in both logs on every map. `build` (`PlayLogs.BuildId`: the launcher and the game
  scripts) is equal on both PCs when both ran the same AlyxMP-Setup; on a join the host warns both if not.
- `PlayLogs` writes the launcher's log to `%APPDATA%\AlyxMP\launcher.log` as it happens (`Session.Trace` lines go only
  there). **Save logs** copies both logs from the last four-hour silence on, without addresses, join codes, the Windows
  user folder or the PC's name. Player names stay.

## Session behaviors (Session.cs)
- **Join:** the guest connects, the host sends a Challenge, the guest answers with Hello and its proof, and the
  host sends Welcome (the guest has `JoinSeconds` 6 to answer the challenge). Once the host is in a level, the
  guest sends SyncRequest. The host runs `save amp_sync` and sends the `.sav`, which the guest writes to its own
  save subfolder `amp_mp` (`save_set_subdirectory`) and loads with `load amp_sync`. On `ready` the guest runs
  `amp_near` next to the host.
- **Guest death:** a SyncRequest("died") 2.5 s later, so the guest **loads the host's save and takes on the host's
  player state** (Session.cs:1035-1042).
- **Host loads a save:** every guest is resynced (`OnLocalSaveLoaded` pushes the host's save). **fork:** a guest
  takes a pushed `SyncData` even if it didn't ask (it used to drop it), except during a level change or hold.
- **fork: no text in VR but the names** (the user's choice, 2026-12-15): `screenText` draws for NoVR only, so
  `A.Note`/`amp_msg` never show in VR. `A.DrawZones` fills each exit's floor with `DebugDrawBox`: amber, brighter
  while somebody waits in it, green while you stand in it.
- **Level change:** players must stand in the same zone. The host sends ZoneGo, and each game fires
  `Enable` + `ChangeLevel` on the trigger with the player as activator. On arrival a game pauses itself
  (`setpause` in VR, `host_timescale 0` in NoVR) until the host sends Release (or `HoldTimeout` 75 s passes),
  then the host autosaves.
- **Autosave:** the host every `AutosaveMinutes` (5).
- **Chat commands:** `/tp <p>`, `/tp <p> to <q>` (host only, except a guest moving themselves), `/stuck` (guest:
  resync), `/checkpoint` (host: `load autosave` for everyone). **fork:** typed chat is gone (the box and the Y overlay); the launcher's buttons call the same code;
  a guest's "Go to them" is sent to the host as `/tp <name>`.
- **fork: LAN discovery:** see `Lan.cs` above. Guest message rate limits (`Session.Limits`: World 120/s,
  State 40/s) cap how far LAN mode can raise send rates. **fork:** a host with LAN mode on takes World
  360/s (`Session.LanWorldLimit`), for LAN-mode guests' 30 Hz object updates.
- **fork (review HIGH-5): world allowances by kind** (`Session.AllowedWorld`). Streamed kinds (`p pr ai`) use the
  World bucket above; over it they're dropped and never count toward a disconnect. One-off kinds (`pg tg io us
  bk kd nd sh`) have their own bucket (`WorldEventLimit` 80/s, burst 800), so streaming can't use it up; only
  their drops count toward the 400-in-10-s disconnect (`CountDrop`). The host decides LAN mode and tells guests
  (`Msg.Lan`); a guest on Auto follows it, On/Off override.
- **VR guest of a NoVR host:** a NoVR save has no VR hands, so the guest gets `map <name>` plus the host's journal
  (SyncMap) instead of the save.

## Tuning constants that matter
main.lua: `INTERP_MIN` 0.1 (LAN 0.05), `INTERP_MAX` 0.35 (LAN 0.2), `INTERP_BASE` 0.06 (LAN 0.04), `EXTRAP` 0.25,
`TELEPORT_DIST` 260, state send interval 0.05 (LAN 1/30), `HEARTBEAT` 0.5. **fork:** LAN = `amp_cfg lan 1`,
which the launcher sends from its LAN: Auto/On/Off choice (`Session.UpdateLan`: Auto is on once every guest's ping
has been under 15 ms for 3 ticks, off after 3 over 30 ms or unknown); read live through `timing()` (main.lua) and
`propTiming()` (world.lua). Launch option `-amplan` forces it on.
world.lua: `SEND_RATE` 1/15 (LAN 1/30), `PROP_INTERP` 0.12 (LAN 0.09), `CLAIM_RANGE` 200, `NPC_POS_STEP` 24,
`AUDIT_EVERY` 4, `ITEM_RADIUS` 220, `IO_RANGE_DEFAULT` 220, `IO_ECHO` 1.5, `IO_DUPLICATE` 3.
Session timers: tick 1 s, world flush 15 ms.

## Not in the public repo
`tools/` (zones extractor, avatar and animation sources, glow HUD builder) was removed in commit c5e1aee.
