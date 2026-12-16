"""Generate the mod's per-map trigger rules (mod/.../alyxmp/trigger_rules.lua) from the game's map data.

Usage: gen_trigger_rules.py <HL:Alyx maps folder> <output .lua>

When another player sets off a trigger the player walked into, the mod holds it back until the local player is
inside it too (world.lua onTrigger/onOutput): replayed at once it would close doors, lock, enable clips, teleport or
attach the local player wherever they are. But a held-back trigger that starts an ambush leaves one world with
enemies and the other without, which the host's enemy audit then "fixes" (ghost kills, resyncs). So this lists,
per map, the triggers (trigger_once / trigger_multiple / trigger_look) whose outputs spawn or wake enemies and do
nothing harmful: those are replayed at once.

"Harmful" (followed through logic_relay Trigger up to two levels): Close/Lock on a door or movelinear, Enable on a
clip or blocker, any input on !activator/!player, any input on a point_teleport, SetParent/SetAnchorParent.
"Spawns": ForceSpawn/Spawn*, Enable/Toggle on a *maker*, any input on an npc_* entity.
Only the default entity lump is used: template lumps have origins relative to the template.
Triggers are identified by their origin (the mod matches within a couple of units).
"""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ents  # noqa: E402
from scan_scripted import parse_conn, vec  # noqa: E402

# (trigger_multiple and trigger_look: each player's own copy fires when they get there; many attach the player to
# lifts or teleport them, see world.lua. Those that start an ambush are listed apart: classify_multi)
TRIGGERS = ("trigger_once",)
PLAYER_OUTPUTS = ("OnTrigger", "OnStartTouch")
UNKNOWN_CONSEQUENCES = {
    "point_teleport", "logic_choreographed_scene", "point_viewcontrol", "point_viewcontrol_multiplayer",
    "env_fade", "logic_script", "point_clientui_dialog", "game_text", "player_speedmod", "logic_playerproxy",
}


NOT_ENEMIES = ("npc_furniture", "npc_bullseye", "npc_enemyfinder", "npc_maker", "npc_template_maker")


def classify(path):
    by_name, trig = {}, []
    for lump, kv, conns in ents.entities(path):
        e = (kv, [parse_conn(c) for c in conns])
        if kv.get("targetname"):
            by_name.setdefault(kv["targetname"], []).append(e)
        if kv.get("classname") in TRIGGERS and "default_ents" in lump:
            trig.append(e)

    def walk(conns, depth=0):
        harm, spawn = False, False
        for out, target, inp in conns:
            low, tl = inp.lower(), target.lower()
            if tl in ("!activator", "!player", "!caller") and tl != "!caller":
                harm = True
                continue
            if low in ("setparent", "setanchorparent", "setparentattachment"):
                harm = True
            if low.startswith("forcespawn") or low.startswith("spawn"):
                spawn = True
            for t in by_name.get(target, []):
                cls = t[0].get("classname", "")
                if cls == "logic_relay" and low == "trigger" and depth < 2:
                    h, s = walk([c for c in t[1] if c[0] == "OnTrigger"], depth + 1)
                    harm, spawn = harm or h, spawn or s
                elif low in ("close", "lock") and ("door" in cls or "movelinear" in cls or "door" in tl):
                    harm = True
                elif low == "enable" and ("clip" in tl or "block" in tl) and "trigger" not in cls:
                    harm = True
                elif cls in UNKNOWN_CONSEQUENCES:
                    harm = True   # (a scene, camera, fade or script can do anything later: not followed)
                elif "maker" in cls and low in ("enable", "toggle", "spawn", "spawnnpc"):
                    spawn = True
                elif cls.startswith("npc_"):
                    spawn = True
        return harm, spawn

    now = []
    for kv, conns in trig:
        harm, spawn = walk([c for c in conns if c[0] in PLAYER_OUTPUTS])
        o = vec(kv.get("origin"))
        if spawn and not harm and o:
            now.append((o, kv.get("classname"), kv.get("targetname", "")))
    return now


def classify_multi(path):
    """trigger_multiple / trigger_look that a player walks into (or looks at) and that spawns enemies, harmless as above.
    Each player's own copy of these normally stays their own; these would leave the enemies in one world only.
    Left out: filtered ones, ones for objects, ones whose enemies are more than two relays away.
    -> (origin, class, name, keep): keep = its enemies can only come once and it does more than that, so the mod leaves it
    in place once replayed. The others are removed, or they'd spawn the enemies again when our player gets there"""
    global TRIGGERS
    once, TRIGGERS = TRIGGERS, ("trigger_multiple", "trigger_look")
    try:
        safe = {(cls, o) for o, cls, _ in classify(path)}
    finally:
        TRIGGERS = once
    by_name, trig = {}, []
    for lump, kv, conns in ents.entities(path):
        if kv.get("targetname"):
            by_name.setdefault(kv["targetname"].lower(), []).append((kv, conns))
        if kv.get("classname") in ("trigger_multiple", "trigger_look") and "default_ents" in lump:
            trig.append((kv, conns))

    def holds_enemy(kv):
        return any(t.get("classname", "").startswith("npc_") and t["classname"] not in NOT_ENEMIES
                   for k, v in kv.items() if isinstance(v, str) and k != "targetname"
                   for t, _ in by_name.get(v.lower(), []))

    def spawns(conns, depth=0, once=False):
        """None: no enemies; True: all of them once only (an output on the way has a limit of 1); False: again each time"""
        found = []
        for c in conns:
            out, target, inp = parse_conn(c)
            if out != "OnTrigger":
                continue
            limited = once or bool(re.search(r" x1\s*$", c))
            for kv, more in by_name.get(target.lower(), []):
                cls, low = kv.get("classname", ""), inp.lower()
                if cls == "logic_relay" and low == "trigger" and depth < 2:
                    found.append(spawns(more, depth + 1, limited))
                if cls == "point_template" and low == "forcespawn" and holds_enemy(kv):
                    found.append(limited)
                if cls in ("npc_maker", "npc_template_maker") and low in ("enable", "toggle", "spawn", "forcespawn"):
                    found.append(limited)
        found = [f for f in found if f is not None]
        return all(found) if found else None

    found = []
    for kv, conns in trig:
        o, flags = vec(kv.get("origin")), kv.get("spawnflags", 1)
        if (kv["classname"], o) in safe and flags & 1 and not kv.get("filtername"):
            once = spawns(conns)
            if once is None:
                continue
            keep = once and any(not c.startswith("OnTrigger ") or not re.search(r" x1\s*$", c) for c in conns)
            found.append((o, kv["classname"], kv.get("targetname", ""), keep))
    return found


def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    folder, out = sys.argv[1], sys.argv[2]
    lines = [
        "-- Generated by devtools/gen_trigger_rules.py from the game's map data: do not edit by hand.",
        "-- now: triggers that only spawn or wake enemies; when another player sets one off it's replayed at once,",
        "-- so both worlds get the ambush together (see world.lua onTrigger). Entries: {x, y, z} (its origin).",
        "-- multi: the same for trigger_multiple and trigger_look: {x, y, z, class, keep} (keep: not removed once replayed).",
        "AMP_TRIGGER_RULES = {",
    ]
    total = 0
    for f in sorted(os.listdir(folder)):
        if not (f.endswith(".vpk") and f.startswith("a") and "commentary" not in f):
            continue
        try:
            now = classify(os.path.join(folder, f))
            multi = classify_multi(os.path.join(folder, f))
        except Exception as e:  # one odd map shouldn't stop the rest
            print("  %s: couldn't read (%s)" % (f, e))
            continue
        if not now and not multi:
            continue
        total += len(now) + len(multi)
        lines.append("    %s = { now = {" % f[:-4])
        for o, cls, name in now:
            lines.append("        { %.0f, %.0f, %.0f }, -- %s '%s'" % (o[0], o[1], o[2], cls, name))
        lines.append("    }, multi = {")
        for o, cls, name, keep in multi:
            lines.append("        { %.0f, %.0f, %.0f, \"%s\", %s }, -- '%s'" % (o[0], o[1], o[2], cls, str(keep).lower(), name))
        lines.append("    } },")
        print("%s: %d + %d" % (f[:-4], len(now), len(multi)))
    lines.append("}")
    with open(out, "w", encoding="ascii", errors="replace", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("total %d -> %s" % (total, out))


if __name__ == "__main__":
    main()
