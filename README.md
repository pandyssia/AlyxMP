<p align="center">
  <img src="docs/trailer.webp" alt="Alyx Multiplayer trailer: two players together in Half-Life: Alyx" width="100%">
</p>

# Alyx Multiplayer: VR co-op fork

Play Half-Life: Alyx through the story together, **in VR, on your home network**.

This is a fork of [Alyx Multiplayer](https://github.com/Requiem-Software/AlyxMP) by Hiorac (v0.6.2), reworked
for two or more players who all wear a headset and play on the same LAN. The original also supports playing
without a headset through HLA NoVR; this fork drops that option and fixes what goes wrong in VR.

> **Status: in development.** The fixes below pass automated tests that run the mod's scripts against a fake
> game, but most of them haven't been played in VR yet. See [docs/PLAYTEST.md](docs/PLAYTEST.md) to help
> test, and [docs/VR_IMPROVEMENT_PLAN.md](docs/VR_IMPROVEMENT_PLAN.md) for what's done and what's next.

## What's different from the original

**Fixes for VR**
- **Wrist pockets no longer disappear.** Another player picking up their copy of an item could delete the one in
  your wrist pocket or hand, which broke the pocket for good. Items you hold or pocket are now left alone.
- **No more getting trapped behind scripted doors.** When one player sets off a scripted sequence, it now waits
  in the other players' games until they get there, instead of playing (and closing the door) wherever they are.
- **Pickups sync more reliably.** Items pulled with the gravity gloves and grenades you throw are now removed
  for everyone, which cuts down on duplicates.
- **Quest items in VR.** When one player picks up a battery, keycard or health station vial, everyone else gets
  their own copy in front of them.
- Story triggers the level creates later on now sync too.

**For LAN play**
- **Games on your network:** hosts show up in the launcher automatically. Double-click to join, no address to
  type.
- **LAN mode** (`-amplan`): other players are shown closer to live, with more frequent updates.
- **Buttons instead of console commands**, since you can't type in a headset: **Go to them**, **Bring here**,
  **I'm stuck**, **Save now**, **Bring everyone here**, **Restart checkpoint**.

**Other**
- Setup no longer installs HLA NoVR, and the launcher always starts the game in VR.
- A debug log (`-ampdebug`) records everything the mod syncs, for tracking down problems.
- The launcher's update check looks at this fork's releases, so an update to the original never replaces these
  fixes.

## Install

There are no releases of this fork yet: build the installer yourself (below), then on **every** PC:

1. Close Half-Life: Alyx and any Alyx MP launcher.
2. Run `AlyxMP-Setup.exe` and click **Install**. If Windows warns you, click **More info → Run anyway**.
3. Open *Alyx Multiplayer* from the Start menu. The launcher shows **v0.6.2-vr**.

Everyone needs this same build. SteamVR has to be installed. Installing over the original Alyx MP replaces it;
**Uninstall** in the same setup removes it again, and your saves are never touched.

## Play together

- **Host:** type your name and click **Start hosting**. Leave **Show on my network** ticked.
- **Join:** your host's game appears under **Games on your network**: double-click it. (The first time, Windows
  Firewall may ask: allow private networks.) For a game outside your network, paste the host's full address,
  which ends in `#CODE`, and click **Join**.

The game starts on its own and puts you next to the host. Over the internet, the host needs to open TCP port
27420 on their router, or you can all use a VPN like Tailscale (the network list doesn't work over VPNs: type the
address).

## In the game

- You see each other as Alyx, with your names above your heads.
- Doors, puzzles, items, enemies and story moments are shared, so you're in the same world.
- To move on to the next level, everyone has to stand in the loading zone at the exit.
- If you die, you come back next to the host.
- Stuck or out of sync? Take the headset's desktop view (SteamVR) to the launcher: **Resync my world**,
  **Go to them** or **I'm stuck**.
- The game saves every 5 minutes and after every level change.
- Enemies are run by the host's game: everyone sees them in the same place, with the same health, and they die
  for everyone at once.

## Launch options

Put these in `%APPDATA%\AlyxMP\settings.txt` as one line, `extra=-ampdebug -condebug -amplan` (with the
launcher closed): the launcher starts the game itself and passes them on.

| Option | What it does |
|---|---|
| `-amplan` | LAN mode: other players shown closer to live |
| `-ampdebug` | Logs everything the mod syncs (`[AMPDBG]` lines in the game console) |
| `-condebug` | Writes the game console to `console.log`, to send with a bug report |

## Is it safe?

Some virus scanners flag Alyx MP. It isn't a virus, but the installer isn't signed, and a few things it really
does look suspicious to them:

- **The keyboard:** the launcher can listen to the keyboard for the original's no-headset settings menu. It
  only acts while you're in a level without VR, which this fork never starts; nothing you type is saved or sent.
  See [MenuKeys.cs](src/Launcher/MenuKeys.cs).
- **The network:** the launcher talks to other players' launchers (TCP 27420), announces a hosted game on your
  local network (UDP 27421; the announcement includes the join code, so untick **Show on my network** if you
  don't want that), and checks this fork's GitHub releases for updates, verified against GitHub's SHA-256.
  See [Lan.cs](src/Launcher/Lan.cs) and [Updater.cs](src/Launcher/Updater.cs).
- **Files inside the installer:** the launcher and the mod's files are packed into `AlyxMP-Setup.exe`, which
  scanners can mistake for a hidden payload.

All the code is here, so you can read it or build it yourself.

## Build it yourself

Install the [.NET SDK](https://dotnet.microsoft.com/download) (version 10 works), then run `build.ps1`. The
installer lands in `dist/AlyxMP-Setup.exe`.

## For developers

- [CLAUDE.md](CLAUDE.md): start here (setup, working rules, how to test).
- [docs/agent/ARCHITECTURE.md](docs/agent/ARCHITECTURE.md): how the mod, launcher and protocol fit together.
- [docs/agent/VR_FACTS.md](docs/agent/VR_FACTS.md): what's different in VR, the game's VR events, verified API.
- [docs/VR_IMPROVEMENT_PLAN.md](docs/VR_IMPROVEMENT_PLAN.md): findings, plan and fix status.
- [devtools/luatest](devtools/luatest/README.md): runs the real mod scripts in two fake connected games, no
  headset needed: `devtools\luatest\run.ps1`.

---

Fan-made and not affiliated with Valve. Based on [Alyx Multiplayer](https://github.com/Requiem-Software/AlyxMP)
by Hiorac. GPL-3.0 (see [LICENSE](LICENSE)).
