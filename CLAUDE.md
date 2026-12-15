# AlyxMP: co-op multiplayer mod for Half-Life: Alyx

This is **github.com/pandyssia/AlyxMP**, the user's fork for VR co-op development. It's based on
github.com/Requiem-Software/AlyxMP (GPL-3.0, upstream author "Hiorac") v0.6.2, commit 8468542.
- Remotes: `origin` = pandyssia/AlyxMP (push here), `upstream` = Requiem-Software/AlyxMP (read only; contribute
  there through PRs only if the user asks).
- Branch: `main`. Commit only when the user asks. Commits are authored as
  `pandyssia <pandyssia@users.noreply.github.com>` (the repo has no git identity configured: pass it with `-c`);
  never put the user's real email, user folder path, or player and PC names from their logs into the repo.
- The fork shows its version as `0.6.2-vr` (`ModFiles.Label`); update checks still use `ModFiles.Version`.
  The launcher's updater checks **this fork's** releases (`Updater.cs`), so an upstream release never replaces
  the fork's fixes.

## Read first
- `docs/VR_IMPROVEMENT_PLAN.md`: the user's agreed plan. "Where it stands" maps each of their reports to its cause
  and status; findings C1-C4, H1-H6, M1-M6, L1-L3; phases; what's built and what each still needs confirmed in
  VR; the two-headset sessions; the four-stage work order. Work in that order unless the user says otherwise.
- `docs/agent/ARCHITECTURE.md`: data path, files, TCP protocol, `[AMP]` verbs, `amp_*` commands, world-sync
  model, session behaviors, tuning constants.
- `docs/agent/VR_FACTS.md`: what breaks in VR, the bugs found and their status, HL:Alyx VR game events with their
  fields, what the sessions taught, how to read game files and map entities.
- `docs/agent/GAME_REFERENCE.md`: the HL:Alyx scripting API, the full game event list with fields, console
  commands, VR specifics and engine quirks, each tagged with its source. Look things up here before guessing.
- `docs/agent/SCRIPTED_MOMENTS.md`: every trigger in the campaign that closes something behind a player, and every
  interactable that locks itself once done (from the map data).
- `docs/agent/BLOCKERS.md`: everything that can stand in a player's way, what was wrong and why the rest is fine.
  `devtools/scan_blockers.py` finds it and prints only what isn't handled or listed there; a clean run prints counts.
- `docs/agent/REVIEW_2026-12.md`: a full code review (December 2026), a snapshot; the plan says which findings are
  still open.

## The user's setup
- Two players, **both in VR, on LAN. No NoVR.** Desktop or VR UI work should assume the player may have the
  headset on; the launcher is reached through SteamVR's desktop view (opening the dashboard pauses the game).
- They can't test alone (two people, two headsets). Their sessions are normal play with **Debug log** on; they
  send the folders **Save logs** makes (host on this PC's desktop, guest on a network share). Read both logs, then
  fix the general cause. Batch fixes so one session confirms several. Checklist: `docs/PLAYTEST.md`.
- What they've reported, and where each stands: the plan's "Where it stands". Their choices so far: **supplies
  (ammo, resin, health pens, grenades) are each player's own** (2026-12-14, replacing "resin stays shared"): never
  synced, neither taken nor moved (`W.ownItem`); supply crates still break for everyone, and a live grenade is only
  shown to the others (`gn`/`gx`, no damage). **No text in VR except player names** (decided 2026-12-15): don't add
  in-game messages; show state with color or objects instead. **A guest doesn't keep any of their own items through loads of the host's
  save** (decided 2026-12-14): health, ammo, resin, upgrades and pockets all follow the host's save. Keeping
  upgrades alone gave free upgrades (the host's save refunds the resin spent), and pockets must never be touched.

## This machine
- HL:Alyx: `D:\SteamLibrary\steamapps\common\Half-Life Alyx`. The user installs builds themselves with
  `dist\AlyxMP-Setup.exe`; don't assume the game folder holds the current build.
- NoVR is **not** installed. The .NET 10 SDK is at `C:\Program Files\dotnet` (a shell may need it added to PATH).
  `build.ps1` builds the launcher and installer (the launcher alone:
  `dotnet build src\Launcher\Launcher.csproj -c Release -o build\launcher`). Python 3.14 is available. `gh` is
  not installed.
- Shell: Windows; PowerShell is primary.

## Working rules
- Lua changes take effect when copied into the game folder and reloaded (map change, or
  `script_reload_code alyxmp/main`). Launcher changes need a rebuild. Rebuild the installer after any change the
  user will play, so `dist\AlyxMP-Setup.exe` matches the code.
- Nothing can be tested in VR from here. Every behavior change needs the user's two-headset LAN session; say so
  instead of claiming a fix works.
- Keep the security invariant: peer data reaches other games' consoles only through `Clean.*` validation in
  `src/Launcher/Wire.cs`. Never forward raw text. A new world message kind needs a `Clean.GuestWorld` case.
- The game console drops commands over ~512 characters and cuts them past 64 words: the launcher keeps `amp_w`
  batches under 480 and 60 (`Session.MaxConsoleChars/MaxConsoleWords`).
- This build is VR-only at the surface (no NoVR install option, no NoVR or Windowed checkbox, always launches in
  VR). The NoVR code underneath (Lua, ModFiles, Session) is kept on purpose: keep it working when changing shared
  paths (for example, keep the `picked_up` check alongside the VR checks).
- Bump `A.PROTO` (main.lua) and `Session.Proto` together when the protocol changes (now 7).
- Check entity classes, models, outputs and event fields against the game's files (`devtools/vpkgrep.py`) rather
  than guessing. `devtools/ents.py` dumps a map's entities and outputs. `alyxmp/trigger_rules.lua` (the ambush
  triggers that fire for everyone at once) is generated: rerun `devtools/gen_trigger_rules.py` after a game
  update instead of editing it. After a game update, or a change to what the mod shares, run
  `devtools/scan_blockers.py` too.
- The user's reports are examples, not the full list: fix the general cause and check the whole campaign (the
  map data) for the same pattern.

## Releasing (none published yet)
The launcher's updater (`Updater.cs`) reads pandyssia/AlyxMP's GitHub releases. It skips drafts and
prereleases, parses the tag as a version, offers it only if it's newer than `ModFiles.Version`, and only
installs an asset named exactly `AlyxMP-Setup.exe` downloaded from this repo (checked against GitHub's SHA-256
digest). To publish a fork release:
1. Bump the version in all four places together: `ModFiles.Version` (src/Common/ModFiles.cs), `A.VERSION`
   (main.lua), `<Version>` in src/Launcher/Launcher.csproj and src/Installer/Installer.csproj. A release tagged
   `v0.6.2` would never be offered, since installs already report 0.6.2.
2. `build.ps1`, then attach `dist\AlyxMP-Setup.exe` to a release tagged `v<version>` on pandyssia/AlyxMP.
   `gh` isn't installed here, so the user creates the release on github.com (ask first: it's public).
- Joining only checks the protocol, not the mod version, so bump the protocol when a change breaks compatibility.
- Upstream's releases are never offered: pull upstream changes in by merging `upstream/main`.

## Git notes
- Write commit messages to a file in the scratchpad and use `git commit -F <file>`: piping a PowerShell
  here-string to `git commit -F -` gets the text taken as pathspecs.
- `git push` works here with the user's stored GitHub sign-in (Git Credential Manager).

## Launch options and settings
The launcher starts the game itself (`steam -applaunch`) and logs the arguments it launched with
(`Settings.LaunchExtras`). Anything beyond the Game box goes in `%APPDATA%\AlyxMP\settings.txt` as `extra=...`;
on load, `-ampdebug`/`-condebug` found there are moved into the Debug log checkbox, and `-amplan` becomes LAN On.
- **Debug log** (`Settings.DebugLog`, key `debuglog`) = `-ampdebug -condebug`: `[AMPDBG]` lines for everything the
  world sync does, the console written to `game\hlvr\console.log` (appended across launches, lines prefixed
  `MM/DD HH:MM:SS`). **Save logs** (`MainForm.SaveLogs`) copies it, without the HP Reverb controller spam
  (`NoisyConsoleLine`), and the launcher's log (`%APPDATA%\AlyxMP\launcher.log`) to `Desktop\AlyxMP logs\<date>_<host|guest>_<name>\`.
- **Reading the logs:** look for `MARK` first (the launcher's **Mark problem** button), check `build=` is the same in
  both, then follow the event: "tracing a report through the logs" in ARCHITECTURE.md. Development runs of the launcher
  should set `ALYXMP_LOG` to another file.
- **LAN: Auto/On/Off** (`Settings.LanMode`, key `lanmode`) switches LAN timing in the running game with
  `amp_cfg lan 1/0` (main.lua `timing()`, world.lua `propTiming()`). Auto (`Session.UpdateLan`/`NextLan`): on after
  3 ticks with every guest's ping under 15 ms, off after 3 over 30 ms or unknown. The host decides and tells its
  guests (`Msg.Lan`). `-amplan` forces LAN timing on in the game.
- `-novr` makes the mod treat the game as NoVR (`IS_VR` in main.lua), including the game's built-in fake-VR mode.

## Testing without the game
`devtools/luatest/` runs the real, unmodified mod Lua (Lua 5.1 via lupa) in two connected games (host id 1, guest
id 2, both VR) against a fake HL:Alyx engine, with a launcher-style relay. Run it after any Lua change:
`devtools\luatest\run.ps1` (creates the venv on first use) or
`devtools\luatest\.venv\Scripts\python -I devtools\luatest\run_tests.py`. 171 tests pass; no known-bug (`xfail`)
markers are left. For a new fix, write a test that fails on the old code and passes on the new.
- world.lua's main chunk is at Lua 5.1's 200-locals limit: put new helpers in a table (`HK`, `W`), not new
  top-level locals. main.lua code above a local's definition reaches it through `A` (for example
  `A.WeaponFromName`).
- `Scenario.add(..., mins="x y z", maxs="x y z")` gives an entity a real volume (triggers); `russell_lab_session`
  in test_world.py is the lab entrance built from the map data. Entities that need output hooks must come from
  the `Scenario` (hooked at load), not `spawn` later. `Session(cmdline=["-amplan"])` passes launch options.
- Launcher changes can be checked without the game: build, then load `build\launcher\AlyxMP.exe` by reflection in
  PowerShell to call `Clean`/`Lan`/`MainForm` methods, or show `MainForm` off-screen and `DrawToBitmap` it to check
  the layout (don't let it reach `Shown` on screen: that starts the update check).
- This checks mod logic only: the fake engine is not the real one, so it never replaces the two-headset session.
  How to write scenarios and what the fake stubs: `devtools/luatest/README.md`.
