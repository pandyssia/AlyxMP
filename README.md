<p align="center">
  <img src="docs/trailer.webp" alt="Alyx Multiplayer trailer: two players together in Half-Life: Alyx" width="100%">
</p>

# Alyx Multiplayer: VR co-op fork

Play Half-Life: Alyx through the story together, **in VR, on your home network**.

This is a fork of [Alyx Multiplayer](https://github.com/Requiem-Software/AlyxMP) by Hiorac (v0.6.2), reworked
for two or more players who all wear a headset and play on the same LAN. The original also supports playing
without a headset through HLA NoVR; this fork drops that option and fixes what goes wrong in VR.

> **Status: in development.** Two two-headset LAN sessions so far. The LAN game list, LAN mode, **Go to them**,
> wrist pocket tracking and health stations are confirmed working; the newer fixes pass automated tests that run
> the mod's scripts against a fake game, but haven't been played yet. See
> [docs/PLAYTEST.md](docs/PLAYTEST.md) to help test, and [docs/VR_IMPROVEMENT_PLAN.md](docs/VR_IMPROVEMENT_PLAN.md)
> for what's done and what's next.

## What's different from the original

**Fixes for VR**
- **Wrist pockets no longer disappear.** Another player picking up their copy of an item could delete the one in
  your wrist pocket or hand, which broke the pocket for good. Items you hold or pocket are now left alone.
- **No more getting trapped behind scripted doors.** When one player sets off a scripted sequence, it now waits
  in the other players' games until they're through the door themselves, instead of playing (and closing the
  door) wherever they are. Another player's game never closes a door in yours. Checked against the game's own
  map data: 36 such door-closing spots across the campaign, Russell's lab and the glove room among them.
- **A way one player opens is open for both.** Vents, windows, padlocked doors, keycard doors, push buttons, consoles
  and crank-driven roller doors no longer stay shut, or drop shut, for the other player. The whole campaign's map data
  was searched for such places.
- **Wheels and winches match.** What one player cranks up, a roller door or the hanging corpse with the shotgun, moves
  the same way for the other instead of jumping or stretching.
- **Tripmines are shared.** Disarm one and it's disarmed for both, and each of you can take your own. One that goes off
  on the wall is gone for both, without hurting a partner who's elsewhere.
- **The flashlight's ambush starts for both** when either of you takes it, and you each still get your own flashlight.
- **Lifts, reviver sockets and teleports only affect the player who's there.** In the original, one player riding
  a lift or putting a reviver heart in its socket could drag the other player onto the lift or weld them to the
  wall, wherever they were.
- **Boxes stay where you put them.** Your partner's game no longer shoves the things beside you, or moves what you just
  put down to where its own copy ended up.
- **You keep your hands at level exits.** Some exits reach past the area the game carries over to the next level; only
  the part that works counts now, and that's the part that lights up.
- **Ambushes happen in both games together**, and **Go to them** lets the story carry on: the scripted moments you
  skipped by teleporting play out.
- **Everyone collects their own supplies.** Ammo, resin, health pens and grenades are separate for each player: what
  your partner picks up stays in your world for you to take too. Supply crates break for both of you.
- **You see each other's grenades.** They fly and explode in your world too, without hurting you.
- **Lifts wait for you.** If your partner takes a lift while you're outside it, yours stays where it is until you ride.
- **Barnacle rescues.** Killing the barnacle that caught your partner frees them.
- **Quest items in VR.** When one player picks up a battery or keycard, everyone else gets their own copy in front
  of them. A battery put in a power unit powers it for everyone. Health stations work for each player with their own bug canister.
- **Getting back on track:** a player who falls out of the level is put back where they stood, and when the host
  reloads a save (after dying, say), the guests load it straight away.
- **You can see each other's shots and gun upgrades:** tracers from a VR player's gun, and the sights, hoppers and
  stocks on their pistol or shotgun.

**For LAN play**
- **Games on your network:** hosts show up in the launcher automatically. Double-click to join, no address to
  type.
- **LAN mode**, switched on automatically when everyone's ping is LAN-like: other players are shown closer to
  live, with more frequent updates. The host decides, and guests follow.
- Knocking over a pile of boxes can no longer crowd out pickups and triggers, or disconnect a guest.
- **Big buttons instead of console commands**, since you can't type in a headset. In a session the launcher shows
  only yours: **Go to them**, **Bring here**, **Send my world to guest** and **Restart checkpoint** for the host;
  **Go to them** and **Reload host's world** for a guest. Anything that interrupts someone asks first.
- **reset to defaults**, in the Settings box before you connect, puts the launcher's options back.
- **No text in your view** except the other players' names: no chat and no pop-up messages. Level exits are colored
  floors: amber, and green while you stand in one.

**Other**
- Setup no longer installs HLA NoVR, and the launcher always starts the game in VR.
- For bug reports: **Mark problem** marks the moment in both players' logs, a **Debug log** checkbox records everything
  the mod syncs, and **Save logs** gathers the logs into one folder to send, without addresses or join codes.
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
- To move on to the next level, everyone has to stand in the loading zone at the exit: the amber floor, which turns
  green while you're in it.
- If you die, you come back next to the host.
- Stuck or out of sync? Take the headset's desktop view (SteamVR) to the launcher: **Go to them** or
  (as a guest) **Reload host's world**.
- The game saves every 5 minutes and after every level change.
- Enemies are run by the host's game: everyone sees them in the same place, with the same health, and they die
  for everyone at once.

## Testing options

The launcher's **Game** box has two options:

| Option | What it does |
|---|---|
| **LAN: Auto / On / Off** | LAN mode shows other players closer to live, with more frequent updates. On **Auto** (the default) it switches on by itself when everyone's ping is under 15 ms, as on a home network, and off again if it rises over 30 ms. Click to switch. Takes effect straight away; the launcher's log says when it switches. |
| **Debug log** | Records everything the mod syncs and writes the game's console to `console.log`, for bug reports. Applies the next time the game starts. (`-ampdebug -condebug`.) |

After playing, **Save logs** copies the game's console log and the launcher's log into a folder on your desktop,
ready to send. Any other launch options go in `%APPDATA%\AlyxMP\settings.txt` as `extra=...`.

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

- [CLAUDE.md](CLAUDE.md): start here. Setup, working rules, how to test, and what each document is for.
- [docs/VR_IMPROVEMENT_PLAN.md](docs/VR_IMPROVEMENT_PLAN.md): where each reported problem stands, and what's next.
- [docs/agent/ARCHITECTURE.md](docs/agent/ARCHITECTURE.md): how the mod, launcher and protocol fit together.
- [devtools/luatest](devtools/luatest/README.md): runs the real mod scripts in two fake connected games, no
  headset needed: `devtools\luatest\run.ps1`.

---

Fan-made and not affiliated with Valve. Based on [Alyx Multiplayer](https://github.com/Requiem-Software/AlyxMP)
by Hiorac. GPL-3.0 (see [LICENSE](LICENSE)).
