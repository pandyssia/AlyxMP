# Play-session checklist

Play co-op normally. You don't need to do these in order or all in one evening: they're moments worth
noticing when they come up anyway. Afterwards, send the console logs from both PCs.

## Before you start (both PCs)

1. Close the game and the launcher, then run this fork's `AlyxMP-Setup.exe` (build it with `build.ps1`; it lands
   in `dist\`) and press **Install**. Both PCs need
   it: each game protects its own hands and pockets. The launcher should then show **v0.6.2-vr**.
2. In the launcher's **Game** box, tick **Debug log** (both PCs; the launcher remembers it). It records
   everything the mod syncs and has the game write its console to a file. It takes effect when the game starts:
   when you press Launch, the launcher's log lists the options it used, and `-ampdebug -condebug` should be
   there.
   - Leave the button next to it on **LAN: Auto**. Once you're connected, the launcher's log should say
     "LAN mode on (ping N ms)" within a few seconds. If it doesn't, note the ping shown in the player list.
3. If your wrist pockets are currently broken, the **host** loads one of their own saves from before they
   disappeared, then the guest joins. Old saves keep the broken pockets.

## A 10-minute check before playing

1. **Host:** start the launcher, press **Start hosting**, then **Launch**.
2. **Guest:** start the launcher. The host's game should appear under "Games on your network" within a few
   seconds (if Windows Firewall asks, allow private networks). Double-click it, then Launch.
   If it never appears, paste the host's address from their launcher into Address instead, and note that the
   list didn't work.
3. Once you're both in, pick the other player in the list and press **Go to them**. You should land next to them once you close SteamVR's dashboard (the game is
   paused while it's open, and the teleport waits for that). If it still doesn't move you, note the time.
4. Pocket test: put a health pen in a wrist pocket. The other player picks up their copy of the same pen. Yours
   should stay in your pocket.

Then play normally, watching for the moments below.

## Moments to watch for

Write down roughly when it happened (the chapter, or "just after the elevator"), and who it happened to.

**Wrist pockets and pickups**
- [ ] Put a health pen or grenade in a wrist pocket. Does the other player's copy disappear? (It should: a
  pocketed item counts as taken.) Does yours stay in your pocket?
- [ ] Do the wrist pockets still work after a few levels, after a death, and after a resync?
- [ ] Pull an ammo clip or resin with the gravity gloves and put it in the backpack. Does it disappear for the
  other player too?
- [ ] Throw a grenade. Does the other player's copy of it (where you found it) disappear?
- [ ] Anything that **duplicated** or **vanished** unexpectedly: what was it, and who took it first?

**Quest items**
- [ ] When one player picks up a battery, keycard or health station vial, does a copy appear in front of the
  other player? Does that feel right, or is it confusing?

**Health station**
- [ ] The guest uses a vial in a health station. Does the station take it? Does it heal?

**Scripted doors and sequences**
- [ ] One player goes through a scripted door first. The other should see "<name> went on ahead - catch up to
  them", and the door should stay open for them until they're through it themselves. Known spots:
  - **Russell's lab entrance**: the host presses the button and goes in. The lockers should stay open for the
    guest.
  - **The gravity glove room**: one player goes in. The door should stay open for the other.
  - **A crank-driven roller door** (chapters 2-3): one player cranks it open and goes in. The door should be
    open for the other player too, without them cranking.
- [ ] Anyone trapped anywhere: where, and who went first? If it happens, use **Go to them** to get through, and
  note the spot. After **Go to them**, does the story carry on (a scene plays, the next door opens)?
- [ ] An ambush (enemies that appear when you walk into a room): do both players get the enemies, even if one of
  you is still behind?
- [ ] An elevator or lift: when one player rides it, does the other stay where they are (not dragged along)?
- [ ] Putting a reviver heart (the glowing heart from a dead zombie) into its socket: does anything odd happen to
  the other player, like being pulled to the wall?

**Buttons**
- [ ] One player presses a push button (the kind you push in by hand, like the one at Russell's lab). Does
  what it opens open for the other player too?

**Gunfire**
- [ ] Do you see the other player's shots (tracers) coming from their gun, going where they aimed? Every shot, not
  just the first?
- [ ] Crates and barrels the other player moved: do any still hang in the air in your world?
- [ ] If the host dies: does the guest's launcher say "The host loaded a save" and load it straight away?
- [ ] Resin either of you picks up: gone for the other too?
- [ ] If someone falls out of the level: are they put back where they stood?
- [ ] Upgrade a pistol or shotgun: does the other player see the upgrade on your gun? Does it sit in the right place?

**Gun upgrades** (just do this once, for the log)
- [ ] With **Debug log** on, switch weapons a few times, and note when someone upgrades a gun.

**Feel (with LAN mode on)**
- [ ] Does the other player's movement look smooth, or jittery?
- [ ] Do thrown objects look smooth?

## After the session: the logs

On each PC, right after the session, press **Save logs** in the launcher's Game box (before closing the
launcher: its own log is only kept while it's open). It makes a folder on the desktop under `AlyxMP logs`, named
with the date, `host` or `guest` and the player's name, with:
- `console.log`: the game's console, including the debug log
- `launcher.log`: the launcher's log

The folder opens when it's done. Copy both PCs' folders to one place and say where they are, along with your
notes from the list above. If the launcher says it found no game console log, Debug log wasn't ticked when the
game started.
