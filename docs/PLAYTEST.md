# Play-session checklist

Play co-op normally. These are moments worth noticing when they come up anyway: no need to do them in order or
all in one evening. Afterwards, send the logs from both PCs.

## Before you start (both PCs)

1. Close the game and the launcher, run this fork's `dist\AlyxMP-Setup.exe` (built with `build.ps1`) and press
   **Install**. **Both PCs need the same build:** the protocol changed, and each game protects its own hands and
   pockets. The launcher shows **v0.6.2-vr**.
2. In the launcher's **Game** box, tick **Debug log** (the launcher remembers it; it applies when the game
   starts). Leave the button next to it on **LAN: Auto**.
3. If your wrist pockets are still broken from before, the **host** loads one of their own saves from before they
   disappeared, then the guest joins. Old saves keep the broken pockets.

## Moments to watch for

**When something goes wrong, press Mark problem** in the launcher as soon as you can (from SteamVR's desktop view; either
player, once is enough). It marks the moment in both PCs' logs. Then write down what happened in a few words.

**Confirmed working in earlier sessions** (only note it if it breaks): the games-on-your-network list, LAN mode
switching on, **Go to them**, batteries, hacking puzzle unlocks, health stations (each player uses their own).

**Pickups and pockets**
- [ ] Ammo, resin, health pens and grenades are now separate for each player. When one of you takes some, is it
  still there for the other, in the same place, and can they pick it up?
- [ ] Smash a supply crate: does it break for the other player too, and drop supplies for them?
- [ ] With a health pen or grenade in a wrist pocket, the other player takes theirs: yours should stay put.
- [ ] Do the wrist pockets still work after a few levels, a death and a resync?
- [ ] Anything else that **duplicated** or **vanished** unexpectedly: what was it, and who took it first?
- [ ] A battery or keycard one player picks up: does a copy appear in front of the other player?
- [ ] The health station's bug canister: after one player uses theirs, can the other still grab and use their
  own? (It shouldn't move or float.)

**Scripted doors and sequences**
- [ ] The **vent** before Eli's hallway (chapter 1): one of you opens it. Does it stay up for both, and can both climb
  through? Another time, let the other player open it.
- [ ] The **window** into Russell's building: one opens it and climbs in (it shuts behind them). Does the other's stay
  open? If they shut it, can they open it again? Try it both ways round.
- [ ] Later: the sliding windows in the station street and the hotel, and the processing plant's vent.
- [ ] The **crashed van** (chapter 1): one of you puts on Russell's headset. Does the van open for both, does the other's
  headset go away, and can both climb out? Does the drone then open the tunnel gates?
- [ ] **Padlocks**: one of you shoots a padlock off a door. Is the door unlocked for both? Try one with the other player
  far away. (The first: the gate at the end of chapter 1, after Russell's lab.)
- [ ] Train yard, control room: one of you pulls the console's handle out. Does the forcefield go for both?
- [ ] Station street, keycard doors: one of you uses the card. Is the door unlocked for both?
- [ ] Hotel, the headcrab pit: one of you throws the breaker while the other is still outside. Can the other open the
  door and get in? The same for the locker in the processing plant's shed.
- [ ] One player goes through a scripted door first. For the other, the door should stay open until they're through it. Known spots: **Russell's lab entrance**, **the
  gravity glove room**, **crank-driven roller doors** (chapters 2-3: the door should be open for the other
  player without cranking).
- [ ] Anyone trapped anywhere: where, and who went first? Use **Go to them** to get through. Does the story then
  carry on (a scene plays, the next door opens)?
- [ ] An ambush (enemies appear when you walk into a room): do both players get the enemies?
- [ ] An elevator or lift: when one player rides it, does the other stay where they are?
- [ ] A reviver heart in its socket: does anything odd happen to the other player?
- [ ] A push button (the kind you push in by hand): does what it opens open for the other player too?

**Recovery**
- [ ] If the host dies: does the guest's launcher say "The host loaded a save" and load it straight away?
- [ ] If someone falls out of the level: are they put back where they stood?

**Loading zones**
- [ ] A level exit is a see-through amber floor from about 5 m away: does it look good, or does it flicker, show
  through walls or have a hard outline? Is it too bright or too faint?
- [ ] It's brighter, and seen from about 15 m, while the other player waits in it, and green while you stand in it.
- [ ] No text anywhere in VR except the other player's name.

**What you see of each other**
- [ ] The other player's shots: does every shot show a tracer from their gun?
- [ ] The other player arms and throws a grenade: do you see it in their hand and in the air, and see and hear it go
  off? Try a Xen grenade as well. It shouldn't hurt you, and your own grenades should stay where they are.
- [ ] The other player drops or tosses a grenade without arming it: you should see nothing.

**Lifts and barnacles**
- [ ] Ride a lift together (the station's is the first): does it move for both, with the other player standing on the
  floor rather than floating or sunk in?
- [ ] One of you takes a lift alone: the other's should stay put and still work when they get in.
- [ ] Use **Go to them** on someone who took a lift without you: do you end up with them, not in the shaft?
- [ ] The processing plant's hoist lift and the water tower's cranes: do they end up in the same place for both?
- [ ] One of you gets caught by a barnacle: does the other shooting it free you? (Tell them: the game shows no message.)
- [ ] Upgrade a pistol or shotgun: does the other player see the upgrade on your gun, in the right place?
- [ ] Crates and barrels the other player moved: does anything hang in the air?
- [ ] Glowing eyes on an avatar: whose, where, and roughly when?
- [ ] Movement and thrown objects: smooth, or jittery?

## After the session: the logs

On each PC, press **Save logs** in the launcher's Settings box. It makes a folder on that PC's desktop with the game's and
the launcher's logs from this play session, without internet addresses, join codes, the Windows user folder or the PC's
name. (Player names stay in.) Closing the launcher first, or a crash, loses nothing.

Copy both PCs' folders to one place and say where they are, with your notes. If the launcher says it found no
console log, **Debug log** wasn't ticked when the game started.
