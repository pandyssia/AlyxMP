-- Fake Half-Life: Alyx VScript engine, just enough to run the real AlyxMP Lua (main.lua, world.lua, ...).
-- Loaded once per game instance into its own Lua state by harness.py (Lua 5.1 via lupa). See README.md for
-- what is faithful and what is stubbed.
--
-- Contract: harness.py sets the global FAKE_CONFIG = { scripts = <vscripts dir>, map = ..., novr = bool,
-- index_base = n } before running this file. Everything the tests drive lives in the FAKE table.

local cfg = FAKE_CONFIG
local rawprint = print

FAKE = {
    now = 0,
    printed = {},        -- every print() line, in order (also kept in FAKE.log below for the whole run)
    log = {},            -- all printed lines since boot (never drained)
    console = {},        -- every SendToConsole() command string
    commands = {},       -- Convars:RegisterCommand registry: name -> fn
    convars = {},        -- Convars:GetInt etc. values (tests may set)
    cmdline = {},        -- GlobalSys:CommandLineCheck flags that are "on", e.g. FAKE.cmdline["-novr"]=true
    listeners = {},      -- game event listeners: id -> {event, fn}
    nextListener = 1,
    ents = {},           -- every live entity, in index order
    byIndex = {},        -- index -> entity (live only)
    nextIndex = (cfg.index_base or 0) + 1,
    pending = {},        -- DoEntFire / async spawn queue: {due=, fn=}
    fired = {},          -- log of inputs delivered through DoEntFireByInstanceHandle: {ent, input, value}
    sounds = {}, particles = {}, debugdraw = 0, boxes = {}, texts = {},
    gaps = {},           -- engine functions that were called but are only stubbed (name -> count)
    floor = nil,         -- if set, a z plane TraceLine hits (traces otherwise never hit anything)
    ground = nil,        -- or a function (x, y) -> the ground's height there, nil for none
    solid_player = nil,  -- traces straight down hit the player's hull too (unless ignored)
    outputlog = {},      -- F.record(ent, output) appends {ent, output, activator} here
}
local F = FAKE
if cfg.novr then F.cmdline["-novr"] = true end
for _, flag in ipairs(cfg.cmdline or {}) do F.cmdline[flag] = true end

local function gap(name) F.gaps[name] = (F.gaps[name] or 0) + 1 end

-------------------------------------------------------------------------------------------------
-- print capture

function print(...)
    local parts = { ... }
    for i = 1, #parts do parts[i] = tostring(parts[i]) end
    local line = table.concat(parts, "\t")
    table.insert(F.printed, line)
    table.insert(F.log, line)
end

function F.drain()
    local out = table.concat(F.printed, "\30")
    F.printed = {}
    return out
end

-------------------------------------------------------------------------------------------------
-- Vector / QAngle

local V = {}
V.__index = V
local function vec(x, y, z) return setmetatable({ x = x or 0, y = y or 0, z = z or 0 }, V) end
function V.__add(a, b) return vec(a.x + b.x, a.y + b.y, a.z + b.z) end
function V.__sub(a, b) return vec(a.x - b.x, a.y - b.y, a.z - b.z) end
function V.__mul(a, b)
    if type(a) == "number" then return vec(a * b.x, a * b.y, a * b.z) end
    if type(b) == "number" then return vec(a.x * b, a.y * b, a.z * b) end
    return vec(a.x * b.x, a.y * b.y, a.z * b.z)
end
function V.__div(a, b) return vec(a.x / b, a.y / b, a.z / b) end
function V.__unm(a) return vec(-a.x, -a.y, -a.z) end
function V.__eq(a, b) return a.x == b.x and a.y == b.y and a.z == b.z end
function V.__tostring(a) return string.format("Vector(%g, %g, %g)", a.x, a.y, a.z) end
function V:Length() return math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z) end
function V:Length2D() return math.sqrt(self.x * self.x + self.y * self.y) end
function V:LengthSqr() return self.x * self.x + self.y * self.y + self.z * self.z end
function V:Dot(o) return self.x * o.x + self.y * o.y + self.z * o.z end
function V:Cross(o) return vec(self.y * o.z - self.z * o.y, self.z * o.x - self.x * o.z, self.x * o.y - self.y * o.x) end
function V:Normalized()
    local l = self:Length()
    if l == 0 then return vec(0, 0, 0) end
    return vec(self.x / l, self.y / l, self.z / l)
end
function V:Normalize()
    local l = self:Length()
    if l > 0 then self.x, self.y, self.z = self.x / l, self.y / l, self.z / l end
    return l
end
function V:Lerp(o, f) return self + (o - self) * f end
function V:Length2DSqr() return self.x * self.x + self.y * self.y end
Vector = vec

local Q = {}
Q.__index = Q
function QAngle(x, y, z) return setmetatable({ x = x or 0, y = y or 0, z = z or 0 }, Q) end
function Q.__eq(a, b) return a.x == b.x and a.y == b.y and a.z == b.z end
function Q.__tostring(a) return string.format("QAngle(%g, %g, %g)", a.x, a.y, a.z) end
local function rad(d) return d * math.pi / 180 end
local function axes(a)
    local sp, cp = math.sin(rad(a.x)), math.cos(rad(a.x))
    local sy, cy = math.sin(rad(a.y)), math.cos(rad(a.y))
    local sr, cr = math.sin(rad(a.z)), math.cos(rad(a.z))
    local f = vec(cp * cy, cp * sy, -sp)
    local r = vec(-sr * sp * cy + cr * sy, -sr * sp * sy - cr * cy, -sr * cp)
    local u = vec(cr * sp * cy + sr * sy, cr * sp * sy - sr * cy, cr * cp)
    return f, r, u
end
function Q:Forward() local f = axes(self) return f end
function Q:Left() local _, r = axes(self) return -r end
function Q:Up() local _, _, u = axes(self) return u end
F.axes = axes

-------------------------------------------------------------------------------------------------
-- entities

local E = {}            -- methods shared by every entity
E.__index = E
local P = setmetatable({}, { __index = E })   -- player-only methods (GetHMDAvatar... exist only on players)
P.__index = P

local NPC_CLASSES = {}
for c in ("npc_combine_s npc_zombie npc_antlion npc_headcrab npc_headcrab_black npc_headcrab_runner npc_headcrab_armored npc_headcrab_fast npc_manhack npc_turret_floor npc_barnacle npc_bullseye npc_enemyfinder npc_furniture npc_citizen npc_proxy npc_alyx npc_barney npc_vortigaunt"):gmatch("%S+") do NPC_CLASSES[c] = true end
F.NPC_CLASSES = NPC_CLASSES
local MAKERS = { npc_maker = true, npc_template_maker = true }

local function parseVec(s)
    if type(s) == "table" then return vec(s.x, s.y, s.z) end
    if type(s) ~= "string" then return vec(0, 0, 0) end
    local x, y, z = s:match("^%s*(%-?[%d%.eE%+%-]+)%s+(%-?[%d%.eE%+%-]+)%s+(%-?[%d%.eE%+%-]+)")
    return vec(tonumber(x) or 0, tonumber(y) or 0, tonumber(z) or 0)
end

local function newEnt(class, kv, meta)
    kv = kv or {}
    local idx = F.nextIndex
    F.nextIndex = idx + 1
    local e = setmetatable({
        _class = class, _name = kv.targetname or "", _model = kv.model or "", _idx = idx, _valid = true,
        _origin = parseVec(kv.origin), _angles = QAngle(0, 0, 0), _attrs = {}, _outputs = {}, _thinks = {},
        _kv = kv, _health = 0, _frozen = false, _vel = vec(0, 0, 0), _angvel = vec(0, 0, 0),
        _parent = nil, _owner = nil, _children = {}, _center = vec(0, 0, 0), _graph = {}, _alpha = 255,
        _cycle = 0, _scale = 1, _mass = 10,
    }, meta or E)
    if kv.angles then local a = parseVec(kv.angles) e._angles = QAngle(a.x, a.y, a.z) end
    -- bounding box, relative to the origin like the engine's (a trigger's volume): kv mins/maxs, else 16x16x16
    e._mins = kv.mins and parseVec(kv.mins) or vec(-8, -8, 0)
    e._maxs = kv.maxs and parseVec(kv.maxs) or vec(8, 8, 16)
    if NPC_CLASSES[class] and class ~= "npc_bullseye" then e._health = tonumber(kv.health) or 100 end
    table.insert(F.ents, e)
    F.byIndex[idx] = e
    return e
end

function IsValidEntity(e) return type(e) == "table" and e._valid == true end

function E:GetClassname() return self._class end
function E:GetName() return self._name end
function E:SetEntityName(n) self._name = n end
function E:GetModelName() return self._model end
function E:SetModel(m) self._model = m end
function E:GetEntityIndex() return self._idx end
function E:entindex() return self._idx end
function E:IsNull() return not self._valid end
function E:GetOrigin() return vec(self._origin.x, self._origin.y, self._origin.z) end
E.GetAbsOrigin = E.GetOrigin
function E:GetLocalOrigin() return self:GetOrigin() end
function E:SetOrigin(v) self._origin = vec(v.x, v.y, v.z) end
E.SetAbsOrigin = E.SetOrigin
E.SetLocalOrigin = E.SetOrigin
function E:GetAngles() return QAngle(self._angles.x, self._angles.y, self._angles.z) end
E.GetAbsAngles = E.GetAngles
function E:SetAngles(x, y, z)
    if type(x) == "table" then x, y, z = x.x, x.y, x.z end
    self._angles = QAngle(x, y, z)
end
E.SetLocalAngles = E.SetAngles
E.GetLocalAngles = E.GetAngles
E.SetAbsAngles = E.SetAngles
function E:GetForwardVector() local f = axes(self._angles) return f end
function E:GetRightVector() local _, r = axes(self._angles) return r end
function E:GetUpVector() local _, _, u = axes(self._angles) return u end
function E:GetCenter() return self._origin + self._center end
function E:GetBoundingMins() return vec(self._mins.x, self._mins.y, self._mins.z) end
function E:GetBoundingMaxs() return vec(self._maxs.x, self._maxs.y, self._maxs.z) end
function E:EyePosition() return self._origin + vec(0, 0, 64) end
function E:EyeAngles() return self:GetAngles() end

function E:Attribute_SetIntValue(k, v) self._attrs[k] = v end
function E:Attribute_GetIntValue(k, d) local v = self._attrs[k] if v == nil then return d end return math.floor(v) end
function E:Attribute_SetFloatValue(k, v) self._attrs[k] = v end
function E:Attribute_GetFloatValue(k, d) local v = self._attrs[k] if v == nil then return d end return v end
function E:Attribute_SetStringValue(k, v) self._attrs[k] = v end
function E:Attribute_GetStringValue(k, d) local v = self._attrs[k] if v == nil then return d end return v end

function E:GetMoveParent() if self._parent and self._parent._valid then return self._parent end return nil end
function E:SetParent(p, attach)
    if self._parent then self._parent._children[self] = nil end
    self._parent = p
    if p then p._children[self] = true end
end
function E:FollowEntity(p, bonemerge) self:SetParent(p) end
function E:GetOwner() return self._owner end
function E:SetOwner(o) self._owner = o end
function E:GetOwnerEntity() return self._owner end

function E:Kill()
    if not self._valid then return end
    self._valid = false
    F.byIndex[self._idx] = nil
    for i, e in ipairs(F.ents) do if e == self then table.remove(F.ents, i) break end end
    if self._parent then self._parent._children[self] = nil end
end

function E:RedirectOutput(output, fname, target)
    local list = self._outputs[output]
    if not list then list = {} self._outputs[output] = list end
    table.insert(list, { fname = fname, target = target })
end

-- Fire the output's connections: each redirected hook is called as _G[fname](target, { activator =, caller = }).
-- The map's own connections (what the output does in the real game) are not modelled; tests can add them
-- with F.connect(ent, output, fn).
function E:FireOutput(output, activator, caller, param, delay)
    local list = self._outputs[output]
    if not list then return end
    local copy = {}
    for i, h in ipairs(list) do copy[i] = h end
    for _, h in ipairs(copy) do
        if h.fname then
            local fn = _G[h.fname]
            if not fn then error("FakeEngine: RedirectOutput target function '" .. tostring(h.fname) .. "' is not a global") end
            fn(h.target or self, { activator = activator, caller = caller or self, value = param })
        elseif h.fn then
            h.fn(self, { activator = activator, caller = caller or self, value = param })
        end
    end
end
function F.connect(ent, output, fn)
    local l = ent._outputs[output]
    if not l then l = {} ent._outputs[output] = l end
    l[#l + 1] = { fn = fn }
end

function E:DisableMotion() self._frozen = true end
function E:EnableMotion() self._frozen = false end
function E:SetVelocity(v) self._vel = vec(v.x, v.y, v.z) end
function E:GetVelocity() return vec(self._vel.x, self._vel.y, self._vel.z) end
function E:ApplyAbsVelocityImpulse(v) self._vel = self._vel + v end
function E:GetMass() return self._mass end

function E:IsNPC() return NPC_CLASSES[self._class] == true end
function E:IsAlive() return self._health > 0 end
function E:GetHealth() return self._health end
function E:SetHealth(h) self._health = h end
function E:GetMaxHealth() return 100 end
function E:TakeDamage(info)
    local was = self._health
    self._health = self._health - (info.damage or 0)
    if was > 0 and self._health <= 0 then
        self._health = 0
        FireGameEvent("entity_killed", { entindex_killed = self._idx, entindex_attacker = info.attacker and info.attacker._idx or 0 })
    end
end
function E:NpcForceGoPosition(...) gap("NpcForceGoPosition") end

function E:SetThink(fn, name, delay)
    self._thinks[name or "default"] = { fn = fn, due = F.now + (delay or 0) }
end
function E:StopThink(name) self._thinks[name or "default"] = nil end

function E:GetCycle() return self._cycle end
function E:SetCycle(c) self._cycle = c end
function E:GetSequence() return self._seq or "" end
function E:SetGraphParameterInt(k, v) self._graph[k] = v end
E.SetGraphParameterFloat = E.SetGraphParameterInt
E.SetGraphParameterBool = E.SetGraphParameterInt
E.SetGraphParameterVector = E.SetGraphParameterInt
function E:SetRenderAlpha(a) self._alpha = a end
function E:SetAbsScale(s) self._scale = s end
function E:ScriptLookupAttachment(n) gap("ScriptLookupAttachment") return 1 end
function E:GetAttachmentOrigin(i) gap("GetAttachmentOrigin") return self:GetOrigin() end
function E:GetAttachmentForward(i) gap("GetAttachmentForward") return self:GetForwardVector() end
-- a VR hand's attached weapon or tool (tests set hand._attached)
function E:GetHandAttachment() return self._attached end
function E:GetChildren()
    local out = {}
    for c in pairs(self._children or {}) do out[#out + 1] = c end
    return out
end
function E:SetBodygroup() end
function E:SetSkin() end
function E:SetRenderColor() end
function E:EmitSound(n) table.insert(F.sounds, { n, self }) end
function E:SetContextThink(name, fn, delay) self:SetThink(fn, name, delay) end

-- the player. VR: a head ("hmd_avatar") and two hands exist; NoVR has none of them.
function P:GetHMDAvatar() return self._hmd end
function P:GetHMDAnchor() return self._anchor end
function P:IsVRControllerButtonPressed() return false end
function P:EyePosition() return self._origin + vec(0, 0, self._eyeheight) end
function P:EyeAngles() return self._eyeang or self:GetAngles() end
function P:GetPlayerName() return "Player" end

local H = setmetatable({}, { __index = E })   -- hmd avatar
H.__index = H
function H:GetVRHand(i) return self._hands[i] end

function F.makePlayer(origin)
    local p = newEnt("player", { targetname = "", origin = origin or vec(0, 0, 0) }, P)
    p._health = 100
    p._eyeheight = 64
    if not F.cmdline["-novr"] then
        local hmd = newEnt("hmd_avatar", {}, H)
        hmd._origin = p._origin + vec(0, 0, 64)
        hmd._hands = {}
        for i = 0, 1 do
            local hand = newEnt("hand_avatar", { targetname = "" })
            hand._origin = p._origin + vec(i == 0 and -14 or 14, 12, 40)
            hand._owner = hmd
            hmd._hands[i] = hand
        end
        local anchor = newEnt("info_hmd_anchor", {})
        anchor._origin = p._origin
        p._hmd, p._anchor = hmd, anchor
        hmd._player = p
    end
    F.player = p
    return p
end

-- keep the VR head with the player when a test moves it with F.teleportPlayer
function F.teleportPlayer(x, y, z)
    local p = F.player
    local d = vec(x, y, z) - p._origin
    p._origin = vec(x, y, z)
    if p._hmd then
        p._hmd._origin = p._hmd._origin + d
        for i = 0, 1 do p._hmd._hands[i]._origin = p._hmd._hands[i]._origin + d end
        p._anchor._origin = p._anchor._origin + d
    end
end

-- Entities
Entities = {}
function Entities:GetLocalPlayer() return F.player end
function Entities:First() return F.ents[1] end
function Entities:Next(e)
    if not e then return nil end
    for i, c in ipairs(F.ents) do
        if c == e then return F.ents[i + 1] end
    end
    -- e was killed: continue with the first live entity with a higher index
    for _, c in ipairs(F.ents) do if c._idx > e._idx then return c end end
    return nil
end
local function after(start)
    local from = 1
    if start then
        from = nil
        for i, c in ipairs(F.ents) do if c == start then from = i + 1 break end end
        if not from then for i, c in ipairs(F.ents) do if c._idx > start._idx then from = i break end end end
        from = from or (#F.ents + 1)
    end
    return from
end
function Entities:FindByClassname(start, class)
    for i = after(start), #F.ents do if F.ents[i]._class == class then return F.ents[i] end end
end
function Entities:FindByName(start, name)
    for i = after(start), #F.ents do if F.ents[i]._name == name then return F.ents[i] end end
end
function Entities:FindAllByClassname(class)
    local out = {}
    for _, e in ipairs(F.ents) do if e._class == class then out[#out + 1] = e end end
    return out
end
function Entities:FindAllByName(name)
    local out = {}
    for _, e in ipairs(F.ents) do if e._name == name then out[#out + 1] = e end end
    return out
end
function Entities:FindAllInSphere(origin, radius)
    local out = {}
    for _, e in ipairs(F.ents) do if (e._origin - origin):Length() <= radius then out[#out + 1] = e end end
    return out
end
function Entities:FindByClassnameWithin(start, class, origin, radius)
    for i = after(start), #F.ents do
        local e = F.ents[i]
        if e._class == class and (e._origin - origin):Length() <= radius then return e end
    end
end
function Entities:FindByClassnameNearest(class, origin, radius)
    local best, bd = nil, radius or 1e9
    for _, e in ipairs(F.ents) do
        local d = (e._origin - origin):Length()
        if e._class == class and d <= bd then best, bd = e, d end
    end
    return best
end
function Entities:FindInSphere(start, origin, radius)
    for i = after(start), #F.ents do
        if (F.ents[i]._origin - origin):Length() <= radius then return F.ents[i] end
    end
end
function EntIndexToHScript(i) return F.byIndex[i] end

-- spawning
function F.spawn(class, kv)
    local e = newEnt(class, kv)
    return e
end
function SpawnEntityFromTableSynchronous(class, kv) return F.spawn(class, kv) end
function SpawnEntityFromTableAsynchronous(class, kv, cb, ctx)
    local e = F.spawn(class, kv)
    if kv and kv.vscripts then
        local path = kv.vscripts
        if not path:match("%.lua$") then path = path .. ".lua" end
        DoIncludeScript(path, nil)
        if rawget(_G, "Precache") then Precache({}) end
    end
    table.insert(F.pending, { due = F.now + 0.01, fn = function() if cb then cb(e) end end })
    return e
end
function PrecacheModel() end
function PrecacheResource() end

-- console / convars
local function tokenize(s)
    -- like the Source console: whitespace separates, quotes group, ':' outside quotes separates too
    local out, cur, inq = {}, {}, false
    local function flush() if #cur > 0 then out[#out + 1] = table.concat(cur) cur = {} end end
    for i = 1, #s do
        local c = s:sub(i, i)
        if c == '"' then
            if inq then out[#out + 1] = table.concat(cur) cur = {} end
            inq = not inq
        elseif inq then cur[#cur + 1] = c
        elseif c:match("%s") or c == ":" then flush()
        else cur[#cur + 1] = c end
    end
    flush()
    return out
end

function F.runCommand(cmd)
    local toks = tokenize(cmd)
    local name = table.remove(toks, 1)
    local fn = name and F.commands[name]
    if fn then
        fn(name, unpack(toks))
        return true
    end
    return false
end

function SendToConsole(cmd)
    table.insert(F.console, cmd)
    F.runCommand(cmd)
end

Convars = {}
function Convars:RegisterCommand(name, fn, help, flags) F.commands[name] = fn end
function Convars:GetInt(n) local v = F.convars[n] if v == nil then return nil end return math.floor(tonumber(v) or 0) end
function Convars:GetFloat(n) local v = F.convars[n] if v == nil then return nil end return tonumber(v) end
function Convars:GetBool(n) local v = F.convars[n] if v == nil then return false end return v == true or v == 1 or v == "1" end
function Convars:GetStr(n) local v = F.convars[n] if v == nil then return nil end return tostring(v) end
function Convars:SetInt(n, v) F.convars[n] = v end
Convars.SetFloat, Convars.SetBool, Convars.SetStr = Convars.SetInt, Convars.SetInt, Convars.SetInt

GlobalSys = {}
function GlobalSys:CommandLineCheck(flag) return F.cmdline[flag] == true end
function GlobalSys:CommandLineInt(flag, d) return d end

-- game events
function ListenToGameEvent(event, fn, ctx)
    local id = F.nextListener
    F.nextListener = id + 1
    F.listeners[id] = { event = event, fn = fn }
    return id
end
function StopListeningToGameEvent(id) F.listeners[id] = nil end
function FireGameEvent(event, info)
    local ids = {}
    for id, l in pairs(F.listeners) do if l.event == event then ids[#ids + 1] = id end end
    table.sort(ids)
    for _, id in ipairs(ids) do
        local l = F.listeners[id]
        if l then l.fn(info or {}) end
    end
end
function F.fire(event, info) FireGameEvent(event, info) end

-- time
function Time() return F.now end
function FrameTime() return F.dt or (1 / 64) end
function GetMapName() return cfg.map end
function RandomFloat(a, b) return a + math.random() * (b - a) end
function RandomInt(a, b) return math.random(a, b) end
math.randomseed(12345)

-- delayed inputs
function DoEntFireByInstanceHandle(ent, input, value, delay, activator, caller)
    table.insert(F.pending, { due = F.now + (delay or 0), fn = function()
        if not IsValidEntity(ent) then return end
        table.insert(F.fired, { ent = ent, input = input, value = value })
        local i = input:lower()
        if i == "kill" then ent:Kill()
        elseif i == "sethealth" then ent._health = tonumber(value) or 0
        elseif i == "break" then
            ent:FireOutput("OnBreak", activator, caller)
            FireGameEvent("break_prop", { entindex = ent._idx })
            ent:Kill()
        elseif i == "press" then ent:FireOutput("OnPressed", activator, caller)
        elseif i == "open" then ent:FireOutput("OnOpen", activator, caller)
        elseif i == "close" then ent:FireOutput("OnClose", activator, caller)
        else gap("input:" .. input) end
    end })
end
function DoEntFire(target, input, value, delay, activator, caller)
    for _, e in ipairs(F.ents) do
        if e._name == target then DoEntFireByInstanceHandle(e, input, value, delay, activator, caller) end
    end
end

-- damage
function CreateDamageInfo(inflictor, attacker, force, pos, damage, dtype)
    return { inflictor = inflictor, attacker = attacker, force = force, pos = pos, damage = damage, type = dtype }
end
function DestroyDamageInfo() end

-- physics queries
function GetPhysVelocity(e) return e._vel end
function SetPhysAngularVelocity(e, v) e._angvel = v end

-- traces: no world geometry; optionally a floor plane
function TraceLine(t)
    t.hit, t.startsolid = false, false
    t.pos, t.fraction = t.endpos, 1
    local floor = F.floor
    if F.ground and t.startpos then floor = F.ground(t.startpos.x, t.startpos.y) end
    if F.solid_player and t.startpos and F.player and t.ignore ~= F.player then
        local o = F.player:GetOrigin()
        if math.abs(t.startpos.x - o.x) < 16 and math.abs(t.startpos.y - o.y) < 16 and t.startpos.z > o.z then
            if t.startpos.z < o.z + 72 then
                t.hit, t.startsolid, t.pos, t.fraction, t.enthit = true, true, t.startpos, 0, F.player
                return true
            end
            floor = o.z + 72
        end
    end
    if floor and t.startpos and t.endpos then
        local a, b = t.startpos.z, t.endpos.z
        if (a >= floor and b <= floor) and a ~= b then
            local f = (a - floor) / (a - b)
            t.hit, t.fraction = true, f
            t.pos = t.startpos + (t.endpos - t.startpos) * f
            t.normal = vec(0, 0, 1)
        end
    end
    return t.hit
end
function TraceHull(t) t.hit, t.startsolid, t.pos, t.fraction = false, false, t.endpos, 1 return false end

-- scripts
function DoIncludeScript(path, scope)
    if not path:match("%.lua$") then path = path .. ".lua" end
    local full = cfg.scripts .. "/" .. path
    local f = io.open(full, "rb")
    if not f then error("FakeEngine: DoIncludeScript cannot find " .. full) end
    local src = f:read("*a")
    f:close()
    local chunk, err = loadstring(src, "@" .. path)
    if not chunk then error(err) end
    return chunk()
end

-- stubs: effects the mod fires and forgets
function StartSoundEvent(name, ent) table.insert(F.sounds, { name, ent }) end
function StartSoundEventFromPosition(name, pos) table.insert(F.sounds, { name, pos }) end
function DebugScreenTextPretty(_, _, _, text) F.debugdraw = F.debugdraw + 1; table.insert(F.texts, text) end
function DebugDrawBox(o, mins, maxs, r, g, b, a, dur)
    F.debugdraw = F.debugdraw + 1
    table.insert(F.boxes, { x = o.x, y = o.y, z = o.z, hx = maxs.x, hy = maxs.y, r = r, g = g, b = b, a = a, dur = dur, t = Time() })
end
function DebugDrawBoxDirection(o, mins, maxs, dir, rgb, a, dur)
    DebugDrawBox(o, mins, maxs, rgb.x, rgb.y, rgb.z, a, dur)
    F.boxes[#F.boxes].dir = math.deg(math.atan2(dir.y, dir.x))
end
function DebugDrawLine() F.debugdraw = F.debugdraw + 1 end
function DebugDrawText(_, text) F.debugdraw = F.debugdraw + 1; table.insert(F.texts, text) end

PATTACH_ABSORIGIN = 0
PATTACH_ABSORIGIN_FOLLOW = 1
PATTACH_CUSTOMORIGIN = 2
PATTACH_CUSTOMORIGIN_FOLLOW = 3
PATTACH_POINT = 4
PATTACH_POINT_FOLLOW = 5
PATTACH_WORLDORIGIN = 6

ParticleManager = {}
local nextFx = 1
function ParticleManager:CreateParticle(name, attach, ent)
    local id = nextFx
    nextFx = nextFx + 1
    table.insert(F.particles, name)
    return id
end
function ParticleManager:SetParticleControl() end
function ParticleManager:SetParticleControlForward() end
function ParticleManager:SetParticleControlEnt() end
function ParticleManager:ReleaseParticleIndex() end
function ParticleManager:DestroyParticle() end

-------------------------------------------------------------------------------------------------
-- time advance: pending inputs, then every entity's think functions (the order the real engine's
-- frame roughly has: queued inputs, then thinks)

function F.advance(dt)
    F.dt = dt
    F.now = F.now + dt
    local due, keep = {}, {}
    for _, p in ipairs(F.pending) do
        if p.due <= F.now then due[#due + 1] = p else keep[#keep + 1] = p end
    end
    F.pending = keep
    table.sort(due, function(a, b) return a.due < b.due end)
    for _, p in ipairs(due) do p.fn() end
    local snapshot = {}
    for i, e in ipairs(F.ents) do snapshot[i] = e end
    for _, e in ipairs(snapshot) do
        if e._valid then
            local names = {}
            for n in pairs(e._thinks) do names[#names + 1] = n end
            table.sort(names)
            for _, n in ipairs(names) do
                local t = e._thinks[n]
                if t and e._valid and t.due <= F.now then
                    local ok, r = pcall(t.fn)
                    if not ok then
                        e._thinks[n] = nil
                        print("[FAKE]thinkerr " .. n .. " " .. tostring(r))
                    elseif type(r) == "number" then
                        t.due = F.now + r
                    else   -- (nil ends the think of this name, even one set from inside it: the strict reading)
                        e._thinks[n] = nil
                    end
                end
            end
        end
    end
end

function F.boot(playerOrigin)
    F.makePlayer(playerOrigin)
end

-- the world entity every map has (the scripts skip it by class)
newEnt("worldent", {})

function F.record(ent, output)
    F.connect(ent, output, function(self, args) table.insert(F.outputlog, { ent = ent, output = output, activator = args.activator }) end)
end
