# AlyxMP: co-op multiplayer mod for Half-Life: Alyx

This is **github.com/pandyssia/AlyxMP**, the user's fork for VR co-op development. It's based on
github.com/Requiem-Software/AlyxMP (GPL-3.0, upstream author "Hiorac") v0.6.2, commit 8468542.
- Remotes: `origin` = pandyssia/AlyxMP (push here), `upstream` = Requiem-Software/AlyxMP (read only; contribute
  there through PRs only if the user asks).
- Branch: `main`. Commit only when the user asks. Commits are authored as
  `pandyssia <pandyssia@users.noreply.github.com>` (the repo has no git identity configured: pass it with `-c`);
  never put the user's real email in a commit.
- The fork shows its version as `0.6.2-vr` (`ModFiles.Label`); update checks still use `ModFiles.Version`.
  The launcher's updater checks **this fork's** releases (`Updater.cs`), so an upstream release never replaces
  the fork's fixes.

## Read first
- `docs/agent/ARCHITECTURE.md`: data path, files, TCP protocol, `[AMP]` verbs, `amp_*` commands, world-sync
  model, session behaviors, tuning constants.
- `docs/agent/VR_FACTS.md`: what breaks in VR (NoVR-only code paths), confirmed bugs, HL:Alyx VR game events
  with their fields, how to read game files.
- `docs/agent/GAME_REFERENCE.md`: the HL:Alyx scripting API (functions and class methods from Valve's wiki), the
  full game event list with fields (from the game's files), console commands, VR specifics and engine quirks, each
  tagged with its source. Look things up here before guessing an API.
- `docs/agent/REVIEW_2026-12.md`: a full code and feature review (22 bugs by severity); its header says which are
  fixed. The open ones are the next work after the user's first session.
- `docs/VR_IMPROVEMENT_PLAN.md`: the user's agreed plan (findings C1-C4, H1-H6, M1-M6, L1-L3; phases 0-16;
  the four-stage work order). Work in that order unless the user says otherwise.

## The user's setup
- Two players, **both in VR, on LAN. No NoVR.** Desktop or VR UI work should assume the player may have the
  headset on; the launcher is reached through SteamVR's desktop view.
- Problems they've seen: trapped behind scripted doors and sequences, health station working only for the host,
  pickup duplication that seems random, and wrist pockets that disappeared for good a few levels in.
  Specific spots they named: Russell's lab entrance (button, lockers close behind the host), the gravity glove
  room door, and a crank-driven roller door the second player couldn't open. Fixes for all but the health
  station are built (plan, "Fix status"); the station needs a session's debug log first.
- They want: low latency on LAN (bandwidth isn't a concern), finding LAN games automatically, and launcher
  buttons for resync and teleport (console commands can't be reached from VR). All three are built (LAN timing
  switched on automatically from the measured ping: the launcher's LAN: Auto/On/Off button), plus Debug log /
  Save logs for their sessions. First two-headset session: 2026-12-14 (plan, "First two-headset session"):
  LAN list, auto LAN, Debug log/Save logs, batteries, puzzles and stations worked; Go to them (paused by the
  dashboard) and floating crates were fixed after it, untested. Second session the same day: Go to them worked; the fixes for its findings
  (plan, "Second two-headset session") are untested.
- They can't test alone (two people, two headsets). Their sessions are normal play with logging on.

## This machine
- HL:Alyx: `D:\SteamLibrary\steamapps\common\Half-Life Alyx`. AlyxMP is installed there (launcher in `AlyxMP\`,
  Lua in `game\hlvr\scripts\vscripts\alyxmp\`, hook in `game\hlvr\cfg\skill_manifest.cfg`). The installed Lua
  matches upstream v0.6.2, not this fork, until the user runs the fork's `dist\AlyxMP-Setup.exe`.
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
  guessing. For what a map's doors, buttons and triggers are wired to, `devtools/ents.py` dumps a map's entities
  and outputs (see VR_FACTS.md "Map entities"); `docs/agent/SCRIPTED_MOMENTS.md` lists every trigger that closes
  something behind a player and every interactable that locks itself once done. `alyxmp/trigger_rules.lua` (the
  ambush triggers that fire for everyone at once) is generated: rerun `devtools/gen_trigger_rules.py` after a game
  update instead of editing it.
- The user's reports are examples, not the full list: fix the general cause and check the whole campaign
  (the map data) for the same pattern.

## Releasing (none published yet)
The launcher's updater (`Updater.cs`) reads pandyssia/AlyxMP's GitHub releases. It skips drafts and
prereleases, parses the tag as a version, offers it only if it's newer than `ModFiles.Version`, and only
installs an asset named exactly `AlyxMP-Setup.exe` downloaded from this repo (checked against GitHub's SHA-256
digest). So to publish a fork release:
1. Bump the version in all four places together: `ModFiles.Version` (src/Common/ModFiles.cs), `A.VERSION`
   (main.lua), `<Version>` in src/Launcher/Launcher.csproj and src/Installer/Installer.csproj. A fork release
   tagged `v0.6.2` would never be offered, since installs already report 0.6.2. `ModFiles.Label` adds `-vr`.
2. `build.ps1`, then attach `dist\AlyxMP-Setup.exe` to a release tagged `v<version>` on pandyssia/AlyxMP.
   `gh` isn't installed here, so the user creates the release on github.com (ask first: it's public).
- Joining only checks the protocol (`Session.Proto`), not the mod version: players on different builds with the
  same protocol can join each other, so bump `Proto`/`A.PROTO` when a change breaks compatibility.
- Upstream's own releases are never offered (different repo), so the fork has to pull in upstream changes by
  merging `upstream/main` itself.

## Git notes
- Write commit messages to a file in the scratchpad and use `git commit -F <file>`: piping a PowerShell
  here-string to `git commit -F -` gets the text taken as pathspecs.
- `git push` works here with the user's stored GitHub sign-in (Git Credential Manager).

## Launch options the mod reads
The launcher starts the game itself (`steam -applaunch`) and logs the arguments it launched with. Its Game box
has a checkbox for Debug log (`Settings.DebugLog`, key `debuglog`; `Settings.LaunchExtras` builds the arguments).
Anything else goes in `%APPDATA%\AlyxMP\settings.txt` as `extra=...`; on load, `-ampdebug`/`-condebug` found there
are moved into the checkbox, and `-amplan` becomes LAN mode On.
- `-ampdebug -condebug` (**Debug log**): `[AMPDBG]` lines for everything the world sync does; `-condebug` writes
  the console to `console.log`. **Save logs** (`MainForm.SaveLogs`) copies the newest `console.log` under the game
  folder (`FindConsoleLog`; confirmed: `game\hlvr\console.log`, appended across launches) and the launcher's log to
  `Desktop\AlyxMP logs\<date>_<host|guest>_<name>\`.
- **LAN mode** is not a launch option any more: the launcher switches LAN timing in the running game with
  `amp_cfg lan 1/0` (main.lua `timing()`, world.lua `propTiming()`). The Game box's **LAN: Auto/On/Off** button
  (`Settings.LanMode`, key `lanmode`); Auto is `Session.UpdateLan`/`NextLan`: on after 3 ticks with every guest's
  ping under 15 ms, off after 3 over 30 ms or unknown. A host in LAN mode also takes 360 world messages/s from a
  guest. `-amplan` still forces LAN timing on in the game.
- `-novr` makes the mod treat the game as NoVR (`IS_VR` in main.lua), including the game's built-in fake-VR mode.

The user's sessions are "play normally with logging, send logs", not step-by-step tests: batch fixes so one
session confirms several. Checklist: `docs/PLAYTEST.md`.

## Testing without the game
`devtools/luatest/` runs the real, unmodified mod Lua (Lua 5.1 via lupa) in two connected games (host id 1, guest
id 2, both VR) against a fake HL:Alyx engine, with a launcher-style relay. Run it after any Lua change:
`devtools\luatest\run.ps1` (creates the venv on first use) or
`devtools\luatest\.venv\Scripts\python -I devtools\luatest\run_tests.py`. Known bugs from
`docs/VR_IMPROVEMENT_PLAN.md` are written as `xfail` tests; when a fix makes one XPASS, remove its marker.
C1, C2, C3 and H4 are fixed (see "Fix status" in the plan); none have known-bug markers left. 75 tests pass.
world.lua's main chunk is at Lua 5.1's 200-locals limit: put new helpers in a table (`HK`, `W`), not new
top-level locals.
`Scenario.add(..., mins="x y z", maxs="x y z")` gives an entity a real volume (triggers); `russell_lab_session`
in test_world.py is the lab entrance built from the map data.
`Session(cmdline=["-amplan"])` passes launch options to the fake games.

Launcher changes can be checked here without the game: build, then load `build\launcher\AlyxMP.exe` by
reflection in a PowerShell script to call `Lan`'s methods, or show `MainForm` off-screen and `DrawToBitmap`
it to check the layout (don't let it reach `Shown` on screen: that starts the update check).
This checks mod logic only: the fake engine is not the real one, so it never replaces the two-headset LAN session.
How to write scenarios and what the fake stubs: `devtools/luatest/README.md`.
