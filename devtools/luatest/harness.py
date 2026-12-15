"""Python glue for the fake Half-Life: Alyx engine (fake_engine.lua).

Game     one isolated Lua 5.1 state running the real alyxmp/main.lua against the fake engine
Scenario a list of entities spawned identically in every game (before the mod loads, like a map's entities)
Session  host (player id 1) + guest (player id 2) games, configured and relayed the way the launcher does it

See README.md. Nothing here touches the mod's files except reading them.
"""
import os
import re
from pathlib import Path

import lupa.lua51 as lupa51

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
VSCRIPTS = REPO / "mod" / "game" / "hlvr" / "scripts" / "vscripts"
FAKE_LUA = HERE / "fake_engine.lua"

DT = 1 / 30           # default frame step (s)
MAX_WORLD_CMD = 480   # Session.MaxConsoleChars: one amp_w command is at most this many characters
MAX_WORLD_WORDS = 60  # Session.MaxConsoleWords (the console cuts a command past 64 words)
MAX_WORLD_BATCH = 24


def vec(t):
    return "%s %s %s" % tuple(repr(float(c)) for c in t)


class Game:
    """One fake game process. `lua` is its private LuaRuntime; `F` is the FAKE table inside it."""

    def __init__(self, name, map="a2_quarantine_entrance", novr=False, index_base=0, scripts=VSCRIPTS, cmdline=()):
        self.name = name
        self.map = map
        self.novr = novr
        self.lua = lupa51.LuaRuntime(unpack_returned_tuples=True)
        self.G = self.lua.globals()
        cfg = self.lua.table_from({
            "scripts": str(scripts).replace("\\", "/"), "map": map, "novr": novr, "index_base": index_base,
            "cmdline": self.lua.table_from(list(cmdline)),   # launch options, e.g. ["-amplan"]
        })
        self.G["FAKE_CONFIG"] = cfg
        self._run(FAKE_LUA.read_text(encoding="utf-8"), "fake_engine.lua")
        self.F = self.G["FAKE"]
        self.cursor = 0
        self.lines = []          # every print() line so far, in order
        self.keys = {}           # scenario key -> entity
        self._drained = 0
        # small Lua helpers (evaluated once)
        self._pos = self.lua.eval("function(e) return e._origin.x, e._origin.y, e._origin.z end")
        self._setpos = self.lua.eval("function(e,x,y,z) e._origin = Vector(x,y,z) end")
        self._setvel = self.lua.eval("function(e,x,y,z) e._vel = Vector(x,y,z) end")
        self._valid = self.lua.eval("IsValidEntity")
        self._parent = self.lua.eval("function(e,p) e:SetParent(p) end")
        self._cls = self.lua.eval("function(e) return e._class end")
        self._ref = self.lua.eval("function(e) return AMP.World.RefOf(e) end")
        self._resolve = self.lua.eval("function(r,t) return AMP.World.Resolve(r,t) end")
        self._fire_out = self.lua.eval("function(e,o,a) e:FireOutput(o, a, e) end")

    def _run(self, src, chunkname):
        loader = self.lua.eval("function(s, n) local f, err = loadstring(s, '=' .. n) if not f then error(err) end return f() end")
        return loader(src, chunkname)

    # ---- entities ------------------------------------------------------------------------------
    def spawn(self, cls, name="", origin=(0, 0, 0), model="", angles=None, key=None, **kv):
        t = {"targetname": name, "origin": vec(origin), "model": model}
        if angles is not None:
            t["angles"] = vec(angles)
        t.update(kv)
        e = self.F.spawn(cls, self.lua.table_from(t))
        if key:
            self.keys[key] = e
        return e

    def e(self, key):
        return self.keys[key]

    @property
    def player(self):
        return self.F.player

    def valid(self, e):
        return bool(self._valid(e))

    def origin(self, e):
        return tuple(self._pos(e))

    def set_origin(self, e, pos):
        self._setpos(e, *pos)

    def set_velocity(self, e, v):
        """Physics velocity as GetPhysVelocity reports it (world.lua skips props at (0,0,0))."""
        self._setvel(e, *v)

    def frozen(self, e):
        return bool(e["_frozen"])

    def classname(self, e):
        return self._cls(e)

    def parent(self, e, parent):
        self._parent(e, parent)

    def fire_output(self, e, output, activator=None):
        self._fire_out(e, output, activator if activator is not None else self.player)

    def record_output(self, e, output):
        """Count the times an output fires on e (see outputs_fired)."""
        self.F.record(e, output)

    def outputs_fired(self, e=None, output=None):
        """[(output, activator)] for outputs recorded with record_output (optionally filtered)."""
        f = self.lua.eval("""function(e, o)
            local out = {}
            for _, r in ipairs(FAKE.outputlog) do
                if (e == nil or r.ent == e) and (o == nil or r.output == o) then out[#out + 1] = r end
            end
            return out
        end""")
        res = f(e, output)
        return [(res[i]["output"], res[i]["activator"]) for i in range(1, len(res) + 1)]

    def same(self, a, b):
        """Lua identity (Python == on two proxies of one Lua table is False)."""
        return bool(self.lua.eval("rawequal")(a, b))

    def teleport_player(self, pos):
        self.F.teleportPlayer(*pos)

    def hand(self, i):
        return self.player["_hmd"]["_hands"][i]

    # ---- engine-side events and console --------------------------------------------------------
    def fire_event(self, name, **fields):
        self.F.fire(name, self.lua.table_from(fields))

    def exec(self, cmd):
        """Run a console command as VConsole does for the launcher (game.Send)."""
        if not self.F.runCommand(cmd):
            raise AssertionError("%s: unknown console command %r" % (self.name, cmd))

    def advance(self, seconds, step=DT):
        t = 0.0
        while t < seconds - 1e-9:
            self.F.advance(step)
            t += step

    @property
    def now(self):
        return self.F.now

    # ---- output --------------------------------------------------------------------------------
    def drain(self):
        """New print() lines since the last drain."""
        raw = self.F.drain()
        new = raw.split("\x1e") if raw else []
        self.lines.extend(new)
        return new

    def amp_lines(self, verb=None):
        """All [AMP] lines so far (drained or not); verb filters on e.g. 'w' or 'err'."""
        self.drain()
        out = []
        for l in self.lines:
            if l.startswith("[AMP]"):
                body = l[5:]
                if verb is None or body.split(" ", 1)[0] == verb:
                    out.append(body)
        return out

    def errors(self):
        """[AMP]err lines (the mod's own pcall reports) and [FAKE] think errors."""
        self.drain()
        return [l for l in self.lines if l.startswith("[AMP]err") or l.startswith("[FAKE]")]

    def w_lines(self, kind=None):
        """World messages this game emitted, as 'kind arg arg...' strings."""
        out = [l[2:] for l in self.amp_lines("w")]
        return [l for l in out if kind is None or l.split(" ", 1)[0] == kind]

    # ---- the mod --------------------------------------------------------------------------------
    def load_mod(self):
        """What skill_manifest.cfg does on a map load: script_reload_code alyxmp/main."""
        self._run("DoIncludeScript('alyxmp/main.lua', nil)", "load_mod")

    def boot(self, player_origin=(0, 0, 0), max_wait=5.0):
        self.F.boot(self.lua.eval("Vector")(*player_origin))
        self.load_mod()
        waited = 0.0
        while not self.is_ready() and waited < max_wait:
            self.advance(DT)
            waited += DT

    def is_ready(self):
        return bool(self.G["AMP"]["ready"])

    @property
    def A(self):
        return self.G["AMP"]

    def ref_of(self, e):
        return self._ref(e)

    def resolve(self, ref, tol=None):
        return self._resolve(ref, tol)


class Scenario:
    """Entities spawned in the same order in every game, before the mod loads. Keys name them in tests."""

    def __init__(self, map="a2_quarantine_entrance"):
        self.map = map
        self.specs = []
        self.player = {}      # game name -> player position (default (0,0,0))

    def add(self, cls, key=None, name="", origin=(0, 0, 0), model="", **kv):
        self.specs.append(dict(cls=cls, key=key, name=name, origin=origin, model=model, kv=kv))
        return self

    def place_player(self, game_name, pos):
        self.player[game_name] = pos
        return self

    def build(self, game):
        for s in self.specs:
            game.spawn(s["cls"], name=s["name"], origin=s["origin"], model=s["model"], key=s["key"], **s["kv"])


class Msg:
    def __init__(self, src, dst, verb, payload, t):
        self.src, self.dst, self.verb, self.payload, self.t = src, dst, verb, payload, t

    @property
    def kind(self):
        return self.payload.split(" ", 1)[0] if self.verb == "w" else None

    def __repr__(self):
        return "Msg(%s->%s %s %s @%.2f)" % (self.src, self.dst, self.verb, self.payload, self.t)


class Session:
    """Host (id 1) and guest (id 2): two isolated games on the same map, configured and relayed like the launcher.

    hook(msg) is called for each relayed message; return False to drop it. `latency` delays delivery (s).
    Guest entity indexes start at 1000 so a test can't pass by accident through equal indexes.
    """

    def __init__(self, scenario=None, map=None, novr=False, hook=None, latency=0.0, boot=True,
                 host_pos=None, guest_pos=None, cmdline=()):
        scenario = scenario or Scenario(map or "a2_quarantine_entrance")
        self.scenario = scenario
        self.hook = hook
        self.latency = latency
        self.messages = []        # every Msg that left a game
        self._queue = []          # (due, dst Game, command)
        self.host = Game("host", scenario.map, novr=novr, index_base=0, cmdline=cmdline)
        self.guest = Game("guest", scenario.map, novr=novr, index_base=1000, cmdline=cmdline)
        self.games = {1: self.host, 2: self.guest}
        self.names = {1: "Host", 2: "Guest"}
        self.host_pos = host_pos or scenario.player.get("host", (0, 0, 0))
        self.guest_pos = guest_pos or scenario.player.get("guest", (0, 0, 0))
        # (the player entity comes first in the real engine; world entities after)
        for g, pos in ((self.host, self.host_pos), (self.guest, self.guest_pos)):
            g.F.boot(g.lua.eval("Vector")(*pos))
            scenario.build(g)
        if boot:
            self.boot()

    # ---- startup -------------------------------------------------------------------------------
    def boot(self):
        for g in self.games.values():
            g.load_mod()
        for _ in range(200):
            self.step()
            if all(g.is_ready() for g in self.games.values()):
                break
        self.apply_mp_config()
        self.step(3)    # a few frames for the first state / audits to flow

    def apply_mp_config(self):
        """Session.ApplyMpConfig (Session.cs ~338-391) for both games, then the player list."""
        for pid, g in self.games.items():
            g.exec("amp_cfg me " + self.names[pid])
            g.exec("amp_cfg mp 1")
            g.exec("amp_cfg role " + ("host" if pid == 1 else "client"))
            g.exec("amp_cfg id %d" % pid)
            for other, name in self.names.items():
                if other != pid:
                    g.exec("amp_p %d %s" % (other, name))

    # ---- stepping and relay --------------------------------------------------------------------
    def step(self, frames=1, dt=DT):
        for _ in range(frames):
            for g in self.games.values():
                g.advance(dt, step=dt)
            self._collect()
            self._deliver(self.host.now)

    def run(self, seconds, dt=DT):
        self.step(int(round(seconds / dt)), dt)

    def _collect(self):
        outbox = {1: [], 2: []}      # dst id -> amp_w entries
        for pid, g in self.games.items():
            dst = 2 if pid == 1 else 1
            for line in g.drain():
                if not line.startswith("[AMP]"):
                    continue
                verb, _, payload = line[5:].partition(" ")
                if verb not in ("w", "s"):
                    continue
                m = Msg(pid, dst, verb, payload, g.now)
                self.messages.append(m)
                if self.hook and self.hook(m) is False:
                    continue
                if verb == "w":
                    outbox[dst].append("%d %s" % (pid, payload))
                else:
                    self._queue.append((g.now + self.latency, dst, "amp_s %d %s" % (pid, payload)))
        for dst, entries in outbox.items():
            self._flush_world(dst, entries)

    def _flush_world(self, dst, entries):
        """Session.FlushWorld: batches of at most 24 entries, 480 characters and 60 words per amp_w command."""
        sb = "amp_w"
        n = 0
        words = 1
        due = self.host.now + self.latency
        for entry in entries:
            w = 2 + entry.count(" ")
            if n and (len(sb) + len(entry) + 3 > MAX_WORLD_CMD or words + w > MAX_WORLD_WORDS or n >= MAX_WORLD_BATCH):
                self._queue.append((due, dst, sb))
                sb, n, words = "amp_w", 0, 1
            sb += " ~ " + entry
            n += 1
            words += w
        if len(sb) > 5:
            self._queue.append((due, dst, sb))

    def _deliver(self, now):
        keep = []
        for due, dst, cmd in self._queue:
            if due <= now:
                self.games[dst].exec(cmd)
            else:
                keep.append((due, dst, cmd))
        self._queue = keep

    # ---- inspection ----------------------------------------------------------------------------
    def sent(self, src=None, kind=None):
        """Relayed world messages (optionally from one game / of one kind)."""
        return [m for m in self.messages
                if m.verb == "w" and (src is None or m.src == src) and (kind is None or m.kind == kind)]

    def errors(self):
        return {g.name: g.errors() for g in self.games.values() if g.errors()}

    def inject(self, dst, from_id, payload):
        """Deliver a world message as if the launcher had relayed it (e.g. 'pg =x@1,2,3')."""
        self.games[dst].exec("amp_w ~ %d %s" % (from_id, payload))
