"""Dump a Half-Life: Alyx map's entities (class, name, position, keyvalues, outputs) as text.

Usage:
  ents.py <map.vpk | file.vents_c> [filter]      e.g. ents.py "...\\maps\\a1_intro_world_2.vpk" lab_door

Reads the compiled entity lumps (maps/<map>/entities/*.vents_c) straight from the map's VPK: binary KV3 v1
("\\x013VK", LZ4) holding m_entityKeyValues[] with m_keyValuesData (hashed keyvalues) and m_connections
(outputs). Key names are MurmurHash2 hashes; the names in KNOWN_KEYS are recognised, the rest print as #hash.
A filter keeps entities whose text (class, name, model, keyvalues or outputs) contains it, case-insensitively.
Format details follow ValveResourceFormat (BinaryKV3, EntityLump). Pure Python, no dependencies.
"""
import os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vpkgrep  # noqa: E402


def lz4_block(src, size):
    dst = bytearray()
    i, n = 0, len(src)
    while i < n:
        tok = src[i]; i += 1
        lit = tok >> 4
        if lit == 15:
            while True:
                b = src[i]; i += 1; lit += b
                if b != 255:
                    break
        dst += src[i:i + lit]; i += lit
        if i >= n or len(dst) >= size:
            break
        off = src[i] | (src[i + 1] << 8); i += 2
        ml = tok & 15
        if ml == 15:
            while True:
                b = src[i]; i += 1; ml += b
                if b != 255:
                    break
        ml += 4
        start = len(dst) - off
        if off >= ml:
            dst += dst[start:start + ml]
        else:
            for k in range(ml):
                dst.append(dst[start + k])
    return bytes(dst)


class KV3:
    """Binary KV3 v1 (magic 0x4B563301), as ValveResourceFormat reads it."""

    def __init__(self, data):
        magic, = struct.unpack_from("<I", data, 0)
        if magic != 0x4B563301:
            raise ValueError("not KV3 v1: %08x" % magic)
        comp, self.nbytes, nints, neight = struct.unpack_from("<iiii", data, 20)
        if comp == 0:
            length, = struct.unpack_from("<i", data, 36)
            buf = data[40:40 + length]
        elif comp == 1:
            usize, = struct.unpack_from("<i", data, 36)
            buf = lz4_block(data[40:], usize)
        else:
            raise ValueError("compression %d not supported" % comp)
        self.buf = buf
        self.bpos = 0                           # binary bytes region
        p = (self.nbytes + 3) & ~3
        nstrings, = struct.unpack_from("<i", buf, p)
        self.ipos = p + 4                       # integers region (after the string count)
        q = p + nints * 4
        q = (q + 7) & ~7
        self.epos = q                           # eight-byte values
        q += neight * 8
        self.strings = []
        for _ in range(nstrings):
            e = buf.index(b"\0", q)
            self.strings.append(buf[q:e].decode("utf-8", "replace"))
            q = e + 1
        self.types = buf[q:len(buf) - 4]
        self.tpos = 0
        self.root = self.value(None, *self.rtype())

    def int(self):
        v, = struct.unpack_from("<i", self.buf, self.ipos); self.ipos += 4
        return v

    def rtype(self):
        t = self.types[self.tpos]; self.tpos += 1
        flag = 0
        if t & 0x80:
            t &= 0x3F
            flag = self.types[self.tpos]; self.tpos += 1
        return t, flag

    def node(self):
        sid = self.int()
        name = "" if sid == -1 else self.strings[sid]
        return name, self.value(name, *self.rtype())

    def value(self, name, t, flag):
        b = self.buf
        if t == 1: return None
        if t == 2:
            v = b[self.bpos] != 0; self.bpos += 1; return v
        if t in (3, 4, 5):
            fmt = {3: "<q", 4: "<Q", 5: "<d"}[t]
            v, = struct.unpack_from(fmt, b, self.epos); self.epos += 8; return v
        if t == 6:
            sid = self.int(); return "" if sid == -1 else self.strings[sid]
        if t == 7:
            n = self.int(); v = b[self.bpos:self.bpos + n]; self.bpos += n; return bytes(v)
        if t == 8:
            return [self.value(None, *self.rtype()) for _ in range(self.int())]
        if t == 9:
            return dict(self.node() for _ in range(self.int()))
        if t == 10:
            n = self.int(); st, sf = self.rtype()
            return [self.value(None, st, sf) for _ in range(n)]
        if t == 11: return self.int()
        if t == 12:
            v, = struct.unpack_from("<I", b, self.ipos); self.ipos += 4; return v
        if t == 13: return True
        if t == 14: return False
        if t == 15: return 0
        if t == 16: return 1
        if t == 17: return 0.0
        if t == 18: return 1.0
        if t == 19:
            v, = struct.unpack_from("<f", b, self.ipos); self.ipos += 4; return v
        raise ValueError("KV3 type %d not supported (key %r)" % (t, name))


def murmur2(key, seed=0x31415926):
    data = key.lower().encode()
    m, n = 0x5BD1E995, len(data)
    h = (seed ^ n) & 0xFFFFFFFF
    i = 0
    while n - i >= 4:
        k, = struct.unpack_from("<I", data, i)
        k = (k * m) & 0xFFFFFFFF; k ^= k >> 24; k = (k * m) & 0xFFFFFFFF
        h = (h * m) & 0xFFFFFFFF; h ^= k
        i += 4
    rest = n - i
    if rest == 3: h ^= data[i + 2] << 16
    if rest >= 2: h ^= data[i + 1] << 8
    if rest >= 1:
        h ^= data[i]; h = (h * m) & 0xFFFFFFFF
    h ^= h >> 13; h = (h * m) & 0xFFFFFFFF; h ^= h >> 15
    return h


KNOWN_KEYS = """classname targetname origin angles model parentname spawnflags wait speed lip locked startdisabled
start_disabled startlocked spawnpos movedir health damage sounds noise1 noise2 locked_sound unlocked_sound
filtername target scripts vscripts thinkfunction hammeruniqueid ignoreclipdirection disableshadows renderamt
rendercolor skin bodygroups distance returnspeed opendir forceclosed opendirection slavename hardware
spawnflagswrap pitch yaw roll scale message delay entitytemplate template01 template02 template03 interacttype
animinteracttype startcompletion returntocompletion returntocompletiondelay returntocompletionamount
returntocompletionstyle enablereturntocompletion onlyrunforward onlyrunbackward allowgravitygunpull
disableinteraction interactionboneName handposeentity lockonpickup completionsoundevent useonlyonce
defaultanim defaultanimloop initialstate wait_time togglebutton use_once moving_sound stop_sound sound_stop
sound_move movesound stopsound blockdamage dmg forceclosed rotation_distance always_fire_blocked_outputs
spawnposition loopmovesound teleport_follows_movement""".split()
KEY_NAMES = {murmur2(k): k for k in KNOWN_KEYS}


def read_cstr(b, p):
    e = b.index(b"\0", p)
    return b[p:e].decode("utf-8", "replace"), e + 1


def entity_keys(blob):
    """m_keyValuesData: version, hashed count, named count, then (hash, [name], type, value) entries."""
    out = {}
    if not blob or len(blob) < 12:
        return out
    _, nhashed, nnamed = struct.unpack_from("<III", blob, 0)
    p = 12
    try:
        for i in range(nhashed + nnamed):
            h, = struct.unpack_from("<I", blob, p); p += 4
            name = KEY_NAMES.get(h, "#%08x" % h)
            if i >= nhashed:
                name, p = read_cstr(blob, p)
            t, = struct.unpack_from("<I", blob, p); p += 4
            if t in (0x1E, 0x02):
                v, p = read_cstr(blob, p)
            elif t == 0x06:
                v = blob[p] != 0; p += 1
            elif t in (0x01,):
                v, = struct.unpack_from("<f", blob, p); p += 4; v = round(v, 3)
            elif t in (0x05, 0x25):
                v, = struct.unpack_from("<i" if t == 5 else "<I", blob, p); p += 4
            elif t == 0x09:
                v = tuple(blob[p:p + 4]); p += 4
            elif t in (0x1A, 0x21):
                v, = struct.unpack_from("<q" if t == 0x1A else "<Q", blob, p); p += 8
            elif t in (0x03, 0x0E, 0x27):
                v = tuple(round(x, 2) for x in struct.unpack_from("<fff", blob, p)); p += 12
            else:
                out["!"] = "unknown field type 0x%x" % t
                break
            out[name] = v
    except (struct.error, ValueError) as e:
        out["!"] = str(e)
    return out


def lumps_from(path):
    if path.lower().endswith(".vents_c"):
        with open(path, "rb") as f:
            yield os.path.basename(path), f.read()
        return
    for name, data in vpkgrep.read_matching(path, "/entities/", ".vents_c"):
        yield name, data


def resource_data(blob):
    """The DATA block of a compiled resource (header: size, version, type version, block offset, count)."""
    boff, bcount = struct.unpack_from("<II", blob, 8)
    p = 8 + boff
    for i in range(bcount):
        tag = blob[p:p + 4]
        off, size = struct.unpack_from("<II", blob, p + 4)
        if tag == b"DATA":
            return blob[p + 4 + off:p + 4 + off + size]
        p += 12
    raise ValueError("no DATA block")


def entities(path):
    for lump, blob in lumps_from(path):
        root = KV3(resource_data(blob)).root
        for ent in root.get("m_entityKeyValues", []):
            kv = entity_keys(ent.get("m_keyValuesData"))
            conns = []
            for c in ent.get("m_connections") or []:
                conns.append("%s -> %s.%s(%s) delay %s%s" % (
                    c.get("m_outputName"), c.get("m_targetName"), c.get("m_inputName"),
                    c.get("m_overrideParam", ""), round(c.get("m_flDelay", 0.0), 2),
                    "" if c.get("m_nTimesToFire", -1) == -1 else " x%d" % c.get("m_nTimesToFire")))
            yield lump, kv, conns


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    flt = sys.argv[2].lower() if len(sys.argv) > 2 else None
    for lump, kv, conns in entities(sys.argv[1]):
        head = "%s '%s' at %s" % (kv.get("classname", "?"), kv.get("targetname", ""), kv.get("origin", "?"))
        rest = {k: v for k, v in kv.items() if k not in ("classname", "targetname", "origin")}
        text = "\n".join([head, "  " + repr(rest)] + ["  " + c for c in conns])
        if flt and flt not in text.lower():
            continue
        print("[%s] %s\n" % (os.path.basename(lump), text))


if __name__ == "__main__":
    main()
