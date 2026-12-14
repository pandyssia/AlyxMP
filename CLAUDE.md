# AlyxMP: co-op multiplayer mod for Half-Life: Alyx

This is a local clone of github.com/Requiem-Software/AlyxMP (GPL-3.0, upstream author "Hiorac"), v0.6.2 at
commit 8468542. Changes here are local; contribute upstream through PRs only if the user asks.

## Read first
- `docs/agent/ARCHITECTURE.md`: data path, files, TCP protocol, `[AMP]` verbs, `amp_*` commands, world-sync
  model, session behaviors, tuning constants.
- `docs/agent/VR_FACTS.md`: what breaks in VR (NoVR-only code paths), confirmed bugs, HL:Alyx VR game events
  with their fields, how to read game files.
- `docs/VR_IMPROVEMENT_PLAN.md`: the user's agreed plan (findings C1-C4, H1-H6, M1-M6, L1-L3; phases 0-16;
  the four-stage work order). Work in that order unless the user says otherwise.

## The user's setup
- Two players, **both in VR, on LAN. No NoVR.** Desktop or VR UI work should assume the player may have the
  headset on; the launcher is reached through SteamVR's desktop view.
- Problems they've seen: trapped behind scripted doors and sequences, health station working only for the host,
  pickup duplication that seems random, and wrist pockets that disappeared for good a few levels in.
- They want: low latency on LAN (bandwidth isn't a concern), finding LAN games automatically, and launcher
  buttons for resync and teleport (console commands can't be reached from VR).

## This machine
- HL:Alyx: `D:\SteamLibrary\steamapps\common\Half-Life Alyx`. AlyxMP is installed there (launcher in `AlyxMP\`,
  Lua in `game\hlvr\scripts\vscripts\alyxmp\`, hook in `game\hlvr\cfg\skill_manifest.cfg`). The installed Lua
  matches this repo except for line endings.
- NoVR is **not** installed. The .NET 10 SDK (10.0.405) is installed at `C:\Program Files\dotnet`; a shell started
  before it was installed may need that folder added to PATH. `build.ps1` builds the launcher and installer (the
  launcher alone: `dotnet build src\Launcher\Launcher.csproj -c Release -o build\launcher`). Python 3.14 is
  available. `gh` is not installed.
- Shell: Windows; PowerShell is primary.

## Working rules
- Lua changes take effect when copied into the game folder above and reloaded (map change, or
  `script_reload_code alyxmp/main`). Launcher changes need a rebuild.
- Nothing can be tested in VR from here. Every behavior change needs the user's two-headset LAN session; say so
  instead of claiming a fix works.
- Keep the security invariant: peer data reaches other games' consoles only through `Clean.*` validation in
  `src/Launcher/Wire.cs`. Never forward raw text.
- This build is VR-only at the surface: setup no longer offers to install NoVR, and the launcher has no NoVR or
  Windowed checkbox and always starts the game in VR. The NoVR code underneath (Lua, ModFiles, Session) is
  kept on purpose.
- Keep NoVR working when changing shared paths (for example, keep the `picked_up` check alongside new VR checks).
- Bump `A.PROTO` (main.lua) and `Session.Proto` together when the protocol changes.
- Check entity classes, outputs and event fields against the game's files (`devtools/vpkgrep.py`) rather than
  guessing.

## Launch options the mod reads (Steam > HL:Alyx > Properties > Launch options)
- `-ampdebug`: `[AMPDBG]` lines for everything the world sync does. Add `-condebug` to write the console to a file.
- `-amplan`: LAN timing (see main.lua `LAN`, world.lua `LAN`).
- `-novr` makes the mod treat the game as NoVR (`IS_VR` in main.lua), including the game's built-in fake-VR mode.

The user's sessions are "play normally with logging, send logs", not step-by-step tests: batch fixes so one
session confirms several. Checklist: `docs/PLAYTEST.md`.

## Testing without the game
`devtools/luatest/` runs the real, unmodified mod Lua (Lua 5.1 via lupa) in two connected games (host id 1, guest
id 2, both VR) against a fake HL:Alyx engine, with a launcher-style relay. Run it after any Lua change:
`devtools\luatest\run.ps1` (creates the venv on first use) or
`devtools\luatest\.venv\Scripts\python -I devtools\luatest\run_tests.py`. Known bugs from
`docs/VR_IMPROVEMENT_PLAN.md` are written as `xfail` tests; when a fix makes one XPASS, remove its marker.
C1, C2, C3 and H4 are fixed (see "Fix status" in the plan); none have known-bug markers left.
This checks mod logic only: the fake engine is not the real one, so it never replaces the two-headset LAN session.
How to write scenarios and what the fake stubs: `devtools/luatest/README.md`.
