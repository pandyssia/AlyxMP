# AlyxMP: co-op multiplayer mod for Half-Life: Alyx

This is **github.com/pandyssia/AlyxMP**, the user's fork for VR co-op development. It's based on
github.com/Requiem-Software/AlyxMP (GPL-3.0, upstream author "Hiorac") v0.6.2, commit 8468542.
- Remotes: `origin` = pandyssia/AlyxMP (push here), `upstream` = Requiem-Software/AlyxMP (read only; contribute
  there through PRs only if the user asks).
- Branch: `main`. Commit only when the user asks. Commits are authored as
  `pandyssia <pandyssia@users.noreply.github.com>` (the repo has no git identity configured: pass it with `-c`);
  never put the user's real email, user folder path, or player and PC names from their logs into the repo.
- The fork shows its version as `0.6.2-vr` (`ModFiles.Label`); update checks use `ModFiles.Version` and look at
  **this fork's** releases (`Updater.cs`), so an upstream release never replaces the fork's fixes.

## Docs: what's where
Each fact has one home; link to it instead of repeating it. All but README.md and PLAYTEST.md are written for agents: keep
them dense, greppable (real symbol names) and free of history that git already has.

Read first:
- `docs/VR_IMPROVEMENT_PLAN.md`: each of the user's reports with its cause and status, their decisions, what the next
  session must confirm, findings (C1, H1..., and the code review's), the four-stage work order and the open work by phase. Work in that order
  unless the user says otherwise.
- `docs/agent/ARCHITECTURE.md`: how everything works: data path, files, TCP protocol, `[AMP]` verbs, `amp_*` commands,
  world sync and its per-map tables, session behaviors, tracing a report through the logs, tuning constants.
- `docs/agent/VR_FACTS.md`: what's different in VR, what goes wrong between two worlds, what the sessions taught about
  the engine, what's assumed but unconfirmed, notes on the VR game events, how to read game files and map entities.

Look up when needed:
- `docs/agent/GAME_REFERENCE.md`: the scripting API, all game events, console commands, engine quirks, with sources.
  Check here before guessing.
- `docs/agent/SCRIPTED_MOMENTS.md`: every trigger in the campaign that closes something behind a player, and every
  interactable that locks itself once done (from the map data).
- `docs/agent/BLOCKERS.md`: everything that can stand in a player's way, what was wrong and why the rest is fine.
  `devtools/scan_blockers.py` reads it: keep the `## <map>` headings and the names in the tables' first column.
- `docs/PLAYTEST.md`: the players' checklist for a session. `devtools/luatest/README.md`: the test harness.

## The user's setup
- Two players, **both in VR, on LAN. No NoVR.** Desktop or VR UI work should assume the player may have the
  headset on; the launcher is reached through SteamVR's desktop view (opening the dashboard pauses the game).
- They can't test alone (two people, two headsets). Their sessions are normal play with **Debug log** on; they
  send the folders **Save logs** makes (host on this PC's desktop, guest on a network share). Read both logs, then
  fix the general cause. Batch fixes so one session confirms several.
- Their decisions (reasons in the plan):
  - **Supplies (ammo, resin, health pens, grenades) are each player's own:** never synced, neither taken nor moved
    (`W.ownItem`). Supply crates still break for everyone, and a live grenade is only shown to the others (no damage).
  - **No text in VR except player names.** Don't add in-game messages; show state with color or objects instead.
  - **A guest doesn't keep any of their own items through loads of the host's save:** health, ammo, resin, upgrades and
    pockets all follow the host's. Pockets must never be touched by a restore.

## This machine
- HL:Alyx: `D:\SteamLibrary\steamapps\common\Half-Life Alyx`. The user installs builds themselves with
  `dist\AlyxMP-Setup.exe`; don't assume the game folder holds the current build. NoVR is **not** installed.
- The .NET 10 SDK is at `C:\Program Files\dotnet` (a shell may need it added to PATH). Python 3.14 is available. `gh` is
  not installed. Shell: Windows; PowerShell is primary.
- `build.ps1` builds the launcher and installer (and clears `src\Installer\obj`, or stale Lua could be embedded). The
  launcher alone: `dotnet build src\Launcher\Launcher.csproj -c Release -o build\launcher`.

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
- Bump `A.PROTO` (main.lua) and `Session.Proto` together when a change breaks compatibility (now 7).
- The user's reports are examples, not the full list: fix the general cause and check the whole campaign (the
  map data) for the same pattern.
- Check entity classes, models, outputs and event fields against the game's files (`devtools/vpkgrep.py`,
  `devtools/ents.py` for a map's entities and outputs) rather than guessing. Wiring that looks fine isn't enough: check
  what the mod does with each object in the chain.
- `alyxmp/trigger_rules.lua` (the ambush triggers that fire for everyone at once) is generated: after a game update rerun
  `devtools/gen_trigger_rules.py` instead of editing it; the same for `alyxmp/exit_volumes.lua` and
  `devtools/gen_exit_volumes.py`. After a game update, or a change to what the mod shares, run
  `devtools/scan_blockers.py` too: a clean run prints only counts.

## Launch options and settings
The launcher starts the game itself (`steam -applaunch`) and logs the arguments it launched with
(`Settings.LaunchExtras`). Anything beyond the Game box goes in `%APPDATA%\AlyxMP\settings.txt` as `extra=...`;
on load, `-ampdebug`/`-condebug` found there are moved into the Debug log checkbox, and `-amplan` becomes LAN On.
- **Debug log** (`Settings.DebugLog`, key `debuglog`) = `-ampdebug -condebug`: `[AMPDBG]` lines for everything the
  world sync does, the console written to `game\hlvr\console.log` (appended across launches, lines prefixed
  `MM/DD HH:MM:SS`). **Save logs** (`MainForm.SaveLogs`) copies it, without the HP Reverb controller spam
  (`NoisyConsoleLine`), and the launcher's log (`%APPDATA%\AlyxMP\launcher.log`) to
  `Desktop\AlyxMP logs\<date>_<host|guest>_<name>\`.
- **Reading the logs:** look for `MARK` first (the launcher's **Mark problem** button), check `build=` is the same in
  both, then follow the event: "Tracing a report through the logs" in ARCHITECTURE.md. Development runs of the launcher
  should set `ALYXMP_LOG` to another file.
- **LAN: Auto/On/Off** (`Settings.LanMode`, key `lanmode`) switches LAN timing in the running game; `-amplan` forces it.
- `-novr` makes the mod treat the game as NoVR (`IS_VR` in main.lua), including the game's built-in fake-VR mode.

## Testing without the game
`devtools/luatest/` runs the real, unmodified mod Lua (Lua 5.1 via lupa) in two connected games (host id 1, guest
id 2, both VR) against a fake HL:Alyx engine, with a launcher-style relay. Run it after any Lua change:
`devtools\luatest\run.ps1` (creates the venv on first use) or
`devtools\luatest\.venv\Scripts\python -I devtools\luatest\run_tests.py`. 251 tests pass; no known-bug (`xfail`)
markers are left. For a new fix, write a test that fails on the old code and passes on the new.
- world.lua's main chunk is at Lua 5.1's 200-locals limit: put new helpers in a table (`HK`, `W`), not new
  top-level locals. main.lua code above a local's definition reaches it through `A` (for example
  `A.WeaponFromName`).
- How to write scenarios and what the fake stubs: `devtools/luatest/README.md`. It checks mod logic only, so it never
  replaces the two-headset session.
- Launcher changes can be checked without the game: build, then load `build\launcher\AlyxMP.exe` by reflection in
  PowerShell to call `Clean`/`Lan`/`MainForm` methods, or show `MainForm` off-screen and `DrawToBitmap` it to check
  the layout (don't let it reach `Shown` on screen: that starts the update check).

## Releasing (none published yet)
The updater (`Updater.cs`) reads pandyssia/AlyxMP's GitHub releases. It skips drafts and prereleases, parses the tag as a
version, offers it only if it's newer than `ModFiles.Version`, and only installs an asset named exactly
`AlyxMP-Setup.exe` downloaded from this repo (checked against GitHub's SHA-256 digest). To publish:
1. Bump the version in all four places together: `ModFiles.Version` (src/Common/ModFiles.cs), `A.VERSION`
   (main.lua), `<Version>` in src/Launcher/Launcher.csproj and src/Installer/Installer.csproj. A release tagged
   `v0.6.2` would never be offered, since installs already report 0.6.2.
2. `build.ps1`, then attach `dist\AlyxMP-Setup.exe` to a release tagged `v<version>` on pandyssia/AlyxMP. The user
   creates the release on github.com (ask first: it's public).
- Joining only checks the protocol, not the mod version (different builds only get a warning).
- Upstream's releases are never offered: pull upstream changes in by merging `upstream/main`.

## Git notes
- Write commit messages to a file in the scratchpad and use `git commit -F <file>`: piping a PowerShell
  here-string to `git commit -F -` gets the text taken as pathspecs.
- `git push` works here with the user's stored GitHub sign-in (Git Credential Manager).
