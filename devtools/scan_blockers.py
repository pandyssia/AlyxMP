"""Find everything in the campaign that can block a player, what opens and shuts it, and what the mod does about that.

Usage: scan_blockers.py <HL:Alyx maps folder> [--all | --reviewed] [map name]

Works backwards. For each thing that can stand in a player's way (solid brushes, doors, climb-through spots, movers,
handled levers and doors, level exits...), every input that opens or shuts it is traced back through the level's logic
(relays, counters, branches, timers, scenes, sequences, movers) to what first sets it off, and that is compared with
what the mod shares (IO_HOOKS is read from world.lua). Flagged:

  OPENS UNSHARED   something only one player's game sees happen opens it (an object picked up or moved, damage, a hinge
                   reaching its end): the other's may stay shut, or the object may no longer be there to do it with
  OPENS BY OBJECT  a trigger only an object can set off opens it: depends on the object's copy getting there too
  SHUTS SHARED     something replayed for the other player wherever they are shuts it, perhaps in front of them
  SHUTS BY OBJECT  a trigger only an object can set off shuts it
  UNKNOWN          the trace ends at a class this script has no rule for

A flag is a lead to look at, not a bug: the wiring says what can happen, not whether it matters. What has been gone
through is in docs/agent/BLOCKERS.md (the names in the first column of its tables) and isn't printed again, so a clean
run prints nothing but counts; --reviewed prints those too, --all every blocker with its causes. HK.LOOSE and
HK.KEEP_OPEN in world.lua, the fixes for what this found, count as handled. Reads the maps with ents.py.
"""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ents  # noqa: E402
from scan_scripted import parse_conn, vec  # noqa: E402

DOC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "agent", "BLOCKERS.md")
WORLD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mod", "game", "hlvr", "scripts", "vscripts",
                     "alyxmp", "world.lua")

# class -> (inputs that open it, inputs that shut it), lower case
DOOR = ({"open", "unlock", "openawayfrom", "kill", "detachdoor", "toggle"}, {"close", "lock"})
MOVER = ({"open", "startforward", "startbackward", "setposition", "setspeeddir", "kill", "toggle", "resume"}, {"close"})
ONOFF_OPEN = ({"enable", "toggle"}, {"disable", "kill"})
ONOFF_SHUT = ({"disable", "kill"}, {"enable", "toggle"})
BLOCKERS = {
    "func_brush": ({"disable", "kill", "setnonsolid", "toggle"}, {"enable", "setsolid"}),
    "func_combine_barrier": ({"disable", "kill", "turnoff", "toggle"}, {"enable", "turnon"}),
    "func_breakable": ({"break", "kill"}, set()),
    "prop_door_rotating_physics": DOOR, "prop_door_rotating": DOOR, "func_door": DOOR, "func_door_rotating": DOOR,
    "func_movelinear": MOVER, "func_tracktrain": MOVER,
    "trigger_traversal_modifier": ONOFF_OPEN, "trigger_teleport": ONOFF_OPEN, "trigger_changelevel": ONOFF_OPEN,
    "trigger_traversal_invalid_spot": ONOFF_SHUT,
    "prop_animinteractable": ({"unlock", "enable", "enableinteraction"}, {"lock", "disable", "disableinteraction"}),
    "func_physical_button": ({"unlock", "enable"}, {"lock", "disable"}),
    "func_button": ({"unlock", "enable"}, {"lock", "disable"}),
    "prop_dynamic": ({"disablecollision"}, {"enablecollision"}),
    "prop_dynamic_override": ({"disablecollision"}, {"enablecollision"}),
    "prop_physics": ({"enablemotion"}, {"disablemotion"}),
    "prop_physics_override": ({"enablemotion"}, {"disablemotion"}),
    "func_physbox": ({"enablemotion", "kill"}, {"disablemotion"}),
}
WAY = re.compile(r"door|gate|hatch|vent|window|block|clip|ladder|lid|grate|barri|crate|lock", re.I)
DECOR = re.compile(r"snd|sound|light|vis_|_vis|nav|glow|npcclip|npc_clip|debug", re.I)
IGNORED_INPUTS = {"disable", "kill", "cancel", "cancelpending", "stopsound", "lock", "skin", "color", "alpha"}

# what each cause is worth: handled = the mod shares it, or every player's game does it by itself
SHARED, OWN, HELD, OBJECT, UNSHARED, LEVEL, UNKNOWN = "shared", "own", "held", "object", "UNSHARED", "level", "UNKNOWN"
LEVEL_CLASSES = {"logic_auto", "worldspawn", "info_notepad", "hl_vr_accessibility"}   # (the same in every game at load)
# passes on what it's told: traced further back
CARRIES = re.compile(r"^(logic_(?!auto$|gameevent)|math_|scripted_sequence|aiscripted_|point_template|env_entity_maker|path_|func_movelinear"
                     r"|func_tracktrain|func_door|prop_dynamic|info_hlvr_toner|snd_|point_soundevent|env_|npc_(template_)?maker"
                     r"|info_npc_spawn|point_player_speak|point_instructor|info_particle|trigger_lerp|filter_)")


def shared_outputs():
    """class -> the outputs world.lua shares (IO_HOOKS; a withCompletions(...) class shares every OnCompletion*)"""
    with open(WORLD, encoding="utf-8") as f:
        text = f.read()
    block = text[text.index("local IO_HOOKS = {"):]
    block = block[:block.index("\n}")]
    out = {}
    for cls, body in re.findall(r"^    (\w+) = (.+?),?$", block, re.M):
        out[cls] = {o.lower() for o in re.findall(r'"(\w+)"', body)}
        if "withCompletions" in body:
            out[cls].add("*completion")
    for cls in re.findall(r'"(phys_\w+)"', text[text.index("local CONSTRAINTS = {"):][:500]):
        out[cls] = {"onbreak"}
    return out


def lua_table(name):
    """map -> the text of its entry in one of world.lua's per-map tables"""
    with open(WORLD, encoding="utf-8") as f:
        text = f.read()
    block = text[text.index(name + " = {"):]
    block = block[:block.index("\n}")]
    parts = re.split(r"^    (a\d_\w+) = ", block, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def socket_units():
    """the text of world.lua's list of power units (map = { unit... })"""
    with open(WORLD, encoding="utf-8") as f:
        text = f.read()
    text = text[text.index("HK.SOCKET_RELAY = "):]
    return text[:text.index(" do\n")]


def reviewed():
    """map -> name patterns gone through (BLOCKERS.md: the first column of the tables under each map's heading)"""
    out, current = {}, None
    if os.path.exists(DOC):
        with open(DOC, encoding="utf-8") as f:
            for line in f:
                if line.startswith("## "):
                    current = line[3:].strip()
                elif line.startswith("| `") and current:
                    out.setdefault(current, []).extend(re.findall(r"`([^`]+)`", line.split("|")[1]))
    return out


def bare(name):
    return name.replace("[PR#]", "")


class Map:
    def __init__(self, path, io):
        self.io, self.ents, self.by_name, self.into = io, [], {}, {}
        level = os.path.basename(path)[:-4]
        # (name, output) shared one by one, and the names kept open for whoever isn't in yet
        self.loose = set()
        for n1, n2, outs in re.findall(r'(?:\["([^"]+)"\]|(\w+)) = \{((?: "\w+",?)+ )\}', lua_table("HK.LOOSE").get(level, "")):
            self.loose |= {(n1 or n2, o.lower()) for o in re.findall(r'"(\w+)"', outs)}
        # (the power units: named by unit, HK.SOCKET_RELAY makes the relay's name)
        for units in re.findall(r"\b%s = \{([^{}]*)\}" % re.escape(level), socket_units()):
            self.loose |= {(u + "_powerunit_relay_battery_inserted", "ontrigger") for u in re.findall(r'"(\w+)"', units)}
        self.kept = set(re.findall(r'\{ "(\w+)", "\w+" \}', lua_table("HK.KEEP_OPEN").get(level, "")))
        seen = set()
        for _, kv, conns in ents.entities(path):
            cls, name = kv.get("classname", "?"), kv.get("targetname", "")
            key = (cls, name, kv.get("origin"), tuple(conns))
            if key in seen:         # (a template's contents are in a lump of their own for each template)
                continue
            seen.add(key)
            e = {"cls": cls, "name": name, "kv": kv, "conns": [parse_conn(c) for c in conns], "id": len(self.ents)}
            self.ents.append(e)
            if name:
                self.by_name.setdefault(name.lower(), []).append(e)
        for e in self.ents:
            for out, target, inp in e["conns"]:
                for t in self.targets(target, e):
                    self.into.setdefault(t["id"], []).append((e, out, inp.lower()))

    def targets(self, name, source):
        low = name.lower()
        if low == "!self":
            return [source]
        if low.endswith("*"):
            return [e for n, l in self.by_name.items() if n.startswith(low[:-1]) for e in l]
        return self.by_name.get(low, [])

    def object_filter(self, e):
        """The filter of a trigger that only lets objects set it off, as text (None: players can)"""
        flags = e["kv"].get("spawnflags", 1)
        name = str(e["kv"].get("filtername", "")).lower()
        for f in self.by_name.get(name, []) if name else []:
            what = f["kv"].get("filtername") or f["kv"].get("#70c0bd8c") or f["cls"]
            if "player" not in str(what).lower():
                return "%s %s" % (f["cls"], what)
        if isinstance(flags, int) and flags and not flags & 1 and not flags & 4096:
            return "no players (flags %d)" % flags
        return None

    def cause(self, e, out):
        cls, low = e["cls"], out.lower().lstrip("\\")
        if (bare(e["name"]), low) in self.loose:
            return SHARED, "HK.LOOSE"
        if "door" in cls and low in ("onclose", "onfullyclosed", "onfullyopen"):
            return OWN, "never replayed"
        if cls.startswith("trigger_"):
            f = self.object_filter(e)
            if f:
                return OBJECT, f
            return (HELD, "") if cls == "trigger_once" else (OWN, "")
        hooks = self.io.get(cls)
        if hooks and (low in hooks or ("*completion" in hooks and low.startswith("oncompletion"))):
            return SHARED, ""
        if cls in ("prop_animinteractable",) and low.startswith("position"):
            return SHARED, "ai"
        if cls.startswith("npc_") and low in ("ondeath", "onkilled") or cls == "generic_actor" and low == "ondeath":
            return SHARED, "kd"
        if low in ("onbreak", "onbroken") and (cls.startswith("prop_") or cls.startswith("func_")):
            return SHARED, "bk"
        if cls in LEVEL_CLASSES:
            return LEVEL, ""
        return None

    def causes(self, e, out, seen=None, via=()):
        """Everything that can first set off e's output: [(kind, detail, entity, output, via)]"""
        seen = seen if seen is not None else set()
        if (e["id"], out if not CARRIES.match(e["cls"]) else "") in seen or len(via) > 14:
            return []
        seen.add((e["id"], out if not CARRIES.match(e["cls"]) else ""))
        found = self.cause(e, out)
        if found:
            return [(found[0], found[1], e, out, via)]
        if CARRIES.match(e["cls"]):
            res = []
            for src, sout, inp in self.into.get(e["id"], []):
                if inp not in IGNORED_INPUTS:
                    res += self.causes(src, sout, seen, via + (e["name"] or e["cls"],))
            return res or [(LEVEL, "nothing in the level starts it", e, out, via)]
        rule = UNSHARED if re.match(r"^(prop_|phys_|item_|func_|npc_|xen_|point_|hlvr_|generic_actor|trigger|info_)",
                                    e["cls"]) else UNKNOWN
        return [(rule, "", e, out, via)]


def solid(e):
    """Can this stand in the way at all?"""
    if DECOR.search(e["name"]):
        return False
    if e["cls"] == "func_brush":
        return str(e["kv"].get("#cc9692c6", "0")) != "1"      # (solidity: never)
    if e["cls"].startswith("prop_dynamic") or e["cls"].startswith("prop_physics") or e["cls"] == "func_physbox":
        return bool(WAY.search(e["name"]))
    return True


def scan(path, io, everything, done):
    m = Map(path, io)
    done = [re.compile(re.escape(d).replace(r"\*", ".*") + "$", re.I) for d in done]
    old = 0
    n = 0
    flagged = {}
    for e in m.ents:
        rule = BLOCKERS.get(e["cls"])
        if not rule or not solid(e):
            continue
        n += 1
        lines, flags = [], {}
        for src, out, inp in m.into.get(e["id"], []):
            way = "opens" if inp in rule[0] else "shuts" if inp in rule[1] else None
            if not way:
                continue
            for kind, detail, root, rout, via in m.causes(src, out):
                text = "%s (%s) <- %s '%s' %s at %s%s%s  [%s]" % (
                    way, inp, root["cls"], root["name"], rout, short(root), " {%s}" % detail if detail else "",
                    "  via " + " < ".join(v.replace("[PR#]", "") for v in via) if via else "", kind)
                if text not in lines:
                    lines.append(text)
                flag = ("UNKNOWN" if kind == UNKNOWN else "OPENS UNSHARED" if way == "opens" and kind == UNSHARED
                        else "OPENS BY OBJECT" if way == "opens" and kind == OBJECT
                        else "SHUTS SHARED" if way == "shuts" and kind == SHARED
                        else "SHUTS BY OBJECT" if way == "shuts" and kind == OBJECT else None)
                if flag == "SHUTS SHARED" and (bare(e["name"]) in m.kept or any(bare(v) in m.kept for v in via)):
                    flag = None
                if flag and text not in flags.setdefault(flag, []):
                    flags[flag].append(text)
        head = "%s '%s' at %s" % (e["cls"], e["name"], short(e))
        if everything and lines:
            print("  " + head)
            for l in lines:
                print("      " + l)
        if flags and any(d.match(bare(e["name"]) or e["cls"]) for d in done):
            old += 1
            continue
        for flag, ls in flags.items():
            flagged.setdefault(flag, []).append((head, ls, len(lines)))
    print("  %d blockers; %d gone through; flagged: %s" % (n, old, ", ".join("%s %d" % (k, len(v)) for k, v in sorted(flagged.items())) or "none"))
    if not everything:
        for flag in sorted(flagged):
            for head, ls, total in flagged[flag]:
                print("  %s: %s  (%d of its %d causes)" % (flag, head, len(ls), total))
                for l in ls[:6]:
                    print("      " + l)
                if len(ls) > 6:
                    print("      ... %d more" % (len(ls) - 6))


def short(e):
    o = vec(e["kv"].get("origin"))
    return "%.0f %.0f %.0f" % o if o else "?"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__); sys.exit(1)
    io, done = shared_outputs(), {} if "--reviewed" in sys.argv else reviewed()
    for f in sorted(os.listdir(args[0])):
        if f.endswith(".vpk") and f.startswith("a") and "commentary" not in f and (len(args) < 2 or f[:-4] == args[1]):
            print("== " + f[:-4])
            try:
                scan(os.path.join(args[0], f), io, "--all" in sys.argv,
                     done.get(f[:-4], []) + done.get("Everywhere", []))
            except (ValueError, KeyError, IndexError) as err:    # one odd map shouldn't hide the rest
                print("  couldn't read: %r" % err)


if __name__ == "__main__":
    main()
