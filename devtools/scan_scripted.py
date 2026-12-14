"""List the campaign's scripted moments that can shut out a second player.

Usage: scan_scripted.py <HL:Alyx maps folder>   (e.g. "...\\Half-Life Alyx\\game\\hlvr\\maps")

1. "closes behind you": a trigger_once whose OnTrigger (directly or through a logic_relay) closes or locks
   something, or enables a clip/blocker. Printed with the trigger's distance to what it closes.
2. "done once": a prop_animinteractable (wheel, crank, lever) whose completion disables or locks it, and what its
   Position output drives (a door that only opens as far as the wheel is turned).
Reads the maps with ents.py. Names keep the compiler's "[PR#]" prefab marker.
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ents  # noqa: E402

SHUT_INPUTS = {"close", "lock", "disablemotion", "disable"}


def vec(s):
    try:
        return tuple(float(x) for x in str(s).split()[:3])
    except ValueError:
        return None


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5 if a and b else -1


def parse_conn(c):
    out, rest = c.split(" -> ", 1)
    target, rest = rest.split(".", 1) if "." in rest.split("(")[0] else (rest, "")
    inp = rest.split("(")[0]
    return out, target, inp


def scan(path):
    by_name, all_ents = {}, []
    for _, kv, conns in ents.entities(path):
        e = (kv, [parse_conn(c) for c in conns])
        all_ents.append(e)
        if kv.get("targetname"):
            by_name.setdefault(kv["targetname"], []).append(e)

    def shuts(conns, depth=0):
        found = []
        for out, target, inp in conns:
            for t in by_name.get(target, []):
                cls = t[0].get("classname", "")
                low = inp.lower()
                if cls == "logic_relay" and low == "trigger" and depth < 2:
                    found += shuts([c for c in t[1] if c[0] == "OnTrigger"], depth + 1)
                elif low in ("close", "lock") and ("door" in cls or "movelinear" in cls or "door" in target.lower()):
                    found.append((target, cls, inp, t[0].get("origin")))
                elif low == "enable" and ("clip" in target.lower() or "block" in target.lower()) and "trigger" not in cls:
                    found.append((target, cls, inp, t[0].get("origin")))
        return found

    for kv, conns in all_ents:
        cls = kv.get("classname")
        if cls == "trigger_once":
            hits = shuts([c for c in conns if c[0] == "OnTrigger" or c[0] == "OnStartTouch"])
            if hits:
                o = vec(kv.get("origin"))
                print("  closes behind you: trigger_once '%s' at %s" % (kv.get("targetname", ""), kv.get("origin")))
                for target, tcls, inp, torg in hits:
                    print("      %s %s.%s  (%.0f units from the trigger)" % (tcls, target, inp, dist(o, vec(torg))))
        elif cls == "prop_animinteractable":
            name = kv.get("targetname", "")
            done = []
            for out, target, inp in conns:
                if not out.startswith("OnCompletion"):
                    continue
                for t in by_name.get(target, []):
                    tconns = t[1] if t[0].get("classname") == "logic_relay" else []
                    if target == name and inp.lower() in SHUT_INPUTS:
                        done.append("%s -> %s" % (out, inp))
                    for o2, t2, i2 in tconns:
                        if t2 == name and i2.lower() in SHUT_INPUTS:
                            done.append("%s -> %s -> %s" % (out, target, i2))
            drives = sorted({"%s.%s" % (t, i) for o, t, i in conns if o.lstrip("\\") == "Position"})
            if done:
                print("  done once: %s '%s'  [%s]" % (cls, name, "; ".join(done)))
                if drives:
                    print("      Position drives: " + ", ".join(drives))


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    folder = sys.argv[1]
    for f in sorted(os.listdir(folder)):
        if f.endswith(".vpk") and "commentary" not in f and f.startswith("a"):
            print("== " + f[:-4])
            try:
                scan(os.path.join(folder, f))
            except Exception as e:  # keep going: one map's odd lump shouldn't hide the rest
                print("  (couldn't read: %s)" % e)


if __name__ == "__main__":
    main()
