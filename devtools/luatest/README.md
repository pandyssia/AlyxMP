# luatest: AlyxMP Lua against a fake HL:Alyx engine (for AI agents)

Runs the mod's REAL scripts (`mod/game/hlvr/scripts/vscripts/alyxmp/*.lua`, never copied or patched) in Lua 5.1
(lupa `lupa.lua51`, same semantics as VScript's Lua 5.1) with a fake engine, two isolated games per test, and a
relay that does what the launcher does. Mod logic only. It cannot prove anything about real physics, VR input,
the launcher's C# validation, or timing on a real network.

## Run
- `devtools\luatest\run.ps1 [pytest args]`: creates `.venv` (lupa, pytest) if missing, runs everything.
- `devtools\luatest\.venv\Scripts\python -I devtools\luatest\run_tests.py [pytest args]`. Exit code 0 = pass.
  171 pass, none marked xfail. (xfail = known bug still present, counts as a pass; XPASS = a fix landed: remove the
  `known_bug(...)` marker; `--runxfail` shows why one fails.)
- One test: `... run_tests.py -k C1`.
- Python deps: `-I` isolates from the cwd; `run_tests.py` adds this folder to `sys.path` itself.

## Files
| File | Role |
|---|---|
| `fake_engine.lua` | The fake engine. Run once per game in its own Lua state; everything tests drive is in the global table `FAKE` (alias `F`) |
| `harness.py` | `Game` (one Lua state + helpers), `Scenario` (entity layout), `Session` (host+guest+relay) |
| `test_world.py` | The scenario tests |
| `run_tests.py`, `run.ps1` | Entry points |

## Fake engine (fake_engine.lua)
- **Entities** are Lua tables (fields prefixed `_`: `_class _name _origin _angles _attrs _outputs _thinks _frozen _vel
  _health _parent _valid`), metatable = shared method table `E`; the player has `P` (adds `GetHMDAvatar`,
  `GetHMDAnchor`; VR only) and the head `hmd_avatar` has `GetVRHand(0|1)`. **Unimplemented methods are nil**, so a
  call fails with Lua's "attempt to call method 'X' (a nil value)", and the mod's pcalls turn that into an
  `[AMP]err` line that `Game.errors()` / `Session.errors()` report (tests assert it is empty). Add the method to `E`.
  Engine *global functions* that are only stubbed count into `F.gaps` (name -> calls) instead of failing.
- **Time**: `F.now` starts at 0; `F.advance(dt)` runs due `DoEntFireByInstanceHandle` inputs, async spawn callbacks,
  then every entity's `SetThink` functions (return number = reschedule, nil = stop). Python: `Game.advance`,
  `Session.step/run` (default frame 1/30 s).
- **Console**: `SendToConsole(cmd)` is logged in `F.console` and runs registered commands (`Convars:RegisterCommand`)
  with the Source-style tokenizer (whitespace, quotes; unquoted `:` also splits arguments, like the real console).
  Launcher injection: `Game.exec("amp_w ...")`. Unknown command raises in `Game.exec`.
- **print**: captured into `F.log`; read with `Game.drain()`, `amp_lines(verb)`, `w_lines(kind)`.
- **Game events**: `ListenToGameEvent/StopListening/FireGameEvent`; test helper `Game.fire_event(name, **fields)`.
- **Outputs**: `RedirectOutput(output, "GlobalFnName", target)`; `ent:FireOutput(out, activator, caller)` calls
  `_G[fname](target, {activator=, caller=})`. The map's own connections are not modelled. Tests count fires with
  `Game.record_output(ent, out)` + `outputs_fired(...)`. Python `Game.fire_output(ent, out, activator=player)`.
- **Inputs**: `DoEntFireByInstanceHandle` implements `Kill, SetHealth, Break (fires OnBreak, break_prop event, kills),
  Press (OnPressed), Open (OnOpen), Close (OnClose)`; every input, including these, is logged in `F.fired`
  (`{ent, input, value}`), and the others count in `F.gaps["input:X"]` (no effect: `SetCompletionValue`,
  `SetReturnToCompletionAmount`... are only recorded). test_world.py's `fired_inputs(game, ent, "Input")` returns
  the values. `SendToConsole` text (e.g. `ent_fire_output <name> Position <v>`) is in `F.console`.
- **Volumes**: `GetBoundingMins/Maxs` are `kv mins/maxs` (relative, like the engine), default 16x16x16. Give a trigger
  its real size with `Scenario.add("trigger_once", ..., mins="-32 -48 -64", maxs="32 48 64")`.
- **Damage**: `CreateDamageInfo`, `ent:TakeDamage(info)` lowers health; reaching 0 fires `entity_killed`
  (the mod's `kd` path) but the entity stays valid (like a corpse).
- **VR**: default. `GlobalSys:CommandLineCheck("-novr")` is false; `Game(novr=True)` / `Session(novr=True)` turns NoVR on
  (no HMD, hands, anchor). Hands are plain entities at `Game.hand(0|1)`.
- **Launch options**: `Game(cmdline=[...])` / `Session(cmdline=["-amplan"])` make `CommandLineCheck` true for those
  flags (set before the mod loads, like the real command line).
- **Identity across games**: guest entity indexes start at 1000 (`index_base`), so indexes never accidentally match.

### Faithful vs stubbed
Faithful: Vector/QAngle math (Source axis conventions), entity iteration order/`Next` after `Kill`, attributes,
think scheduling, parenting, ref/stamp logic (it is the mod's own code), `amp_w`/`amp_s` batching limits (24 entries,
480 chars and 60 words, as the launcher now sends them), the console tokenizer, listener registration.
Shallow or stubbed: physics (nothing moves unless a test calls `set_origin`/`set_velocity`; `GetPhysVelocity`
returns `_vel`; `DisableMotion` just sets `_frozen`); `TraceLine/TraceHull` (never hit, unless `F.floor = z`);
NPC AI, animation (`GetCycle`, graph params stored, `ScriptLookupAttachment` returns 1), particles, sounds, debug
draw, Panorama panels, `SetParent` does not move children, attachments, bone merge, `SetOrigin` on a parent does not
move children, `Convars:Get*` read `F.convars` (nil if unset), `Precache*` no-ops, `point_clientui_world_text_panel`
is an ordinary entity, `DoIncludeScript` always loads from the repo vscripts folder.

## Harness (harness.py)
- `Scenario().add(class, key=, name=, origin=, model=, **kv).place_player("host"|"guest", (x,y,z))`: entities spawned
  in both games BEFORE the mod loads, in the same order (like map entities; `World.Start` stamps them).
- `Session(scenario, novr=False, hook=None, latency=0.0, cmdline=())`: builds host (id 1) and guest (id 2), loads `main.lua`
  (what `skill_manifest.cfg` does), steps until both say ready, then `apply_mp_config` (mirror of
  `Session.ApplyMpConfig`: `amp_cfg me/mp/role/id`, `amp_p`). `Session.step(n)`, `run(seconds)`.
- Relay (`Session._collect`): each frame, `[AMP]w <payload>` from one game becomes `amp_w ~ <fromId> <payload>` in the
  other (batched like `FlushWorld`); `[AMP]s <rest>` becomes `amp_s <fromId> <rest>`. Not modelled: the launcher's
  `Clean.*` validation, rate limits, journal, host re-broadcast to a third player, zones/level changes, saves/resync.
  `hook(msg)` can inspect/drop (`return False`). `Session.messages` is the log; `sent(src, kind)` filters it;
  `inject(dst, from_id, "pg <ref>")` delivers a hand-made message.
- Game helpers: `spawn`, `e(key)`, `valid`, `origin`, `set_origin`, `set_velocity`, `frozen`, `parent`,
  `teleport_player`, `hand(i)`, `ref_of(e)` / `resolve(ref)` (`AMP.World.RefOf/Resolve`), `same(a, b)`
  (Lua identity; Python `==` on two proxies of one table is False), `lua.eval/execute`, `G[...]` globals, `A` (= `AMP`).
  Call entity methods as `e.Kill(e)` from Python (lupa does not bind self).

## Adding a scenario
1. Build entities with `Scenario().add(...)`; place the guest near the action (`place_player("guest", ...)`).
2. `s = Session(sc)`, `s.run(1.0)` (lets scanners notice items and props).
3. Act in ONE game the way the engine would (`Kill` an item, `set_origin` + `set_velocity` a prop each frame, `fire_event`
   for HL:Alyx events, `fire_output` for triggers), or `inject` a message.
4. `s.run(...)` or `run_until(...)`, then assert on the other game's entities and `s.sent(...)`; end with `s.errors() == {}`.
5. Known bug: assert the CORRECT behavior and mark it `@known_bug("<finding>", "why")`.
Check event fields and entity classes against the game files (`devtools/vpkgrep.py`), not memory. For a map
moment, take positions, sizes and wiring from `devtools/ents.py` (`russell_lab_session` in test_world.py is the
Russell's lab entrance built that way).

## Known limitations
- Item "held / pocketed" in VR is simulated with events (`physgun_pickup`, `item_pickup`, `item_released`,
  `player_stored_item_in_itemholder`, `grabbity_glove_catch`) and optional parenting to a hand; how the real game
  parents held items is unverified (see `docs/agent/VR_FACTS.md`).
- The launcher (C#) isn't covered here. See CLAUDE.md for checking it by loading the built exe.
- `FireOutput` calls redirected hooks synchronously; the real engine's run later. Map connections, where the trapping
  happens, exist only if a test adds `F.connect`. `Disable`, `Lock` and the like are only counted, not done.
- No save and load: what persists in a save (attributes, `DisableMotion`, parenting) is never exercised.
- No touch simulation: triggers never fire on their own when a player walks in, so native against replayed isn't tested.
- Events always fire, and on time: no "event never came" or "a frame late" unless a test leaves it out.
- The relay always delivers: a message the launcher's validation or rate limits would drop still arrives.
- Timers: the mod's World scans use `Time()`; step size 1/30 s is coarser than a 90 Hz VR frame.
- A fix that works here still needs the user's two-headset LAN session.
