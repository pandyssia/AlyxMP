# Play-session checklist

Play co-op normally. You don't need to do these in order or all in one evening: they're moments worth
noticing when they come up anyway. Afterwards, send the console logs from both PCs.

## Before you start (both PCs)

1. Close the game and the launcher, then run this fork's `AlyxMP-Setup.exe` (build it with `build.ps1`; it lands
   in `dist\`) and press **Install**. Both PCs need
   it: each game protects its own hands and pockets. The launcher should then show **v0.6.2-vr**.
2. Give the game the test options. The launcher starts the game itself, so put them in the launcher's
   settings (close the launcher first, then run this in PowerShell):

   ```powershell
   $f = "$env:APPDATA\AlyxMP\settings.txt"; $l = @(Get-Content $f -ErrorAction SilentlyContinue | Where-Object { $_ -notlike 'extra=*' }) + 'extra=-ampdebug -condebug -amplan'; New-Item -Force -ItemType Directory (Split-Path $f) | Out-Null; Set-Content $f $l
   ```

   - `-ampdebug` logs everything the mod syncs.
   - `-condebug` writes the game's console to a file called `console.log`.
   - `-amplan` turns on LAN timing (the other player shown closer to live).

   When you press Launch, the launcher's log shows the options it started the game with: check they're there.
3. If your wrist pockets are currently broken, the **host** loads one of their own saves from before they
   disappeared, then the guest joins. Old saves keep the broken pockets.

## A 10-minute check before playing

1. **Host:** start the launcher, press **Start hosting**, then **Launch**.
2. **Guest:** start the launcher. The host's game should appear under "Games on your network" within a few
   seconds (if Windows Firewall asks, allow private networks). Double-click it, then Launch.
   If it never appears, paste the host's address from their launcher into Address instead, and note that the
   list didn't work.
3. Once you're both in, pick the other player in the list and press **Go to them**. You should land next to them.
4. Pocket test: put a health pen in a wrist pocket. The other player picks up their copy of the same pen. Yours
   should stay in your pocket.

Then play normally, watching for the moments below.

## Moments to watch for

Write down roughly when it happened (the chapter, or "just after the elevator"), and who it happened to.

**Wrist pockets and pickups**
- [ ] Put a health pen or grenade in a wrist pocket, then have the other player pick up their copy of the same
  item. Does yours stay in your pocket?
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
  them". When they reach the spot, does the sequence play for them, and are they let through?
- [ ] Anyone trapped anywhere: where, and who went first?

**Feel (with `-amplan`)**
- [ ] Does the other player's movement look smooth, or jittery?
- [ ] Do thrown objects look smooth?

## After the session: the logs

On each PC, find `console.log`. It's somewhere in the Half-Life Alyx folder; the exact place isn't confirmed
yet, so this command searches for it. Copy it right after the session, before starting the game again:

```powershell
Get-ChildItem "D:\SteamLibrary\steamapps\common\Half-Life Alyx" -Recurse -Filter console.log | Sort-Object LastWriteTime | Select-Object FullName, LastWriteTime, Length
```

Copy both files (name them `host.log` and `guest.log`) into this repo's folder, or anywhere you like, and tell
me where they are along with your notes from the list above.
