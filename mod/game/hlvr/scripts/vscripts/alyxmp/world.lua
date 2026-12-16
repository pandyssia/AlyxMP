-- Alyx MP world sync: physics objects, pickups, breakables, story triggers, interactions and enemies.
--
-- Every player runs their own copy of the level; this keeps the copies in step. Messages are printed
-- as "[AMP]w <type> ..." lines, the launcher relays them to the other players, and they arrive here
-- through the amp_w command (see main.lua).
--
-- Entities are named by a "ref": a hash of class|model plus the spot where the entity was first seen,
-- e.g. "3fa2c1@-256,1984,150". That first sighting is stamped onto the entity as attributes, which are
-- saved with the game, so a player who loads the host's save carries the host's stamps. Entity
-- indices can't be used for this: they differ between games and change on every load. An enemy a
-- spawner made is "3fa2c1#4@..." instead: the spawner's 4th, stamped where the spawner is.
--
--   p   ref x y z pitch yaw roll   a physics object the sender is moving (they simulate it, we follow)
--   pr  ref x y z pitch yaw roll   it came to rest there; hand it back to local physics
--   pg  ref                        an item disappeared (picked up / stored) - remove ours
--   bk  ref                        something broke - break ours
--   kd  ref x y z                  an enemy died (there) - kill ours
--   tg  ref                        a story trigger fired for the sender - fire ours
--   io  ref output                 an interaction (button, lever, hack, door...) fired - replay it
--   us  ref                        the sender used something (NoVR's E / pickup script) - use ours
--   ai  ref value pos              the sender is working a wheel / lever / sliding door: how far along
--                                  it is, and the Position output that goes with it (or "-")
--   nh  ref hp                     host: an enemy's health
--   np  ref x y z yaw              host: an enemy's position
--   ne  ref id                     host: which player an enemy is after (-1: nobody)
--   nd  ref damage x y z           a player hurt an enemy in their world - the host applies it
--   sh  weapon x y z hit nx ny nz  the sender's shot landed there - draw a tracer and impact
--   gu  weapon (part x y z pitch yaw roll)...  the upgrades on the gun in the sender's hand, for their avatar's gun
--   gn  id kind x y z pitch yaw roll  the sender's live grenade - show a stand-in there
--   gx  id kind x y z             it went off there - play the explosion (no damage)
--   lp  ref 0|1|2 x y z         the sender's lift is here: 1 they're aboard, 0 not any more, 2 it stopped there
--   bg  ref 1|0                 a barnacle caught the sender / let go
--   na  seq part parts ref|x,y,z ...  host: the enemies alive in its world, every few seconds (in parts);
--                                  the others remove what the host no longer has and pair up the rest
--   pa  ref x y z pitch yaw roll   host: where a moved object rests in its world (a few every few seconds);
--                                  the others put theirs there if it drifted
--   J   <any of the above>         catch-up replay after loading the level fresh (VR joining a NoVR
--                                  host): applied in order, without the duplicate checks

local A = AMP
local W = {}
A.World = W

local PROP_CLASSES = {
    prop_physics = true, prop_physics_override = true, prop_physics_multiplayer = true,
    prop_physics_interactive = true, prop_door_rotating_physics = true, prop_dry_erase_marker = true,
}
local SKIP_NPCS = { npc_bullseye = true, npc_enemyfinder = true, npc_furniture = true, npc_maker = true, npc_template_maker = true,
    npc_proxy = true }          -- (not enemies: npc_proxy is something of the game's own that comes and goes around the player)
local STATIC_NPCS = { npc_barnacle = true, npc_turret_floor = true }
-- enemies that go after the other players' avatars too (each avatar carries an invisible target)
local HOSTILE_NPCS = { "npc_combine_s", "npc_zombie", "npc_antlion", "npc_headcrab", "npc_headcrab_black",
    "npc_headcrab_runner", "npc_headcrab_armored", "npc_headcrab_fast", "npc_manhack", "npc_turret_floor" }
local TARGET_PREFIX = "amp_target"   -- + "_<player id>", the avatars' bullseyes (main.lua)
local HOSTILE_SET = {}
for _, c in ipairs(HOSTILE_NPCS) do HOSTILE_SET[c] = true end
-- supplies: using one never gives it to the others
local CONSUMABLE_PREFIXES = { "item_hlvr_clip", "item_hlvr_crafting_currency", "item_healthvial", "item_hlvr_grenade",
    "item_item_crate", "item_hlvr_prop_ammobag" }
-- quest items (what NoVR keeps in the wrist pockets as valuables): when one player takes one, everybody
-- gets their own copy, so nobody is left without the battery / keycard / vial the story needs
local QUEST_CLASSES = { item_hlvr_prop_battery = true, item_hlvr_health_station_vial = true, prop_reviver_heart = true }
local QUEST_MODELS = { ["models/props/misc/keycard_001.vmdl"] = true, ["models/props/distillery/bottle_vodka.vmdl"] = true }

local SCAN_RADIUS = 1400
-- LAN mode (switched while playing: see main.lua timing()): moving objects are sent 30 times a second
-- instead of 15 and shown 90 ms behind instead of 120. (A guest knocking over a stack of boxes streams every
-- one of them: the host's launcher takes 360 world messages a second from a guest whose ping is LAN-like,
-- against 120; Session.LanWorldLimit.) Markers always go at 30, so strokes come out the same.
local function propTiming()
    local lan = A.LanOn and A.LanOn()
    return lan and 1 / 30 or 1 / 15, lan and 0.09 or 0.12
end
local MARKER_RATE = 1 / 30
local REST_TIME = 0.6         -- this long without moving = at rest
local START_DIST = 6          -- an object has to leave its resting spot by this many units...
local START_TURN = 0.35       -- ...or turn this far (axis chord, ~20 degrees) to count as moved; things that
                              -- only jiggle in place (nails in boards, clips in holders) never do
local DOOR_TURN = 0.05        -- doors don't jiggle; a slowly swinging door would take seconds to reach 20
local STILL_DIST = 1.5        -- while moving, it's at rest once it stays this close to one spot...
local STILL_TURN = 0.1        -- ...and one orientation (~6 degrees) for REST_TIME
local HELD_RESEND = 0.5       -- something we hold still is re-sent this often so the others keep it in our hands
local PROP_TIMEOUT = 2.5      -- give an object back to physics if its mover goes quiet
local SETTLE_TIME = 1.5       -- after an object comes to rest here, ignore its settling wobble
local ITEM_RADIUS = 220
local CLAIM_RANGE = 200       -- a guest only takes over objects that start moving this close to them; anything
                              -- further off was moved by an enemy or an explosion, and the host streams that
local NPC_POS_STEP = 24       -- host sends an enemy's position when it moved this far...
local NPC_YAW_STEP = 25       -- ...or turned this much
local NPC_TELEPORT = 240      -- clients snap enemies that are further off than this
local NPC_STEER = 56          -- and walk them to the host's spot when they're further off than this
local NPC_STEER_EVERY = 0.6   -- (re-issued at most this often, or when the spot moved on)
local NPC_HIT_MEMORY = 2.5    -- an enemy that just hit an avatar is after that player
local NPC_TARGET_RESEND = 3
local NPC_MATCH = 400         -- an enemy we can't find by its ref: the nearest one of its kind this close
local REF_TOLERANCE = 64      -- how far apart two games' first sightings of the same entity may be
local NPC_TOLERANCE = 200     -- enemies are often first seen a moment after they spawn and start moving
local STAMP_SCAN = 1.0        -- look for new entities to stamp this often
local WALK_PER_TICK = 20      -- the background pass over every entity: this many per frame (stamps them,
                              -- and keeps the lists of physics objects and enemies the checks go through)
local NEAR_RADIUS = 450       -- physics objects this close to us are checked for movement every PROP_CHECK...
local FAR_CHECKS = 32         -- ...and this many of the level's others, round robin
local PROP_CHECK = 0.05
local HOOK_ROUND = 5          -- output hooks: every class once this often, one class at a time
local NPC_REBIND = 280        -- a matched enemy this far from where the host's copy is, while another of its kind
local NPC_REBIND_NEAR = 120   -- is this close to that spot: the two were swapped - swap them back
local AUDIT_EVERY = 4         -- host: list the living enemies (and some resting objects) this often
local AUDIT_PROPS = 8         -- resting objects per audit
local GHOST_AUDITS = 2        -- an enemy of ours left over in this many audits in a row (and around for a while)
local GHOST_AGE = 10          -- is a ghost: the host doesn't have it (or one of its kind to pair it with)
local GHOSTS_PER_AUDIT = 4    -- (removed at most this many at a time)
local BEHIND_ENEMIES = 3      -- the host has this many enemies we can't find or pair, the same ones audit
local BEHIND_AUDITS = 3       -- after audit: our world fell behind; reload the host's
local RESYNC_GAP = 30         -- (asking the launcher at most this often; it decides - at most every few minutes, never right after a load)
local JOURNAL_WAIT = 15       -- catch-up entries whose entity isn't there yet (spawned a moment after the level
                              -- starts) wait this long for it, in order
local SPAWN_TOLERANCE = 4     -- a spawned enemy's stamp is its spawner's spot: exactly the same everywhere
local NPC_STAMP_SCAN = 0.2    -- new enemies get stamped quickly, before they've walked far from their spawn
local AI_RATE = 1 / 15        -- wheels / levers / sliding doors being worked
local AI_INTERP = 0.12
local AI_IDLE = 0.35          -- unchanged this long: send the final value
local AI_DRIVE = 20           -- after we use one, its movement is ours to stream for this long
local USE_DELAY = 0.25        -- replayed uses wait this long, so uses they trigger themselves come first
local USE_SEEN = 1.5          -- a use that happened here this recently isn't replayed

local function f1(n) return string.format("%.1f", n) end
local function myId() return tonumber(A.cfg.id or "0") or 0 end
local function isHost() return A.cfg.role == "host" end
local function active() return A.cfg.mp == "1" end
-- Debug log (plan phase 0): every world message sent and received, what it found and what it did, as
-- "[AMPDBG]" lines in the game console (the launcher ignores them). On with the launch option -ampdebug
-- (add -condebug too, to have the game write its console to a file) or "amp_cfg debug 1".
local DEBUG_CLI = GlobalSys and GlobalSys:CommandLineCheck("-ampdebug") or false
local function debugging() return DEBUG_CLI or A.cfg.debug == "1" end
local function dbg(fmt, ...)
    if not debugging() then return end
    local ok, line = pcall(string.format, fmt, ...)
    print("[AMPDBG] " .. string.format("%.2f ", Time()) .. (ok and line or fmt))
end
W.Debug = dbg

-- Streamed updates (an object's or enemy's position, many a second each) would flood the debug log (written
-- to disk with -condebug, and forwarded to the launcher line by line) and change the frame times it's there
-- to diagnose: each object's stream is logged at most once every couple of seconds. One-off events always are.
W.LOG_STREAMS = { gn = true, lp = true, p = true, pr = true, np = true, ai = true, nh = true }
W.LOG_EVERY = 2
W.logged = {}
function W.logStream(dir, kind, ref)
    if not W.LOG_STREAMS[kind] then return true end
    local key = dir .. kind .. tostring(ref)
    local now = Time()
    if now < (W.logged[key] or 0) then return false end
    W.logNext(key, now + W.LOG_EVERY)
    return true
end

function W.logNext(key, at)
    W.loggedCount = (W.loggedCount or 0) + 1
    if W.loggedCount > 5000 then W.logged, W.loggedCount = {}, 0 end
    W.logged[key] = at
end

-- why something did nothing: the other half of "the door didn't open for me". The same one at most every
-- 10 s, since the maps' own scripts set these off all the time.
function W.skip(what, ref, output, why, ...)
    if not debugging() then return end
    local key = "skip" .. what .. tostring(ref) .. tostring(output) .. why
    if Time() < (W.logged[key] or 0) then return end
    W.logNext(key, Time() + 10)
    dbg("%s %s %s skipped: " .. why, what, tostring(ref), tostring(output or ""), ...)
end

-- "Mark problem" in either launcher: what was around us when somebody said something's wrong. Entities by name
-- and place, not by ref: looking a ref up records it, and the log mustn't change what happens.
function W.Mark(from, clock)
    local p = Entities:GetLocalPlayer()
    if not debugging() or not p then return end
    local o = p:GetOrigin()
    dbg("MARK by player %s at %s on their clock: we're at %.0f,%.0f,%.0f on %s, health %d", tostring(from), tostring(clock),
        o.x, o.y, o.z, A.map, p:GetHealth())
    local near = {}
    for _, e in ipairs(Entities:FindAllInSphere(o, 300)) do
        local class = e:GetClassname()
        if W.SHARED_IO[class] or W.SHARED_TRIGGERS[class] or class:sub(1, 4) == "npc_" or class:sub(1, 5) == "item_" then
            table.insert(near, { e = e, class = class, d = (e:GetCenter() - o):Length() })
        end
    end
    table.sort(near, function(a, b) return a.d < b.d end)
    for i = 1, math.min(#near, 15) do
        local n = near[i]
        local c = n.e:GetOrigin()
        dbg("MARK near: %s '%s' %.0f away at %.0f,%.0f,%.0f", n.class, n.e:GetName(), n.d, c.x, c.y, c.z)
    end
    for ref in pairs(W.pendingTg) do dbg("MARK waiting for us: trigger %s", ref) end
end

local function send(...)
    if debugging() and W.logStream("out", (...), (select(2, ...))) then
        local parts = { ... }
        for i = 1, #parts do parts[i] = tostring(parts[i]) end
        dbg("out %s", table.concat(parts, " "))
    end
    A.Emit("w", ...)
end

local function angDiff(a, b)
    local d = (a - b) % 360
    if d > 180 then d = d - 360 end
    return d
end

local function consumable(class)
    for _, prefix in ipairs(CONSUMABLE_PREFIXES) do
        if class:sub(1, #prefix) == prefix then return true end
    end
    return false
end

-- fork: supplies are each player's own (the user's choice, 2026-12-14): everyone's world has its own copy, and
-- nothing about it is synced, neither who took it nor where it's carried. (A guest takes the host's counts on
-- every load, so what only the guest had picked up would be lost to both.) Supply crates (item_item_crate)
-- aren't in here: they break for everyone, and each player collects what their own crate drops.
W.ownClass = {}               -- class -> answer (asked for every item on every check)
function W.ownItem(class)
    local own = W.ownClass[class]
    if own == nil then
        own = consumable(class) and class:sub(1, 15) ~= "item_item_crate"
        W.ownClass[class] = own
    end
    return own
end

-- everyone gets their own weapons and tools: picking these up never removes anyone else's
local function personalItem(class)
    return class:sub(1, 16) == "item_hlvr_weapon" or class == "item_hlvr_multitool" or class == "item_hlvr_prop_flashlight"
end

local function questItem(e)
    return QUEST_CLASSES[e:GetClassname()] or QUEST_MODELS[e:GetModelName() or ""] or false
end

-- What the local player is holding or keeping in a wrist pocket: never ours to delete, move or freeze for
-- another player's message. NoVR flags what its player carries (picked_up). In VR the game only says so
-- through events (item_pickup, grabbity_glove_catch, player_stored_item_in_itemholder... see the end of
-- this file), so those mark the item with an attribute: it's saved with the game, so an item stays marked
-- in a pocket across saves and loads. Anything hanging off the player, the headset or a hand counts too.
local HELD_ATTR = "amp_held"
local HELD_HAND, HELD_POCKET = 1, 2

local function vrHands(p)
    local hmd = p and p.GetHMDAvatar and p:GetHMDAvatar()
    if not hmd then return nil, {} end
    local hands = {}
    for i = 0, 1 do
        local ok, hand = pcall(function() return hmd:GetVRHand(i) end)
        if ok and hand and IsValidEntity(hand) then table.insert(hands, hand) end
    end
    return hmd, hands
end

local function attachedToPlayer(e)
    local p = Entities:GetLocalPlayer()
    if not p then return false end
    local hmd, hands = vrHands(p)
    local par = e:GetMoveParent()
    for _ = 1, 6 do
        if not par then return false end
        if par == p or (hmd and par == hmd) then return true end
        for _, hand in ipairs(hands) do if par == hand then return true end end
        par = par:GetMoveParent()
    end
    return false
end

local function held(e)
    return e:Attribute_GetIntValue("picked_up", 0) == 1 or e:Attribute_GetIntValue(HELD_ATTR, 0) ~= 0
        or attachedToPlayer(e)
end

local function pocketed(e)
    return e:Attribute_GetIntValue(HELD_ATTR, 0) == HELD_POCKET
end

-- reset on every load: handles from the previous level are dead
W.info = setmetatable({}, { __mode = "k" })
W.infoIdx = {}
W.byHash = {}
W.refCache = {}
W.props = {}
W.seen = setmetatable({}, { __mode = "k" })
W.HELD_QUIET = 10             -- a held item that hasn't moved this long stops streaming (sendOwned)
W.marked = setmetatable({}, { __mode = "k" })   -- items with a held mark, for HK.sweepMarked
W.markedAt = setmetatable({}, { __mode = "k" })
W.items = {}
W.npcs = setmetatable({}, { __mode = "k" })
W.npcList = {}
W.npcClaim = setmetatable({}, { __mode = "k" })   -- enemy -> the ref it was matched to
W.hostPos = {}                                    -- ref -> where the host last said its enemy was
W.anims = setmetatable({}, { __mode = "k" })
W.replays = {}                                    -- uses we're replaying right now (their scripts chain on)
W.nextNpcStamp = 0
W.nextAnims = 0
W.suppressBreak = setmetatable({}, { __mode = "k" })
W.suppressItem = {}
W.suppressKill = setmetatable({}, { __mode = "k" })
W.ioQuiet = {}
W.ioSeen = {}
W.useQuiet = {}
W.useSeen = {}
W.questSent = {}              -- refs of quest items we told the others we took (VR, markHeld): once each
W.useQueue = {}
W.journal = false
W.lastJournalUse = 0
W.hooked = setmetatable({}, { __mode = "k" })
W.nextScan = 0
W.nextItems = 0
W.nextNpcScan = 0
W.nextNpcSend = 0
W.nextNpcCheck = 0
W.nextStamp = 0
W.nextHook = 0
W.walk = { props = {}, npcs = {} }
W.propList = {}
W.nearProps = {}
W.propCursor = 0
W.nextNear = 0
W.hookCursor = 0
W.audit = { parts = {}, misses = {}, behind = 0 }
W.nextAudit = 0
W.auditSeq = 0
W.auditPropCursor = 0
W.restAt = setmetatable({}, { __mode = "k" })   -- where another player last put an object down (pr)
W.gone = setmetatable({}, { __mode = "k" })     -- objects that fell out of the level
W.moved = {}                  -- host: refs of objects that were moved and came to rest (for the audit)
W.passes = 0                  -- background passes over every entity done since the level loaded
W.fresh = setmetatable({}, { __mode = "k" })   -- enemies seen once, stamped the next time (see stampNewNpcs)
W.lastResync = -1000
W.journalWait = {}            -- catch-up entries waiting for their entity (see JOURNAL_WAIT)
W.pendingTg = {}              -- ref -> a trigger another player set off, waiting for us to get there (onTrigger)

---------------------------------------------------------------------------------------------------
-- identity

local function hash(s)
    local h = 5381
    for i = 1, #s do h = (h * 33 + s:byte(i)) % 16777213 end
    return h + 1
end

-- Something that appears during play and is already flying when we first see it (the pieces of a smashed wall, what
-- an explosion throws about) is seen at another spot in every game.
W.AIR_SPEED = 20
function W.markAir(e)
    if (W.passes or 0) < 1 then return end            -- (what the level came with)
    local class = e:GetClassname()
    if not PROP_CLASSES[class] and class:sub(1, 5) ~= "item_" then return end
    local ok, v = pcall(GetPhysVelocity, e)
    if ok and v and v:Length() > W.AIR_SPEED then e:Attribute_SetIntValue("amp_air", 1) end
end

local function infoOf(e)
    local i = W.info[e]
    if i then return i end
    local n = e:Attribute_GetIntValue("amp_n", 0)        -- a spawner's n-th (see stampSpawned)
    local idx = e:GetEntityIndex()
    local h = e:Attribute_GetIntValue("amp_h", 0)
    -- an entity that's on its way out (a constraint that just broke, an enemy that just died) has lost
    -- its name by the time our output hooks run; it keeps its stamp, so find what we called it by that
    local known = W.infoIdx[idx]
    if known and h ~= 0 and known.h == h and known.pos.x == e:Attribute_GetFloatValue("amp_x", 0)
        and known.pos.y == e:Attribute_GetFloatValue("amp_y", 0) and known.pos.z == e:Attribute_GetFloatValue("amp_z", 0) then
        W.info[e] = known
        return known
    end
    if h == 0 then
        -- first sighting in this game (and not inherited from the host's save): stamp it
        h = hash(e:GetClassname() .. "|" .. (e:GetModelName() or ""))
        local o = e:GetOrigin()
        e:Attribute_SetIntValue("amp_h", h)
        e:Attribute_SetFloatValue("amp_x", o.x)
        e:Attribute_SetFloatValue("amp_y", o.y)
        e:Attribute_SetFloatValue("amp_z", o.z)
        W.markAir(e)
    end
    local pos = Vector(e:Attribute_GetFloatValue("amp_x", 0), e:Attribute_GetFloatValue("amp_y", 0), e:Attribute_GetFloatValue("amp_z", 0))
    local at = string.format("@%d,%d,%d", math.floor(pos.x + 0.5), math.floor(pos.y + 0.5), math.floor(pos.z + 0.5))
    -- story things mostly have names of their own, which every game agrees on even when the first
    -- sighting doesn't (the shotgun is stamped mid-air while its zombie is still being hoisted). NoVR
    -- names unnamed things after their index when they're used; those numbers don't count.
    local name = e:GetName() or ""
    local ref
    if n > 0 then
        -- (an enemy from a spawner goes by which spawn it was: they often all share one name)
        ref = string.format("%x#%d", h, n) .. at
    elseif #name <= 64 and name:match("^[%w_%-%.]+$") and name:match("%a") and name:sub(1, 4) ~= "amp_" then
        ref = "=" .. name .. at
    else
        ref = string.format("%x", h) .. at
    end
    i = { h = h, n = n, pos = pos, ref = ref, air = e:Attribute_GetIntValue("amp_air", 0) == 1 }
    W.info[e] = i
    W.infoIdx[idx] = i
    local list = W.byHash[h]
    if not list then
        list = {}
        W.byHash[h] = list
    end
    table.insert(list, e)
    return i
end

local function refOf(e) return infoOf(e).ref end

-- An enemy a spawner (npc_maker, npc_template_maker) just made is named after which of the spawner's
-- it is: every game runs the same spawners in the same order, so the n-th of its kind from one spawner is
-- the same enemy everywhere, however close together they appear or wherever they wander. Its stamp is
-- the spawner's spot (they never move) and its kind as usual (class|model, so a stray one can still be
-- paired with one of its kind).
local function stampSpawned(maker, e)
    if not IsValidEntity(maker) or not IsValidEntity(e) or e:Attribute_GetIntValue("amp_n", 0) > 0 then return end
    local n = maker:Attribute_GetIntValue("amp_sn", 0) + 1
    maker:Attribute_SetIntValue("amp_sn", n)
    local at = infoOf(maker).pos
    local old = W.info[e]
    if old then
        -- (stamped as it appeared, before the spawner said whose it was)
        local list = W.byHash[old.h]
        if list then for i = #list, 1, -1 do if list[i] == e then table.remove(list, i) end end end
        if W.refCache[old.ref] == e then W.refCache[old.ref] = nil end
        W.info[e] = nil
        W.infoIdx[e:GetEntityIndex()] = nil
    end
    e:Attribute_SetIntValue("amp_h", hash(e:GetClassname() .. "|" .. (e:GetModelName() or "")))
    e:Attribute_SetIntValue("amp_n", n)
    e:Attribute_SetFloatValue("amp_x", at.x)
    e:Attribute_SetFloatValue("amp_y", at.y)
    e:Attribute_SetFloatValue("amp_z", at.z)
    infoOf(e)
end

function AMP_NpcSpawned(self, args)
    if AMP and AMP.World and AMP.World.OnSpawned and self then AMP.World.OnSpawned(self, args and args.activator) end
end

function W.OnSpawned(maker, e)
    if e and IsValidEntity(e) and e.IsNPC and e:IsNPC() then stampSpawned(maker, e) end
end

local function ours(e)
    local name = e:GetName()
    return name == "amp_pp" or name == "amp_hud" or name == "alyxmp_core" or name == "alyxmp_precache"
        or name:sub(1, #TARGET_PREFIX) == TARGET_PREFIX or name == "amp_rel" or name == "amp_rel2"
end

local function resolve(ref, tolerance)
    local e = W.resolveHash(ref, tolerance)
    if e ~= false then return e end
    -- Not one we know of. Things the level makes after it loads (resin and ammo a template drops in, a
    -- crate's contents) are only stamped once we come near them: the second session's resin, picked up
    -- across the level from the host, was "MISSING" on the host and stayed there for both. Stamp whatever
    -- unstamped is at the spot, then look again.
    local x, y, z = ref:match("@(%-?%d+),(%-?%d+),(%-?%d+)$")
    if not x then return nil end
    if not W.missAt or W.missCount >= 200 then W.missAt, W.missCount = {}, 0 end
    if Time() - (W.missAt[ref] or -10) < 1 then return nil end   -- (a stream of one we don't have: once a second)
    if not W.missAt[ref] then W.missCount = W.missCount + 1 end
    W.missAt[ref] = Time()
    for _, c in ipairs(Entities:FindAllInSphere(Vector(tonumber(x), tonumber(y), tonumber(z)), REF_TOLERANCE)) do
        local class = c:GetClassname()
        -- (a new enemy waits for stampNewNpcs, as in walk)
        if not W.info[c] and class ~= "worldent" and not ours(c) and c ~= Entities:GetLocalPlayer()
            and not (HOSTILE_SET[class] and c.IsNPC and c:IsNPC()) then
            infoOf(c)
        end
    end
    return W.resolveHash(ref, tolerance) or nil
end

-- (false: not found, worth stamping what's at the spot and trying again)
function W.resolveHash(ref, tolerance)
    local e = W.refCache[ref]
    if e and IsValidEntity(e) then return e end
    local name, nx, ny, nz = ref:match("^=([^@]+)@(%-?%d+),(%-?%d+),(%-?%d+)$")
    if name then
        -- by name; several share it: the one first seen nearest the sender's sighting
        local list = Entities:FindAllByName(name)
        local best = list[1]
        if #list > 1 then
            local target = Vector(tonumber(nx), tonumber(ny), tonumber(nz))
            local bestD = (tolerance or REF_TOLERANCE) * 2
            best = nil
            for _, c in ipairs(list) do
                local d = (infoOf(c).pos - target):Length()
                if d < bestD then best, bestD = c, d end
            end
        end
        if best then W.refCache[ref] = best end
        return best
    end
    local hs, sn, x, y, z = ref:match("^(%x+)#?(%d*)@(%-?%d+),(%-?%d+),(%-?%d+)$")
    if not hs then return nil end
    local list = W.byHash[tonumber(hs, 16)]
    if not list then return false end
    -- a spawner's n-th is exactly that one; anything else is never one of a spawner's
    local n = tonumber(sn) or 0
    local target = Vector(tonumber(x), tonumber(y), tonumber(z))
    local best, bestD = nil, n > 0 and SPAWN_TOLERANCE or tolerance or REF_TOLERANCE
    for i = #list, 1, -1 do
        local c = list[i]
        if not IsValidEntity(c) then
            table.remove(list, i)
        else
            local ci = infoOf(c)
            if ci.n == n then
                local d = (ci.pos - target):Length()
                if d < bestD then best, bestD = c, d end
            end
        end
    end
    if best then W.refCache[ref] = best end
    return best or false
end

-- stamp everything that exists, so later sightings (and refs from the others) can find it
local function stampAll()
    local p = Entities:GetLocalPlayer()
    local e = Entities:First()
    while e do
        if not W.info[e] and e ~= p and e:GetClassname() ~= "worldent" and not ours(e) then infoOf(e) end
        e = Entities:Next(e)
    end
end

---------------------------------------------------------------------------------------------------
-- physics objects: whoever's game moves an object simulates it and streams it; everyone else freezes
-- their copy and follows. When two players move the same object the lower player id wins.

local function propState(e)
    local st = W.props[e]
    if not st then
        st = { e = e, snaps = {}, still = 0, rate = e:GetClassname() == "prop_dry_erase_marker" and MARKER_RATE or nil }
        W.props[e] = st
    end
    return st
end

-- stop an object's own motion so it holds the pose we give it
local function still(e)
    if e.SetVelocity then e:SetVelocity(Vector(0, 0, 0)) end
    if SetPhysAngularVelocity then pcall(SetPhysAngularVelocity, e, Vector(0, 0, 0)) end
end

-- put it down where we were told, and let physics have it again. A physics object moved while asleep can stay
-- asleep where it was put, in mid-air if what it rests on over there isn't under it here (crates and barrels
-- seen floating on the guest, first session): a tiny push wakes it, so it falls onto whatever is really there.
function W.settle(e)
    still(e)
    if e.ApplyAbsVelocityImpulse then pcall(e.ApplyAbsVelocityImpulse, e, Vector(0, 0, -1)) end
end

-- (ours: it's in our hand or pocket now, so it isn't put down or pushed, only let go of)
local function releaseRemote(st, ours)
    if st.frozen and IsValidEntity(st.e) then
        st.e:EnableMotion()
        if not ours then W.settle(st.e) end
    end
    st.frozen = false
    st.remote = nil
    st.owner = nil
    st.snaps = {}
end

local function pose(e)
    return { o = e:GetOrigin(), f = e:GetForwardVector(), u = e:GetUpVector(), a = e:GetAngles() }
end

-- Several alike that were first seen in the air close together: which is which differs between the games, so each
-- game would drag the others' pieces to where a different one is (session of 2026-12-15: rubble flying about at up to
-- 6000 units/s). Those are each game's own.
function W.mixedUp(e)
    local i = infoOf(e)
    if not i.air or i.mixed then return i.mixed or false end
    local kind = i.ref:match("^[^@]*")
    for _, c in ipairs(W.byHash[i.h] or {}) do
        local ci = c ~= e and W.info[c]
        if ci and ci.air and ci.ref:match("^[^@]*") == kind and (ci.pos - i.pos):Length() < REF_TOLERANCE * 2 then
            i.mixed, ci.mixed = true, true
            return true
        end
    end
    return false
end

-- how far the nearest other player is from a spot (nil: nobody here)
function W.nearestOther(o)
    local best
    for _, pp in pairs(A.puppets or {}) do
        if type(pp.rig) == "table" and IsValidEntity(pp.rig) then
            local d = (pp.rig:GetOrigin() - o):Length()
            if not best or d < best then best = d end
        end
    end
    return best
end

-- Fell out of the level: it falls for minutes, and streaming that was half of all the host sent
W.FELL, W.FELL_ALONE = 2000, 1500
function W.fellOut(e, o, p)
    if o.z > infoOf(e).pos.z - W.FELL or (o - p:GetOrigin()):Length() < W.FELL_ALONE then return false end
    local other = W.nearestOther(o)
    return not other or other >= W.FELL_ALONE
end

-- Something beside another player and out of our reach is theirs to move: if it moves only here, it's something of
-- ours that shoved it (their avatar, our copy of what they carry), and streaming that flung about what they had just
-- put down. (Doors aside: those are opened by pushing too, and stay how they were left.)
W.REACH = 80
function W.theirs(e, o, p)
    if held(e) or e:GetClassname() == "prop_door_rotating_physics" then return false end
    local mine = (o - p:GetOrigin()):Length()
    if mine < W.REACH then return false end
    local other = W.nearestOther(o)
    return other ~= nil and other < CLAIM_RANGE and other < mine
end

-- ...so once it lies still here it goes back to where it was, unless their game says it moved there too
-- (a few times: something may keep pushing it)
W.STRAY_REST, W.STRAY_TRIES = 1.0, 3
W.strayTries = setmetatable({}, { __mode = "k" })
function W.stray(e, st, cur, anchor, now)
    st.quietUntil = now                     -- (keeps the record while it's away)
    local last = st.stray
    if not last or (cur.o - last.o):Length() > STILL_DIST then
        st.stray = { o = cur.o, t = now }
        return
    end
    if now - last.t < W.STRAY_REST then return end
    st.stray = nil
    local tries = (W.strayTries[e] or 0) + 1
    W.strayTries[e] = tries
    if tries > W.STRAY_TRIES or not anchor.a then
        W.seen[e] = cur
        return
    end
    dbg("stray: %s moved only here, beside another player: put back", infoOf(e).ref)
    e:SetAbsOrigin(anchor.o)
    e:SetAngles(anchor.a.x, anchor.a.y, anchor.a.z)
    W.settle(e)
    st.quietUntil = now + SETTLE_TIME
end

-- distance between two poses, and rotation as the larger chord between their axes (Euler angles flip
-- around near +-90 pitch, axes don't)
local function poseDiff(a, b)
    return (a.o - b.o):Length(), math.max((a.f - b.f):Length(), (a.u - b.u):Length())
end

local function propClass(e)
    local class = e:GetClassname()
    return (PROP_CLASSES[class] or class:sub(1, 5) == "item_") and not e:GetMoveParent() and not questItem(e)
        and not W.ownItem(class)
        and class ~= "item_hlvr_weapon_tripmine"     -- (HK.MINE: taken off the wall, it's each player's own)
end

-- motion is judged against where the object last settled, not frame to frame: constrained things
-- (nailed boards, locked gates) report velocity and wobble a few degrees while staying put.
-- Parented things (items a zombie carries, a clip in a gun) just follow their parent.
local function checkProp(e, now, p)
    if not IsValidEntity(e) or W.gone[e] or not propClass(e) or pocketed(e) then return end
    local st = W.props[e]
    local anchor = W.seen[e]
    if anchor and not st then
        -- asleep: physics reports it perfectly still, nothing to look at
        local ok, v = pcall(GetPhysVelocity, e)
        if ok and v and v.x == 0 and v.y == 0 and v.z == 0 then return end
    end
    local cur = pose(e)
    if not anchor or (st and (st.remote or now < (st.quietUntil or 0))) then
        -- first sight, or another player drives it / it's settling after their move
        W.seen[e] = cur
        return
    end
    local d, r = poseDiff(cur, anchor)
    if d > START_DIST and W.fellOut(e, cur.o, p) then
        W.gone[e] = true
        if st then st.owner = nil end
        dbg("gone: %s fell out of the level", infoOf(e).ref)
        return
    end
    if st and st.owner == myId() then
        if d > STILL_DIST or r > STILL_TURN then
            W.seen[e] = cur
            st.lastMove = now
        end
    elseif (d > START_DIST or r > (e:GetClassname() == "prop_door_rotating_physics" and DOOR_TURN or START_TURN))
        and not W.mixedUp(e) and (isHost() or held(e) or (cur.o - p:GetOrigin()):Length() < CLAIM_RANGE) then
        if W.theirs(e, cur.o, p) then return W.stray(e, st or propState(e), cur, anchor, now) end
        -- it left its resting spot in our world: we simulate it, the others follow
        st = st or propState(e)
        st.owner = myId()
        st.lastSend = -100
        st.lastMove = now
        st.stray = nil
        W.strayTries[e], W.restAt[e] = nil, nil
        W.seen[e] = cur
    elseif st then
        st.stray = nil
    end
end

-- The objects near us every check; the rest of the level's a few at a time (the host streams whatever
-- moves anywhere, so it goes round them all). Objects we or others are moving are checked each time.
local function scanProps(now, p)
    if now >= W.nextNear then
        W.nextNear = now + 0.5
        -- around us, and (the host streams what enemies and explosions move) around everyone else
        local spots = { p:GetOrigin() }
        if isHost() then
            for _, pp in pairs(A.puppets or {}) do
                if type(pp.rig) == "table" and IsValidEntity(pp.rig) then table.insert(spots, pp.rig:GetOrigin()) end
            end
        end
        local r2 = NEAR_RADIUS * NEAR_RADIUS
        local near = {}
        for _, e in ipairs(W.propList) do
            if IsValidEntity(e) then
                local o = e:GetOrigin()
                for _, at in ipairs(spots) do
                    local dx, dy, dz = o.x - at.x, o.y - at.y, o.z - at.z
                    if dx * dx + dy * dy + dz * dz < r2 then
                        table.insert(near, e)
                        break
                    end
                end
            end
        end
        W.nearProps = near
    end
    for _, e in ipairs(W.nearProps) do checkProp(e, now, p) end
    for e, st in pairs(W.props) do
        if st.owner == myId() and not st.remote then checkProp(e, now, p) end
    end
    local list = W.propList
    local n = #list
    if n == 0 then return end
    local i = W.propCursor
    for _ = 1, math.min(FAR_CHECKS, n) do
        i = i % n + 1
        checkProp(list[i], now, p)
    end
    W.propCursor = i
end

-- One pass over every entity, a few per frame: new ones get stamped (so the others' refs find them)
-- and the lists the frequent checks walk are rebuilt, instead of asking the engine for everything
-- around us several times a second.
local function walk(p)
    local w = W.walk
    if w.cur and not IsValidEntity(w.cur) then
        -- (the entity we stopped at is gone: start this pass again)
        w.cur, w.props, w.npcs = nil, {}, {}
    end
    for _ = 1, WALK_PER_TICK do
        -- (not "w.cur and Next(w.cur) or First()": at the end of the list Next is nil and that would start over)
        local e
        if w.cur then e = Entities:Next(w.cur) else e = Entities:First() end
        if not e then
            W.propList, W.npcList = w.props, w.npcs
            w.cur, w.props, w.npcs = nil, {}, {}
            W.passes = W.passes + 1
            return
        end
        w.cur = e
        if e ~= p and not ours(e) then
            local class = e:GetClassname()
            if class ~= "worldent" then
                local npc = e.IsNPC and e:IsNPC()
                -- (a new enemy waits for stampNewNpcs: a spawner may still say whose it is)
                if not W.info[e] and not (npc and HOSTILE_SET[class]) then infoOf(e) end
                if PROP_CLASSES[class] or class:sub(1, 5) == "item_" then
                    table.insert(w.props, e)
                elseif npc and not SKIP_NPCS[class] then
                    table.insert(w.npcs, e)
                end
            end
        end
    end
end

local function sendPose(kind, e)
    local o, a = e:GetOrigin(), e:GetAngles()
    send(kind, refOf(e), f1(o.x), f1(o.y), f1(o.z), f1(a.x), f1(a.y), f1(a.z))
end

local function sendOwned(now)
    for e, st in pairs(W.props) do
        if not IsValidEntity(e) then
            W.props[e] = nil
        elseif not st.owner and not st.remote and now > (st.quietUntil or 0) + 5 then
            W.props[e] = nil      -- nobody's moving it any more
        elseif st.owner == myId() and not st.remote and pocketed(e) then
            -- put away in a wrist pocket: it isn't anywhere in the world for the others to follow (what a
            -- pocketed item means for their copy is the pickup sync's business), so stop streaming it
            st.owner = nil
            st.quietUntil = now
        elseif st.owner == myId() and not st.remote and now - (st.lastSend or -100) >= (st.rate or (propTiming())) then
            local still = now - (st.lastMove or 0) > REST_TIME
            -- (held but not moved for a while: let it rest for the others, or a stale mark keeps their copy
            -- frozen for the rest of the level; picking it up and moving it again claims it again)
            if still and held(e) and now - (st.lastMove or 0) < W.HELD_QUIET then
                if now - st.lastSend >= HELD_RESEND then
                    sendPose("p", e)
                    st.lastSend = now
                end
            elseif still then
                sendPose("pr", e)
                st.owner = nil
                st.quietUntil = now
                if isHost() then W.moved[refOf(e)] = e end
            else
                sendPose("p", e)
                st.lastSend = now
            end
        end
    end
end

-- where a streamed object is at time rt, between the updates we have of it (snaps: oldest first, not empty)
function W.sample(snaps, rt)
    local n = #snaps
    if n == 1 or rt <= snaps[1].t then return snaps[1].pos, snaps[1].ang end
    if rt >= snaps[n].t then return snaps[n].pos, snaps[n].ang end
    for i = n - 1, 1, -1 do
        local a, b = snaps[i], snaps[i + 1]
        if a.t <= rt then
            local f = (rt - a.t) / math.max(b.t - a.t, 0.001)
            return a.pos + (b.pos - a.pos) * f, { a.ang[1] + angDiff(b.ang[1], a.ang[1]) * f,
                a.ang[2] + angDiff(b.ang[2], a.ang[2]) * f, a.ang[3] + angDiff(b.ang[3], a.ang[3]) * f }
        end
    end
end

local function renderRemote(now)
    for e, st in pairs(W.props) do
        if st.remote then
            if not IsValidEntity(e) then
                W.props[e] = nil
            elseif now - (st.lastRecv or now) > PROP_TIMEOUT then
                releaseRemote(st)
            else
                local snaps = st.snaps
                if #snaps > 0 then
                    local _, interp = propTiming()
                    local rt = now - interp
                    local pos, ang = W.sample(snaps, rt)
                    while #snaps > 2 and snaps[2].t < rt do table.remove(snaps, 1) end
                    if pos then
                        e:SetAbsOrigin(pos)
                        e:SetAngles(ang[1], ang[2], ang[3])
                        if not st.frozen then still(e) end
                    end
                end
            end
        end
    end
end

local function onPropMsg(from, ref, rest, x, y, z, ax, ay, az)
    local e = resolve(ref)
    if not e then return end
    if W.panelPose(e, from, rest, x, y, z, ax, ay, az) then return end
    if not propClass(e) or held(e) or W.mixedUp(e) then return end  -- never take something out of our hands
    local st = propState(e)
    if st.owner == myId() and from > myId() then return end  -- we simulate it and win ties
    st.owner = from
    W.gone[e], W.strayTries[e], st.stray = nil, nil, nil
    W.restAt[e] = rest and { x, y, z, ax, ay, az } or nil
    local pos = Vector(x, y, z)
    if rest then
        releaseRemote(st)
        e:SetAbsOrigin(pos)
        e:SetAngles(ax, ay, az)
        W.settle(e)
        if W.auditTries then W.auditTries[e] = nil end   -- (moved for real: audits may put it right again)
        st.owner = nil
        st.quietUntil = Time() + SETTLE_TIME
        if isHost() then W.moved[ref] = e end
        return
    end
    if not st.frozen and e.DisableMotion then
        e:DisableMotion()
        st.frozen = true
    end
    st.remote = from
    st.lastRecv = Time()
    table.insert(st.snaps, { t = Time(), pos = pos, ang = { ax, ay, az } })
    if #st.snaps > 20 then table.remove(st.snaps, 1) end
end

---------------------------------------------------------------------------------------------------
-- pickups: an item near us that vanished was taken by us (inventory, backpack); tell the others

local function scanItems(now, p)
    local here = p:GetOrigin()
    for e, it in pairs(W.items) do
        if not IsValidEntity(e) then
            -- (one we know we took (trackTaken) counts wherever it was last seen: a glove pull, say)
            if not W.suppressItem[it.ref] and (it.mine or (it.pos - here):Length() < 160) then send("pg", it.ref) end
            W.items[e] = nil
            W.suppressItem[it.ref] = nil
        else
            it.pos = e:GetOrigin()
        end
    end
    for _, e in ipairs(Entities:FindAllInSphere(here, ITEM_RADIUS)) do
        local class = e:GetClassname()
        if class:sub(1, 5) == "item_" and not personalItem(class) and not W.ownItem(class) and not questItem(e)
            and not W.items[e] then
            W.items[e] = { ref = refOf(e), pos = e:GetOrigin() }
        end
    end
end

-- VR: the game said the local player took this item (a grab or a glove catch). A shared one is tracked from
-- now on even if the scan never saw it near us, so when it goes (into the backpack, used, eaten...) the
-- others lose their copy too. Until then it stays theirs to see: it's only gone once it's gone here.
local function trackTaken(e)
    if not e or not IsValidEntity(e) then return end
    local class = e:GetClassname()
    if class:sub(1, 5) ~= "item_" or personalItem(class) or W.ownItem(class) or questItem(e) then return end
    local it = W.items[e]
    if not it then
        it = { ref = refOf(e), pos = e:GetOrigin() }
        W.items[e] = it
    end
    it.mine = true
end

---------------------------------------------------------------------------------------------------
-- story triggers and interactions: when one fires for the local player, the others replay it so
-- their copy of the level progresses too (doors open, scenes start, puzzles count as solved)

local function withCompletions(list)
    for _, l in ipairs({ "A", "B", "C", "D", "E", "F" }) do
        for _, suffix in ipairs({ "", "_Forward", "_Backward" }) do table.insert(list, "OnCompletion" .. l .. suffix) end
        table.insert(list, "OnCompletionExit" .. l)
    end
    return list
end

-- class -> outputs worth replaying (generated from the game's FGD: outputs a player sets off)
local IO_HOOKS = {
    env_headcrabcanister = { "OnOpened" },
    func_button = { "OnPressed" },
    func_door = { "OnOpen", "OnClose" },
    func_door_rotating = { "OnOpen", "OnClose" },
    -- (the campaign wires these through OnIn: 69 connections, against 6 on OnPressed; see IO_INPUTS)
    func_physical_button = { "OnPressed", "OnIn", "OnOut" },
    func_rot_button = { "OnPressed" },
    hlvr_vault_tractor_beam_console = { "OnConsoleStarted", "OnFirstLeverActivated", "OnSecondLeverActivated", "OnThirdLeverActivated", "OnFourthLeverActivated" },
    hlvr_weapon_crowbar = { "OnPlayerPickup", "OnGlovePulled", "OnCrowbarAcquired" },
    hlvr_weapon_energygun = { "OnPlayerPickup", "OnGlovePulled" },
    info_hlvr_holo_hacking_plug = { "OnHackSuccess", "OnPuzzleSuccess", "OnPuzzleCompleted", "OnHackSuccessAnimationComplete" },
    info_hlvr_toner_path = { "OnPowerOn", "OnPowerOff" },
    item_combine_console = { "OnOpened", "OnTankAdded", "OnBatteryPlaced", "OnPuzzleSolved", "OnCompleted", "OnRackMissingTankOpen" },
    item_combine_tank_locker = withCompletions({}),
    item_hlvr_combine_console_tank = { "OnPlayerPickup", "OnPlayerUse" },
    item_hlvr_multitool = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_prop_battery = { "OnPlayerPickup", "OnPlayerUse" },
    item_hlvr_prop_discovery = { "OnPlayerPickup", "OnPlayerUse" },
    item_hlvr_weapon_energygun = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weapon_generic_pistol = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weapon_grabbity_glove = { "OnPlayerPickup", "OnGlovePulled", "OnGrabbityGloveEquipped" },
    item_hlvr_weapon_grabbity_slingshot = { "OnPlayerPickup", "OnGlovePulled", "OnGrabbitySlingshotEquipped" },
    item_hlvr_weapon_radio = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weapon_rapidfire = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weapon_shotgun = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weapon_tripmine = { "OnPlayerPickup", "OnGlovePulled", "OnHackSuccess", "OnPuzzleSuccess", "OnPuzzleCompleted", "OnHackSuccessAnimationComplete", "OnExplode" },   -- (HK.mine*)
    item_hlvr_weaponmodule_guidedmissle = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weaponmodule_guidedmissle_cluster = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weaponmodule_physcannon = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weaponmodule_rapidfire = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weaponmodule_ricochet = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weaponmodule_snark = { "OnPlayerPickup", "OnGlovePulled" },
    item_hlvr_weaponmodule_zapper = { "OnPlayerPickup", "OnGlovePulled" },
    item_suitcharger = { "OnPlayerUse" },
    npc_alyx = { "OnPlayerUse" },
    npc_barney = { "OnPlayerUse" },
    npc_citizen = { "OnPlayerUse" },
    npc_vortigaunt = { "OnPlayerUse" },
    point_training_gravity_gloves = { "OnComplete" },
    point_vort_energy = { "OnEnergyPulled" },
    prop_animinteractable = withCompletions({}),
    prop_combine_ball = { "OnPlayerPickup", "OnPlayerUse" },
    prop_door_rotating = { "OnOpen", "OnClose" },
    prop_door_rotating_physics = { "OnOpen", "OnClose", "OnFullyOpen", "OnFullyClosed" },
    prop_handpose = { "OnPlayerPickup", "OnPlayerUse", "OnHandPosed" },
    -- (not prop_russell_headset: grabbing it tells the drone it's gone, and the others still need theirs. HK.LOOSE)
    prop_welded_physics = { "OnPlayerPickup", "OnPlayerUse" },
    prop_welded_physics_to_target = { "OnPlayerPickup", "OnPlayerUse" },
    trigger_look = { "OnTrigger" },
    trigger_multiple = { "OnStartTouch", "OnEndTouch", "OnTrigger" },
}
-- physics constraints: a bar pulled out of a door's handles, a gun taken out of a dead hand...
local CONSTRAINTS = { "phys_constraint", "phys_ballsocket", "phys_hinge", "phys_hinge_local", "phys_slideconstraint",
    "phys_lengthconstraint", "phys_pulleyconstraint", "phys_ragdollconstraint", "phys_genericconstraint" }
for _, c in ipairs(CONSTRAINTS) do IO_HOOKS[c] = { "OnBreak" } end
local IO_SET = {}
for class, outs in pairs(IO_HOOKS) do
    IO_SET[class] = {}
    for _, o in ipairs(outs) do IO_SET[class][o] = true end
end
-- replayed as the input that does the same thing, so the button/door actually moves on the other side
local BUTTON_INPUTS = { OnPressed = "Press" }
local DOOR_INPUTS = { OnOpen = "Open", OnClose = "Close" }
-- (func_physical_button isn't here: each of its outputs that fired over there is replayed as that output,
-- so OnIn's and OnPressed's connections each run once. A Press input might fire both itself.)
local IO_INPUTS = {
    func_button = BUTTON_INPUTS, func_rot_button = BUTTON_INPUTS,
    prop_door_rotating = DOOR_INPUTS, func_door = DOOR_INPUTS, func_door_rotating = DOOR_INPUTS,
}
for _, c in ipairs(CONSTRAINTS) do IO_INPUTS[c] = { OnBreak = "Break" } end
local TRIGGERS = { trigger_once = true, trigger_multiple = true, trigger_look = true }
W.SHARED_IO, W.SHARED_TRIGGERS = IO_SET, TRIGGERS   -- (for W.Mark)
-- remote door outputs that are never replayed (onOutput)
local DOOR_CLASSES = { func_door = true, func_door_rotating = true, prop_door_rotating = true,
    prop_door_rotating_physics = true }
local DOOR_SHUT = { OnClose = true, OnFullyClosed = true }
-- how close the local player must be for an interaction to count as theirs
local IO_RANGE = { info_hlvr_toner_path = 900 }
local IO_RANGE_DEFAULT = 220
local IO_ECHO = 1.5           -- our hooks fire (asynchronously) after a replay; ignore them this long
local IO_DUPLICATE = 3        -- an output that fired here this recently isn't replayed again
local TRIGGER_REPEAT = 2      -- trigger_multiple keeps firing while you stand in it; send at most this often

-- something the local player is carrying, or threw a moment ago (a headset put on, a battery slotted in)
local function ourObject(e)
    if not e or not IsValidEntity(e) then return false end
    if held(e) then return true end
    local st = W.props[e]
    return st ~= nil and st.owner == myId()
end

-- in VR the hands (or the headset avatar) are often the activator rather than the player
local function isPlayer(act, p)
    if act == p then return true end
    if not act or not IsValidEntity(act) then return false end
    local hmd = p.GetHMDAvatar and p:GetHMDAvatar()
    if not hmd then return false end
    if act == hmd or act:GetOwner() == hmd or act:GetOwner() == p or act:GetMoveParent() == hmd then return true end
    for i = 0, 1 do
        local ok, hand = pcall(function() return hmd:GetVRHand(i) end)
        if ok and hand == act then return true end
    end
    return false
end

-- did the local player set this off?
local function localCause(self, args, p)
    local act = args and args.activator
    if isPlayer(act, p) then act = p end
    local class = self:GetClassname()
    if TRIGGERS[class] then
        return act == p or ourObject(act)
    end
    local range = IO_RANGE[class] or IO_RANGE_DEFAULT
    local dist = (self:GetCenter() - p:EyePosition()):Length()
    if act == p then return dist <= range + 100 end
    if act == nil or act == self then return dist <= range end   -- NoVR fires these itself, no activator
    return ourObject(act) and dist <= range + 200
end

function AMP_WorldTriggerFired(self, args)
    if A.World ~= W or not active() or not self or not IsValidEntity(self) then return end
    local p = Entities:GetLocalPlayer()
    if not p then return end
    local ref = refOf(self)
    W.shutBehind(self)
    if not localCause(self, args, p) then return W.skip("tg", ref, nil, "not set off by us") end
    W.pendingTg[ref] = nil        -- (we got there ourselves)
    local id = "tg " .. ref
    local now = Time()
    if now < (W.ioQuiet[id] or 0) then return end
    W.ioQuiet[id] = now + 0.25
    -- (a trigger_multiple keeps firing while we stand in it: its ambush starts once, for everyone)
    if self:GetClassname() ~= "trigger_once" then
        if self:Attribute_GetIntValue("amp_ts", 0) == 1 then return end
        self:Attribute_SetIntValue("amp_ts", 1)
    end
    W.ownTgAt = now               -- (see onAudit: our ambush may be ahead of the host's)
    -- p: the player walked in; o: something they carried or threw set it off (a reviver heart in its
    -- socket). An object's trigger is replayed with no activator: its "!activator" is that object, and
    -- giving it our player would weld them to the socket.
    send("tg", ref, isPlayer(args and args.activator, p) and "p" or "o")
end

local function onLocalOutput(output, self, args)
    if not active() or not self or not IsValidEntity(self) then return end
    local p = Entities:GetLocalPlayer()
    if not p then return end
    if W.mineOutput(self, output) then return end
    local ref = refOf(self)
    local id = ref .. " " .. output
    local now = Time()
    W.ioSeen[id] = now
    if now < (W.ioQuiet[id] or 0) then return end   -- a replay echoing, a duplicate hook, or a repeat
    -- trigger_multiple and trigger_look aren't shared: each player's own copy fires when they walk in or look.
    -- Their outputs attach "!activator" to lifts and sockets, teleport them, or close doors, so firing ours
    -- because someone else is there would do it to us wherever we are. (Hooked in saves already, so filtered here.)
    -- (but for the ones a window or vent cover sets off itself once it's open)
    if TRIGGERS[self:GetClassname()] then return W.panelTouched(self, output, args and args.activator) end
    local _, control = W.liftControl(self)
    local hold = control == "hold"       -- (a hoist's control box is in the hand: not the player's gear)
    if hold then
        if W.holdEchoed(id) then return end
        local st = W.anims[self]
        if st and st.remote then return W.skip("io", ref, output, "follows player %s's", tostring(st.remote)) end
    elseif W.onPlayersGear(self) then return end
    if not localCause(self, args, p) then
        local act = args and args.activator
        return W.skip("io", ref, output, "not our doing (%.0f away, set off by %s)", (self:GetCenter() - p:EyePosition()):Length(),
            act and IsValidEntity(act) and act:GetClassname() or "nothing")
    end
    W.ioQuiet[id] = now + (hold and 0.02 or self:GetClassname() == "trigger_multiple" and TRIGGER_REPEAT or 0.25)
    if control then W.liftWorked(self) end
    send("io", ref, output)
end

-- the hooks are global functions (RedirectOutput takes a name); they look up the current module, so
-- connections made before a reload keep working
local function ioCallback(output)
    local fname = "AMP_IO_" .. output
    if not _G[fname] then
        _G[fname] = function(self, args)
            if AMP and AMP.World and AMP.World.OnLocalOutput then AMP.World.OnLocalOutput(output, self, args) end
        end
    end
    return fname
end
W.OnLocalOutput = onLocalOutput
-- define them all up front: a save made by another player already carries connections to them
for _, outs in pairs(IO_HOOKS) do
    for _, o in ipairs(outs) do ioCallback(o) end
end

-- the classes hooked for spawned enemies (see stampSpawned)
local SPAWNERS = { "npc_maker", "npc_template_maker" }

local function hookSpawners()
    for _, class in ipairs(SPAWNERS) do
        for _, e in ipairs(Entities:FindAllByClassname(class)) do
            if e:Attribute_GetIntValue("amp_spw", 0) == 0 then
                e:Attribute_SetIntValue("amp_spw", 1)
                e:RedirectOutput("OnSpawnNPC", "AMP_NpcSpawned", e)
            end
        end
    end
end

-- The "amp_io" mark is saved with the game along with the connections, so loads don't stack hooks. It holds
-- the version of IO_HOOKS the entity was hooked with: an entity from a save made with an older version only
-- gets the outputs added since (HK.ADDED[version] = class -> outputs).
local HK = {}                 -- (the main chunk is at Lua 5.1's 200 locals: new helpers go in tables)
HK.VERSION = 3
HK.ADDED = {
    [2] = { func_physical_button = { "OnIn", "OnOut" } },
    [3] = { item_hlvr_weapon_tripmine = { "OnExplode" } },
}

function HK.entity(e, class)
    if W.hooked[e] then return end
    local had = e:Attribute_GetIntValue("amp_io", 0)
    if had >= HK.VERSION then return end
    W.hooked[e] = true
    e:Attribute_SetIntValue("amp_io", HK.VERSION)
    if had == 0 then
        for _, o in ipairs(IO_HOOKS[class]) do e:RedirectOutput(o, ioCallback(o), e) end
        return
    end
    for v = had + 1, HK.VERSION do
        for _, o in ipairs((HK.ADDED[v] or {})[class] or {}) do e:RedirectOutput(o, ioCallback(o), e) end
    end
end

-- health stations: only watched, for the debug log (why a station works for the host only isn't known yet)
HK.STATION_OUTPUTS = { "OnHealingPlayerStart", "OnHealingPlayerStop", "OnStationOpenReady", "OnStationOpenNotReady" }

function HK.stations()
    for _, e in ipairs(Entities:FindAllByClassname("item_healthcharger")) do
        if e:Attribute_GetIntValue("amp_hs", 0) == 0 then
            e:Attribute_SetIntValue("amp_hs", 1)
            for _, o in ipairs(HK.STATION_OUTPUTS) do e:RedirectOutput(o, "AMP_StationOutput_" .. o, e) end
        end
    end
end

-- A VR hand grabbing / letting go of a wheel or lever (games saved by 0.4 lack these, hence the own flag). Asked
-- for often, not once a load or once a round: the roller doors' wheels come from templates, after the load's hooks
-- or the moment a wheel is put on, and are in someone's hand a second later (session of 2026-12-15: a2_hideout's and
-- a2_drainage's sent nothing, and the other player's door stayed shut).
HK.GRAB_ROUND = 0.5
function HK.grabs(now)
    if now < (W.nextGrabs or 0) then return end
    W.nextGrabs = now + HK.GRAB_ROUND
    for _, e in ipairs(Entities:FindAllByClassname("prop_animinteractable")) do
        if not W.hooked[e] then HK.entity(e, "prop_animinteractable") end
        if e:Attribute_GetIntValue("amp_ai", 0) == 0 then
            e:Attribute_SetIntValue("amp_ai", 1)
            e:RedirectOutput("OnInteractStart", "AMP_AnimGrab", e)
            e:RedirectOutput("OnInteractStop", "AMP_AnimRelease", e)
        end
    end
end

-- hook one class at a time, round after round, instead of all of them at once every few seconds
local function hookSome()
    if not W.hookClasses then
        W.hookClasses = {}
        for class in pairs(IO_HOOKS) do table.insert(W.hookClasses, class) end
        table.sort(W.hookClasses)
    end
    local list = W.hookClasses
    local now = Time()
    if now < (W.nextHookClass or 0) then return end
    W.nextHookClass = now + HOOK_ROUND / #list
    W.hookCursor = W.hookCursor % #list + 1
    local class = list[W.hookCursor]
    for _, e in ipairs(Entities:FindAllByClassname(class)) do HK.entity(e, class) end
end

-- story triggers: at load, and again every few seconds for the ones templates and scripts spawn later
local function hookTriggers()
    HK.looseHook()
    for _, t in ipairs(Entities:FindAllByClassname("trigger_once")) do
        if not W.hooked[t] and t:Attribute_GetIntValue("amp_io", 0) == 0 then
            W.hooked[t] = true
            t:Attribute_SetIntValue("amp_io", 1)
            t:RedirectOutput("OnTrigger", "AMP_WorldTriggerFired", t)
        end
    end
    -- (and the trigger_multiple / trigger_look that start an ambush)
    local rules = AMP_TRIGGER_RULES and AMP_TRIGGER_RULES[GetMapName()]
    if not rules or #(rules.multi or {}) == 0 then return end
    for _, class in ipairs({ "trigger_multiple", "trigger_look" }) do
        for _, t in ipairs(Entities:FindAllByClassname(class)) do
            if t:Attribute_GetIntValue("amp_tm", 0) == 0 and HK.ambushMulti(t) then
                t:Attribute_SetIntValue("amp_tm", 1)
                t:RedirectOutput("OnTrigger", "AMP_WorldTriggerFired", t)
            end
        end
    end
end

-- hook everything once per load, then pick up entities spawned later
local function hookAll()
    hookSpawners()
    hookTriggers()
    HK.stations()
    for class in pairs(IO_HOOKS) do
        for _, e in ipairs(Entities:FindAllByClassname(class)) do HK.entity(e, class) end
    end
    W.nextGrabs = nil
    HK.grabs(Time())
end

---------------------------------------------------------------------------------------------------
-- fork: windows and vent covers pushed open by hand and climbed through. The panel is a loose physics object on
-- a slide or a hinge, and a trigger only the panel can set off lets the player climb through while it's open.
-- Following the other player's panel like any object isn't enough:
--   * the vent before Eli's hallway slides without friction: the level stops its motion once it's up, and
--     nothing else holds it. Handed back to physics here, it dropped shut, and the host's copy at the bottom
--     then pulled the guest's down too, its motion stopped, so nobody could lift it again.
--   * the two sliding windows are brushes (func_physbox), which aren't synced at all.
-- So opening one is shared (io <trigger> OnStartTouch, then pr <panel>): ours goes to the same place and the
-- trigger's outputs run here. While ours is open, nothing the others do moves it: like doors, another player can
-- open one for us, never shut it. freeze: the level stops its motion when it's open.
-- From the map data: every trigger with a filter for a panel that turns a traversal modifier on.
HK.PANELS = {
    a1_intro_world = { ["563_vent_door_trigger"] = { panel = "563_vent_door", freeze = true } },
    a3_station_street = { ["2860_window_sliding_trigger"] = { panel = "2860_window_sliding1" } },
    a3_hotel_interior_rooftop = { ["zombieparty_window_state_trigger"] = { panel = "window_sliding1" } },
    a3_c17_processing_plant = { ["vent_door_trigger_traversal_isOpen"] = { panel = "vent_door" } },
}
HK.PANEL_MOVED = 4            -- this far from where it was first seen, it was opened (not placed touching the trigger)
HK.PANEL_REST = 0.7           -- one the level doesn't stop is still in the hand when it gets there: sent this much later
W.panelSend = {}              -- panel -> { trig, at }: ours is open, tell the others then
W.panelTake = {}              -- panel -> player: theirs is open; its resting place comes next

function W.panelIsOpen(e) return e:Attribute_GetIntValue("amp_open", 0) == 1 end

-- the panel that sets this trigger off: it, its definition (nil: not one of these)
function W.panelOf(trig)
    local defs = HK.PANELS[GetMapName()]
    local def = defs and defs[HK.bare(trig)]
    if not def then return nil end
    for _, class in ipairs({ "prop_physics_override", "prop_physics", "func_physbox" }) do
        for _, e in ipairs(Entities:FindAllByClassname(class)) do
            if HK.bare(e) == def.panel then return e, def end
        end
    end
    return nil
end

-- ours is open from now on
function HK.panelMark(e, def)
    e:Attribute_SetIntValue("amp_open", 1)      -- (saved with the game)
    local st = W.props[e]
    if st then
        if st.frozen and not def.freeze then e:EnableMotion() end
        W.props[e] = nil
    end
    W.seen[e] = nil
    if def.freeze then e:DisableMotion() end
end

-- our own level's trigger: the panel got there, or left it
function W.panelTouched(trig, output, act)
    if output ~= "OnStartTouch" and output ~= "OnEndTouch" then return end
    local e, def = W.panelOf(trig)
    if not e or (act and IsValidEntity(act) and act ~= e) then return end
    if output == "OnEndTouch" then
        if not def.freeze then
            e:Attribute_SetIntValue("amp_open", 0)
            W.panelSend[e] = nil
        end
        return
    end
    if W.panelIsOpen(e) or (e:GetOrigin() - infoOf(e).pos):Length() < HK.PANEL_MOVED then return end
    local st = W.props[e]
    if st and st.remote then
        -- (it's following theirs; they'll say when it's open. The level has stopped its motion: leave it so)
        if def.freeze then HK.panelMark(e, def) end
        return
    end
    dbg("%s is open", e:GetName())
    HK.panelMark(e, def)
    W.panelSend[e] = { trig = trig, at = Time() + (def.freeze and 0 or HK.PANEL_REST) }
end

function W.tickPanels(now)
    for e, it in pairs(W.panelSend) do
        if not IsValidEntity(e) or not IsValidEntity(it.trig) then
            W.panelSend[e] = nil
        elseif now >= it.at then
            W.panelSend[e] = nil
            send("io", refOf(it.trig), "OnStartTouch")
            local o, a = e:GetOrigin(), e:GetAngles()
            send("pr", refOf(e), f1(o.x), f1(o.y), f1(o.z), f1(a.x), f1(a.y), f1(a.z))
        end
    end
end

-- another player's is open: so is ours. True if it was about one of these.
function W.panelOpened(trig, ref, output, from)
    if output ~= "OnStartTouch" then return false end
    local e, def = W.panelOf(trig)
    if not e then return false end
    if not W.panelIsOpen(e) then
        dbg("player %s opened %s: ours too", tostring(from), e:GetName())
        W.ioQuiet[ref .. " " .. output] = Time() + IO_ECHO
        HK.panelMark(e, def)
        W.panelTake[e] = from
        trig:FireOutput("OnStartTouch", e, trig, nil, 0)
    end
    return true
end

-- where theirs is. True: ours is open, so it isn't moved like any other object.
function W.panelPose(e, from, rest, x, y, z, ax, ay, az)
    if not W.panelIsOpen(e) then return false end
    if rest and W.panelTake[e] == from then
        W.panelTake[e] = nil
        local freeze = false
        for _, d in pairs(HK.PANELS[GetMapName()] or {}) do
            if d.panel == HK.bare(e) then freeze = d.freeze end
        end
        if held(e) and not freeze then return true end      -- (we're opening it ourselves)
        e:SetAbsOrigin(Vector(x, y, z))
        e:SetAngles(ax, ay, az)
        if freeze then e:DisableMotion() else W.settle(e) end
    end
    return true
end

-- Windows the level shuts and locks behind whoever climbed in (trigger_once -> PlayAnimation, Lock, a clip): once
-- that happened here, ours has nothing to do with the others' any more. They may still have to open theirs.
HK.SHUT_BEHIND = { a1_intro_world_2 = { russell_window_trigger = "russell_entry_window" } }
-- animations the level plays on something we may have just let go of: it's the level moving it, not us
HK.LEVEL_ANIMS = { choreo_window_close = true, close = true, combine_elevator_car_vort_lift = true, opening = true }

function W.shutBehind(trig)
    local defs = HK.SHUT_BEHIND[GetMapName()]
    local name = defs and defs[HK.bare(trig)]
    if not name then return end
    for _, e in ipairs(Entities:FindAllByClassname("prop_animinteractable")) do
        if HK.bare(e) == name then
            e:Attribute_SetIntValue("amp_shut", 1)      -- (saved with the game)
            W.anims[e] = nil
        end
    end
end

function W.isShut(e) return e:Attribute_GetIntValue("amp_shut", 0) == 1 end

function HK.levelMoves(e)
    if W.isShut(e) then return true end
    local seq = e.GetSequence and e:GetSequence()
    return type(seq) == "string" and HK.LEVEL_ANIMS[(seq:lower():gsub("^@", ""))] == true
end

---------------------------------------------------------------------------------------------------
-- fork: what devtools/scan_blockers.py found in the map data (docs/agent/BLOCKERS.md), both ways round.
--
-- Single things in a level that open the way and aren't of a class whose outputs are shared: without this only the
-- game of the player who did it goes on. A padlock shot off broke in both games, but its outputs (unlock the door,
-- start the scene behind it) ran in one, leaving the other a locked door and no padlock to shoot. Whatever set it off,
-- and from however far, it counts for everyone, once (amp_lo_<output> on the entity, saved with the game).
-- map -> class -> name -> outputs
HK.LOOSE = {
    a1_intro_world_2 = { prop_physics = { ["621_5007_padlock"] = { "OnTakeDamage" } },
        -- (the crashed van: its exit opens once Russell's headset is on. The relay that sets off, not the headset:
        -- that comes flying in with the drone, so the games don't agree on where it was first seen)
        logic_relay = { relay_put_on_headphones = { "OnTrigger" } } },
    a2_quarantine_entrance = { prop_physics = { ["18981_padlock"] = { "OnTakeDamage" }, ["18986_padlock"] = { "OnTakeDamage" } } },
    a2_pistol = { prop_physics = { ["6372_padlock"] = { "OnTakeDamage" },
        ["9074_rebar"] = { "OnTakeDamage" }, ["9075_rebar"] = { "OnTakeDamage" } } },     -- (bars across the train's doors)
    a2_headcrabs_tunnel = { prop_physics = { ["9658_hcdoor_padlock_1"] = { "OnTakeDamage" } },
        -- (taking the flashlight lets black headcrabs loose and arms the ambushes after it. The other player's own
        -- flashlight stays: that comes from OnPickup)
        item_hlvr_prop_flashlight = { flashlight = { "OnAttachedToHand" } } },
    -- (the relay: the first manhack. One of the two triggers behind it also dims the flashlight of whoever walks in)
    a2_drainage = { prop_physics = { ["3338_2522_padlock"] = { "OnTakeDamage" } },
        logic_relay = { ["@relay_manhack_intro"] = { "OnTrigger" } } },
    -- (the console's handle: takes down the forcefield that putting the tank in put up, and opens the door)
    a2_train_yard = { prop_physics_override = { combine_console_handle = { "OnPhysGunPickup" } } },
    a3_station_street = { trigger_multiple = { control_door_1_lock_trigger = { "OnTrigger" },      -- (keycards)
        control_door_2_lock_trigger = { "OnTrigger" } } },
    -- (the first reviver flees: its scene unlocks the door after it and readies the arena)
    a3_hotel_underground_pit = { scripted_sequence = { seq_hcr_escape_to_arena = { "OnScriptEvent01", "OnEndSequence" } } },
    a3_hotel_interior_rooftop = { prop_physics = { ["351_14150_padlock"] = { "OnTakeDamage" } } },
    a3_c17_processing_plant = { prop_physics = { ["270_2108_padlock"] = { "OnTakeDamage" } } },
    -- (using the health station brings soldiers in)
    a4_c17_tanker_yard = { logic_relay = { ["19_6766_logic_relay_combine_spawn"] = { "OnTrigger" } } },
    a4_c17_water_tower = { prop_physics = { ["11571_2337_padlock"] = { "OnTakeDamage" } },
        func_physbox = { ["2679_6664_phys_grate_01"] = { "OnDamaged" }, ["2679_6665_phys_grate_01"] = { "OnDamaged" } } },
}

-- Every power unit in the campaign: a battery in its socket (a trigger_lerp_object) sets off this relay, which opens
-- the door or powers the lift. The battery is each player's own copy, so only the game of whoever put it in went on
-- (session of 2026-12-15, a2_headcrabs_tunnel). The relay kills !activator, the battery: replayed with no activator.
HK.SOCKET_RELAY = "_powerunit_relay_battery_inserted"
for map, units in pairs({ a2_headcrabs_tunnel = { "9658_118" }, a3_hotel_lobby_basement = { "12_3451", "417_149" },
    a3_hotel_underground_pit = { "2_518" }, a3_hotel_interior_rooftop = { "2_5851", "2_5859", "2_5861" },
    a3_c17_processing_plant = { "254_2183_1621" }, a3_distillery = { "11578_2131", "11578_2132", "11578_2133" },
    a4_c17_tanker_yard = { "19_6993" }, a4_c17_zoo = { "295_469" } }) do
    local m = HK.LOOSE[map] or {}
    HK.LOOSE[map] = m
    m.logic_relay = m.logic_relay or {}
    for _, u in ipairs(units) do m.logic_relay[u .. HK.SOCKET_RELAY] = { "OnTrigger" } end
end

-- the power unit's name, if this is its relay
function HK.socketUnit(e)
    local name = HK.bare(e)
    if name:sub(-#HK.SOCKET_RELAY) == HK.SOCKET_RELAY then return name:sub(1, -#HK.SOCKET_RELAY - 1) end
end

-- Another player filled this one: ours takes no battery any more. The battery they used comes right after (pg); any
-- other quest item that goes over there stays here (the level also destroys batteries that are carried off).
HK.SOCKET_USED = 1
function HK.socketFilled(unit, from)
    W.socketBy, W.socketAt = from, Time()
    for _, name in ipairs({ unit .. "_powerunit_trigger_battery", "[PR#]" .. unit .. "_powerunit_trigger_battery" }) do
        for _, t in ipairs(Entities:FindAllByName(name)) do
            DoEntFireByInstanceHandle(t, "Disable", "", 0, nil, nil)
        end
    end
end

function HK.batteryUsed(e, from)
    return W.socketBy == from and Time() - W.socketAt < HK.SOCKET_USED and e:GetClassname() == "item_hlvr_prop_battery"
end

-- only counts for us once this is here: before that (our van hasn't crashed yet) we'll do it ourselves
HK.LOOSE_NEEDS = { relay_put_on_headphones = "russell_headset" }

function HK.looseReady(e)
    local need = HK.LOOSE_NEEDS[HK.bare(e)]
    return not need or #Entities:FindAllByName(need) > 0 or #Entities:FindAllByName("[PR#]" .. need) > 0
end

-- (all up front, like the io hooks: a world loaded from a save has the connections, and its things aren't hooked again)
for _, classes in pairs(HK.LOOSE) do
    for _, names in pairs(classes) do
        for _, outs in pairs(names) do
            for _, o in ipairs(outs) do
                _G["AMP_Loose_" .. o] = function(self, args)
                    if AMP and AMP.World and AMP.World.looseFired then
                        AMP.World.looseFired(self, o, args and args.activator)
                    end
                end
            end
        end
    end
end

function HK.looseHook()
    for class, names in pairs(HK.LOOSE[GetMapName()] or {}) do
        for _, e in ipairs(Entities:FindAllByClassname(class)) do
            local outs = names[HK.bare(e)]
            if outs and e:Attribute_GetIntValue("amp_lo", 0) == 0 then
                e:Attribute_SetIntValue("amp_lo", 1)
                for _, o in ipairs(outs) do e:RedirectOutput(o, "AMP_Loose_" .. o, e) end
            end
        end
    end
end

function HK.isLoose(e, output)
    local names = (HK.LOOSE[GetMapName()] or {})[e:GetClassname()]
    for _, o in ipairs(names and names[HK.bare(e)] or {}) do
        if o == output then return true end
    end
    return false
end

-- true the first time
function HK.looseOnce(e, output)
    local attr = "amp_lo_" .. output
    if e:Attribute_GetIntValue(attr, 0) == 1 then return false end
    e:Attribute_SetIntValue(attr, 1)
    return true
end

function W.looseFired(e, output, act)
    if not active() or not e or not IsValidEntity(e) or not HK.looseOnce(e, output) then return end
    send("io", refOf(e), output)
    -- (the battery is used up: so is the others' copy of it, or they'd have one to spare for another socket)
    if HK.socketUnit(e) and act and IsValidEntity(act) and act:GetClassname() == "item_hlvr_prop_battery" then
        local ref = refOf(act)
        W.suppressItem[ref] = true          -- (not again once it's gone)
        send("pg", ref)
    end
end

-- another player's did: so does ours. True if it was about one of these.
function HK.looseHeard(e, ref, output, from)
    if not HK.isLoose(e, output) then return false end
    if not HK.looseReady(e) then
        W.skip("in io", ref, output, "too early here")
        return true
    end
    if HK.looseOnce(e, output) then
        local unit = HK.socketUnit(e)
        if unit then HK.socketFilled(unit, from) end
        local p = not unit and Entities:GetLocalPlayer() or nil
        e:FireOutput(output, p, e, nil, 0)
        HK.keepOpen(e, output)
    else
        W.skip("in io", ref, output, "happened here already")
    end
    return true
end

-- The other way round: something shared that also shuts the way in behind whoever did it. Run for another player, it
-- would shut out someone who isn't in yet, with no way to open it from outside. These inputs, right after, keep ours
-- open; doing it ourselves shuts it as always.
-- map -> name of what they worked -> output -> { name, input }...
HK.KEEP_OPEN = {
    -- (shooting the padlock also shuts the way back to the valve, which whoever is still behind has to come through)
    a2_drainage = { ["3338_2522_padlock"] = { OnTakeDamage = { { "3338_clip_brush_for_wheel_backtrack", "Disable" } } } },
    -- (the breaker in the headcrab pit: the way in closes, and is locked 5 seconds after. Unlocked, it opens by hand.)
    a3_hotel_interior_rooftop = { room1_lights_circuitbreaker_switch = { OnCompletionB = {
        { "blackcrabarea_entrancedoor_lock_relay", "Disable" } } } },
    -- (the locker in the shed: a clip in its doorway until the drone's scene, which starts when you look from inside)
    a3_c17_processing_plant = { ["254_16189_locker_hack_plug"] = { OnPuzzleSuccess = {
        { "scanner_return_clip_door", "Disable" } } } },
    -- (the console at the top of the tower)
    a4_c17_water_tower = { tractor_beam_console = { OnConsoleStarted = {
        { "platoform_door_clip", "Disable" }, { "platform_door", "DisableCollision" } } } },
}
HK.KEEP_OPEN_AFTER = 0.2      -- (the level's own inputs have run by then)

function HK.keepOpen(e, output)
    local undo = ((HK.KEEP_OPEN[GetMapName()] or {})[HK.bare(e)] or {})[output]
    for _, u in ipairs(undo or {}) do
        for _, name in ipairs({ u[1], "[PR#]" .. u[1] }) do
            for _, t in ipairs(Entities:FindAllByName(name)) do
                dbg("keeping %s open: we may not be in yet", u[1])
                DoEntFireByInstanceHandle(t, u[2], "", HK.KEEP_OPEN_AFTER, nil, nil)
            end
        end
    end
end

---------------------------------------------------------------------------------------------------
-- wheels, levers, cranks, sliding doors (prop_animinteractable): whoever works one streams how far
-- along it is and the others' copies follow; finishing it fires its outputs everywhere (io)

local CRANK_MODEL = "models/interaction/anim_interact/hand_crank_wheel/hand_crank_wheel.vmdl"
-- the Position output NoVR fires while the player works these (useextra.lua), from the completion
local NOVR_POSITION = { ["12712_shotgun_wheel"] = function(v) return v / 2 end }

-- what NoVR's script does when the player finishes these (useextra.lua); when another player
-- finished it, it has to happen here too
local NOVR_DONE = {
    ["12712_shotgun_wheel"] = function()
        -- the winch locks with the bar back in and the shotgun on the lowered zombie can be taken
        local bar = Entities:FindByName(nil, "12712_shotgun_bar_for_wheel")
        if bar then bar:Kill() end
        SpawnEntityFromTableSynchronous("prop_dynamic_override", { targetname = "12712_shotgun_bar_for_wheel",
            model = "models/props/misc_debris/vort_winch_pipe.vmdl", origin = "711.395874 1319.248047 -168.302490",
            angles = "0.087952 120.220528 90.588112" })
        SendToConsole("ent_remove shotgun_pickup_blocker")
    end,
    barricade_door = function() SendToConsole("ent_fire barricade_lock_relay Trigger") end,
    verticaldoor_wheel = function()
        Entities:GetLocalPlayer():Attribute_SetIntValue("locked_jeff_in_freezer", 1)
        SendToConsole("ent_fire relay_verticaldoor_opened Trigger")
    end,
}
-- NoVR lets these be worked again after letting go; everything else is done once it's done
local NOVR_REUSABLE = { "elev_anim_door", "tractor_beam_console_lever", "console_selector_interact", "12712_shotgun_wheel" }

-- Wheels that turn more than once and wind something up: a roller door, the corpse with the shotgun. Their
-- completion counts turns (0 to limitforward), while GetCycle is where the wheel's animation is, and the
-- Position output (what the door follows) goes from 0 to 1 over the whole range. Taking one for the other put the
-- other player's door or corpse somewhere else. So what it winds is measured where the wheel is worked, and put
-- in the same place here. From the map data (devtools/ents.py): turns = limitforward; moves = func_movelinear, its
-- height at 0 and how far up it goes (no numbers: can't be measured, only follows); springs = goes back down
-- even after it was wound up all the way; also = what else Position feeds.
HK.WINDERS = {
    a2_headcrabs_tunnel = { ["12712_shotgun_wheel"] = { turns = 8, springs = true, moves = {
        { "12712_hanging_zombie_move_linear", -24, 256 }, { "12712_vort_wheel_move_linear" },
        { "12712_hanging_zombie_cable_move_linear" } } } },
    a2_pistol = { ["4464_135_interactive_wheel"] = { turns = 4, moves = { { "4464_139_verticaldoor_movelinear", 384, 90 } } } },
    a2_hideout = { ["4910_135_interactive_wheel"] = { turns = 4, moves = { { "4910_139_verticaldoor_movelinear", 0, 90 } } } },
    -- (both wheels are found elsewhere and put on: the one put on has the short name)
    a2_drainage = {
        interactive_wheel = { turns = 3, moves = { { "3338_2787_verticaldoor_movelinear", 32, 90 } } },
        ["3338_2774_interactive_wheel"] = { turns = 3, moves = { { "3338_2787_verticaldoor_movelinear", 32, 90 } } },
        interactive_wheel2 = { turns = 4, moves = { { "2678_4876_verticaldoor_movelinear", 335.545, 90 } } },
        ["2678_4866_interactive_wheel"] = { turns = 4, moves = { { "2678_4876_verticaldoor_movelinear", 335.545, 90 } } } },
    a3_distillery = { verticaldoor_wheel = { turns = 25, moves = { { "@verticaldoor", 322, 110 } },
        also = { "noisegen_crank_door", "GenerateNoise", "4" } } },      -- (the noise Jeff hears)
}
HK.WIND_SAME = 0.01           -- ours is this close to theirs (of the whole way): in the same place
HK.WIND_AGAIN = 0.1           -- ours springs back while theirs is held: put right this often
HK.WIND_BEAT = 0.5            -- a wheel held still says so this often (or ours would be let go of)
HK.WIND_REST = 1              -- let go of, and it hasn't turned this long: what it winds moves for other reasons

function HK.winder(e)
    local defs = HK.WINDERS[GetMapName()]
    return defs and defs[HK.bare(e)]
end

W.windCache = {}              -- name -> { list, at }: asked for on every frame while a wheel turns
function HK.windMovers(name)
    local c = W.windCache[name]
    local good = c and (#c.list > 0 or Time() - c.at < 1)
    for _, e in ipairs(good and c.list or {}) do if not IsValidEntity(e) then good = false end end
    if good then return c.list end
    local list = Entities:FindAllByName(name)
    if #list == 0 then list = Entities:FindAllByName("[PR#]" .. name) end
    W.windCache[name] = { list = list, at = Time() }
    return list
end

-- how far up what it winds is here, 0 to 1 (nil: can't tell)
function HK.wound(def)
    local m = def.moves[1]
    local e = HK.windMovers(m[1])[1]
    if not e or not IsValidEntity(e) then return nil end
    return math.max(0, math.min(1, (e:GetOrigin().z - m[2]) / m[3]))
end

function HK.windTo(e, def, f)
    DoEntFireByInstanceHandle(e, "SetCompletionValue", string.format("%.4f", f * def.turns), 0, nil, nil)
    for _, m in ipairs(def.moves) do
        for _, t in ipairs(HK.windMovers(m[1])) do
            DoEntFireByInstanceHandle(t, "SetPosition", string.format("%.4f", f), 0, nil, nil)
        end
    end
end

local function animState(e)
    local st = W.anims[e]
    if not st then
        st = { snaps = {} }
        W.anims[e] = st
    end
    return st
end

local function animTouched(e, holding)
    if W.isShut(e) then return end
    local st = animState(e)
    st.holding = holding
    if st.remote then return end   -- someone else is working it (ours from when they stop: see renderAnims)
    st.driveUntil = Time() + (holding and 3600 or AI_DRIVE)
end

function AMP_AnimGrab(self)
    if AMP and AMP.World == W and active() and self and IsValidEntity(self) then animTouched(self, true) end
end

function AMP_AnimRelease(self)
    if AMP and AMP.World == W and active() and self and IsValidEntity(self) then animTouched(self, false) end
end

-- the Position output the others should fire along with the completion value, or nil
local function animPosition(e, v)
    if A.isVR then return v end   -- the game itself fires it as the hand moves
    local f = NOVR_POSITION[e:GetName()]
    if f then return f(v) end
    if e:GetModelName() == CRANK_MODEL then return v end
    return nil
end

local function sendAnims(now)
    for e, st in pairs(W.anims) do
        if not IsValidEntity(e) then
            W.anims[e] = nil
        elseif not st.remote and not st.holding and now < (st.driveUntil or 0) and HK.levelMoves(e) then
            -- (let go of, and the level shuts it behind us: the others' stays as we left it)
            st.driveUntil = nil
        elseif not st.remote and now < (st.driveUntil or 0) then
            local v = e:GetCycle()
            local def = A.isVR and HK.winder(e)
            local up = def and HK.wound(def)
            -- (what it winds isn't here: where the wheel's animation is would put theirs in the wrong place)
            local lost = def and not up
            if lost and not st.lost then dbg("%s: what it winds isn't here, so nothing is sent", e:GetName()) end
            st.lost = lost
            if up then
                if not st.cyc or math.abs(v - st.cyc) > 0.0005 then st.cyc, st.cycAt = v, now end
                -- (the level shutting the door behind us isn't us turning the wheel)
                if not st.holding and now - st.cycAt > HK.WIND_REST then st.driveUntil = nil end
                v = up * def.turns
                if st.holding and now - (st.sentAt or 0) > HK.WIND_BEAT then st.sent = nil end
            end
            if not st.lastV or math.abs(v - st.lastV) > 0.0005 then st.lastV, st.lastChange = v, now end
            local moving = now - (st.lastChange or -100) < AI_IDLE
            if not lost and (not st.sent or math.abs(v - st.sent) > 0.0005) and (not moving or now - (st.sentAt or -100) >= AI_RATE) then
                st.sent, st.sentAt = v, now
                local pos = up or animPosition(e, v)
                if not moving then
                    dbg("%s: worked to %.3f (%s up), cycle %.3f", e:GetName(), v, up and string.format("%.3f", up) or "?", e:GetCycle())
                end
                send("ai", refOf(e), string.format("%.4f", v), pos and string.format("%.4f", pos) or "-")
            end
        end
    end
end

local function applyAnim(e, st, v, pos)
    local def = pos and HK.winder(e)
    if def then
        pos = math.max(0, math.min(1, pos))
        local now = Time()
        local new = not st.applied or math.abs(pos - st.applied) >= 0.0002
        if not new then
            if now < (st.again or 0) then return end
            local up = HK.wound(def)
            if not up or math.abs(up - pos) < HK.WIND_SAME then return end
        end
        st.applied, st.again = pos, now + HK.WIND_AGAIN
        HK.windTo(e, def, pos)
        if new and def.also then DoEntFire(def.also[1], def.also[2], def.also[3], 0, nil, nil) end
        return
    end
    if st.applied and math.abs(v - st.applied) < 0.0002 then return end
    st.applied = v
    DoEntFireByInstanceHandle(e, "SetCompletionValue", string.format("%.4f", v), 0, nil, nil)
    -- SetCompletionValue fires nothing; whatever follows the wheel (a winch, a gate) listens to Position
    if pos then
        if e:GetName() == "" then e:SetEntityName("amp_ai_" .. e:GetEntityIndex()) end
        SendToConsole("ent_fire_output " .. e:GetName() .. " Position " .. string.format("%.4f", pos))
    end
end

local function renderAnims(now)
    for e, st in pairs(W.anims) do
        if st.remote then
            local snaps = st.snaps
            local n = #snaps
            if not IsValidEntity(e) then
                W.anims[e] = nil
            elseif n > 0 then
                local rt = now - AI_INTERP
                local v, pos
                if rt <= snaps[1].t or n == 1 then
                    v, pos = snaps[1].v, snaps[1].pos
                elseif rt >= snaps[n].t then
                    v, pos = snaps[n].v, snaps[n].pos
                else
                    for i = n - 1, 1, -1 do
                        local a, b = snaps[i], snaps[i + 1]
                        if a.t <= rt then
                            local f = (rt - a.t) / math.max(b.t - a.t, 0.001)
                            v = a.v + (b.v - a.v) * f
                            if a.pos and b.pos then pos = a.pos + (b.pos - a.pos) * f else pos = b.pos end
                            break
                        end
                    end
                end
                while #snaps > 2 and snaps[2].t < rt do table.remove(snaps, 1) end
                if v then applyAnim(e, st, v, pos) end
                -- the stream ended and we've played it out: it's anyone's again
                if now - st.lastRecv > 1.0 and rt >= snaps[#snaps].t then
                    st.remote, st.snaps, st.applied, st.lastV, st.sent = nil, {}, nil, nil, nil
                    if st.holding then st.driveUntil = now + 3600 end   -- (we took hold of it meanwhile)
                end
            end
        end
    end
end

local function onAnimMsg(from, ref, v, pos)
    local e = resolve(ref)
    if not e or e:GetClassname() ~= "prop_animinteractable" then return end
    if HK.cabDoorApart(e) or W.isShut(e) then return end
    local st = animState(e)
    local now = Time()
    -- we're working it too and win ties. (In VR only while it's in our hand: one we had let go of kept ignoring
    -- the others for 20 seconds, so a window the host had tried stayed shut there when the guest opened it.)
    if now < (st.driveUntil or 0) and (st.holding or not A.isVR) and from > myId() then return end
    st.driveUntil = nil
    st.remote = from
    st.lastRecv = now
    st.lastRemotePos = pos
    st.lastRemoteV = v            -- (kept after the stream ends, for settleAnim)
    table.insert(st.snaps, { t = now, v = v, pos = pos })
    if #st.snaps > 20 then table.remove(st.snaps, 1) end
end

-- Another player finished working one: before its completion outputs run here, put ours where theirs
-- ended and keep it there. The level usually locks one once it's done (a roller door's crank disables
-- itself), and most cranks spring back when let go: ours would roll back to the start, the door it drives
-- would drop shut, and the crank would then be locked with the door closed, leaving no way through
-- (a2_pistol, a2_hideout, a2_drainage; devtools/scan_scripted.py lists them all).
local function settleAnim(e, output)
    local st = W.anims[e]
    local v = st and st.lastRemoteV
    if not v then
        -- (they finished it, and how far it got never came: what it winds up is all the way up there)
        local def = HK.winder(e)
        if not def or def.springs or output:sub(1, 13) ~= "OnCompletionA" then return end
        dbg("%s finished by another player, unseen: ours wound up all the way", e:GetName())
        HK.windTo(e, def, 1)
        DoEntFireByInstanceHandle(e, "SetReturnToCompletionAmount", string.format("%.4f", def.turns), 0, nil, nil)
        return
    end
    st.applied = nil
    local def = st.lastRemotePos and HK.winder(e)
    if def then
        applyAnim(e, st, v, st.lastRemotePos)
        -- (only one wound up all the way stays there: the rest go back down when let go of, and so does theirs)
        if def.springs or st.lastRemotePos < 0.9 then return end
        v = st.lastRemotePos * def.turns
    else
        applyAnim(e, st, v, animPosition(e, v))
    end
    DoEntFireByInstanceHandle(e, "SetReturnToCompletionAmount", string.format("%.4f", v), 0, nil, nil)
    dbg("%s finished by another player: ours settled at %.3f", e:GetName(), v)
end

-- another player finished working one (its completion output came in)
local function animCompleted(e)
    if A.isVR or e:Attribute_GetIntValue("amp_done", 0) == 1 then return end
    e:Attribute_SetIntValue("amp_done", 1)
    local name = e:GetName()
    local reusable = false
    for _, s in ipairs(NOVR_REUSABLE) do if name:find(s, 1, true) then reusable = true end end
    if not reusable then e:Attribute_SetIntValue("used", 1) end
    local f = NOVR_DONE[name]
    if f then f() end
end

-- A story trigger another player set off waits until the local player gets there: replayed wherever we
-- stand, it would start the scene, close the door behind them and remove itself while we're still on the
-- other side, with no way left to set it off (C3). Walking into it ourselves fires it the normal way.
-- "There" means inside it: the level puts these just past the door they close (Russell's lab lockers 95
-- units in, the glove room door 87), so firing it anywhere near would shut the door in front of us.
-- devtools/scan_scripted.py lists every one in the campaign.
local TG_PAD = 16             -- this close to its volume counts as in it
local TG_NEAR = 40            -- without a volume to go by: this close to its middle

local function nearTrigger(t, p)
    local o = t:GetOrigin()
    local at = p:GetOrigin()
    local ok, mins, maxs = pcall(function() return t:GetBoundingMins(), t:GetBoundingMaxs() end)
    if ok and mins and maxs and (maxs - mins):Length() > 1 then
        at = A.ToLocal(o, t:GetAngles().y, at)       -- (its bounds don't follow its rotation)
        local lo, hi = mins, maxs
        -- (the player's origin is at their feet: a trigger floating at chest height still counts)
        return at.x > lo.x - TG_PAD and at.x < hi.x + TG_PAD and at.y > lo.y - TG_PAD and at.y < hi.y + TG_PAD
            and at.z > lo.z - TG_PAD - 64 and at.z < hi.z + TG_PAD
    end
    return (t:GetCenter() - at):Length() < TG_NEAR
end

-- act: our player when theirs walked in; nil when an object set it off (see AMP_WorldTriggerFired)
local function fireTrigger(t, ref, act)
    W.ioQuiet["tg " .. ref] = Time() + IO_ECHO
    W.tgFiredAt = Time()
    W.shutBehind(t)
    t:FireOutput("OnStartTouch", act, t, nil, 0)
    t:FireOutput("OnTrigger", act, t, nil, 0)
    -- a trigger_once that fired remotely mustn't fire again when we walk through it
    DoEntFireByInstanceHandle(t, "Kill", "", 0.1, nil, nil)
end

-- Ambush triggers fire here at once: held back, one world would get the enemies and the other not, and
-- the host's enemy audit would then remove them or resync us (devtools/gen_trigger_rules.py lists the
-- trigger_once in each map that only spawns or wakes enemies, and closes, locks or teleports nothing).
HK.AMBUSH_MATCH = 4           -- how close (units) a trigger's origin must be to a listed one
HK.AMBUSH_SETTLE = 90         -- after we set a trigger off, our enemies aren't the host's ghosts for this long
HK.AMBUSH_CATCHUP = 30        -- after a held-back trigger fires here, its enemies have this long to show up
function HK.ambushNow(t)
    local map = GetMapName()
    if HK.ambushMap ~= map then
        HK.ambushMap = map
        local rules = AMP_TRIGGER_RULES and AMP_TRIGGER_RULES[map]
        HK.ambush = rules and rules.now or {}
    end
    local o = t:GetOrigin()
    for _, v in ipairs(HK.ambush) do
        if math.abs(o.x - v[1]) < HK.AMBUSH_MATCH and math.abs(o.y - v[2]) < HK.AMBUSH_MATCH
            and math.abs(o.z - v[3]) < HK.AMBUSH_MATCH then
            return true
        end
    end
    return false
end

-- An ambush behind a trigger_multiple or trigger_look (trigger_rules.lua, multi). Each player's own copy of these
-- normally fires when they get there, but these would put the enemies in one world only. -> its rule, or nil
function HK.ambushMulti(t)
    local rules = AMP_TRIGGER_RULES and AMP_TRIGGER_RULES[GetMapName()]
    local o, class = t:GetOrigin(), t:GetClassname()
    for _, v in ipairs(rules and rules.multi or {}) do
        if v[4] == class and math.abs(o.x - v[1]) < HK.AMBUSH_MATCH and math.abs(o.y - v[2]) < HK.AMBUSH_MATCH
            and math.abs(o.z - v[3]) < HK.AMBUSH_MATCH then
            return v
        end
    end
end

function HK.startAmbush(t, ref, rule)
    if t:Attribute_GetIntValue("amp_ts", 0) == 1 then return W.skip("in tg", ref, nil, "we set it off already") end
    t:Attribute_SetIntValue("amp_ts", 1)
    W.ioQuiet["tg " .. ref] = Time() + IO_ECHO
    W.tgFiredAt = Time()
    dbg("trigger %s: their ambush starts here too", ref)
    t:FireOutput("OnTrigger", not W.journal and Entities:GetLocalPlayer() or nil, t, nil, 0)
    if not rule[5] then DoEntFireByInstanceHandle(t, "Kill", "", 0.1, nil, nil) end
end

local function onTrigger(ref, from, how)
    local t = resolve(ref)
    local rule = t and HK.ambushMulti(t)
    if rule then return HK.startAmbush(t, ref, rule) end
    if not t or t:GetClassname() ~= "trigger_once" then
        return W.skip("in tg", ref, nil, t and "it's a %s here" or "not here (already fired, or never was)", t and t:GetClassname())
    end
    local p = Entities:GetLocalPlayer()
    if not p then return end
    -- (a catch-up after loading the level: it all happened before we got here, so it happens now - with
    -- no activator: whatever it does to "!activator" was done to whoever set it off, not to us)
    if W.journal then
        W.pendingTg[ref] = nil
        fireTrigger(t, ref, nil)
        return
    end
    local act = how ~= "o" and p or nil
    if HK.ambushNow(t) or nearTrigger(t, p) then
        W.pendingTg[ref] = nil
        fireTrigger(t, ref, act)
        return
    end
    if not W.pendingTg[ref] then
        dbg("trigger %s held back until we get there", ref)
        W.pendingTg[ref] = { t = t, from = from, since = Time(), how = how }
        local pp = A.puppets and A.puppets[from]
        if A.Note and pp and pp.name then
            A.Note((string.gsub(pp.name, "_", " ")) .. " went on ahead - catch up to them")
        end
    end
end

-- the held-back triggers, oldest first (the order they happened over there)
function HK.pendingInOrder()
    local list = {}
    for ref, pend in pairs(W.pendingTg) do list[#list + 1] = { ref = ref, pend = pend } end
    table.sort(list, function(a, b) return a.pend.since < b.pend.since end)
    return list
end

-- fired once we're there; dropped once they're gone (we walked through ours)
local function checkPendingTriggers(p)
    for _, it in ipairs(HK.pendingInOrder()) do
        local ref, pend = it.ref, it.pend
        local t = pend.t
        if not IsValidEntity(t) then
            W.pendingTg[ref] = nil
        elseif nearTrigger(t, p) then
            W.pendingTg[ref] = nil
            dbg("trigger %s: we got there, firing it", ref)
            fireTrigger(t, ref, pend.how ~= "o" and p or nil)
        end
    end
end

-- after a teleport to another player we're past everything they set off on the way: their held-back
-- triggers fire now, in order, or the story behind them (a scene that opens the next door) never runs
function W.FirePendingTriggers(why)
    local p = Entities:GetLocalPlayer()
    if not p then return end
    HK.sendLifts(why)
    for _, it in ipairs(HK.pendingInOrder()) do
        W.pendingTg[it.ref] = nil
        if IsValidEntity(it.pend.t) then
            dbg("trigger %s: firing it (%s)", it.ref, why)
            fireTrigger(it.pend.t, it.ref, it.pend.how ~= "o" and p or nil)
        end
    end
end

---------------------------------------------------------------------------------------------------
-- fork: lifts. Each world moves its own lift: the buttons, levers and triggers that drive it are replayed
-- (io), and the level's own logic does the rest. What that alone gets wrong:
--   * a button inside the cab, replayed for a player who isn't in theirs, sends their lift off without them,
--     often for good (it goes one way, once). Theirs stays where it is instead, working, for them to ride;
--     if they're brought to the others by teleport, it's sent after all (what waits at the top needs it).
--   * the two cabs are never at quite the same height, so whoever rides one is shown sunk into the floor of
--     the other: riders say where their lift is (lp), and are shown the same way above ours.
--   * a control held down to move (a hoist's up / down, a crane's lever) is worked in quick short presses:
--     the checks that drop repeated outputs would lose some of them, and the two lifts drift apart.
--   lp  ref how x y z     our lift is here: how 1 = we're aboard, 2 = we worked it and it has stopped
-- From the map data (devtools/ents.py). aboard: the trigger that attaches a player to the lift. cab: buttons
-- inside it. hold: controls worked by holding. door: the cab's door, worked by hand. proxy: what turns saving back
-- on when the lift arrives (closing the door turned it off). (The intro's and the distillery's lifts are fakes that teleport
-- whoever stands in them, and look after themselves; the tanker yard's starts when you step in.)
HK.LIFTS = {
    a3_station_street = { { lift = "2_8127_elev_base_ent", aboard = "2_8127_elev_trigger_player_inside",
        cab = { "2_8127_elev_button_floor_1", "2_8127_elev_button_floor_2" } } },
    a3_hotel_underground_pit = { { lift = "2_203_elev_base_ent", aboard = "2_203_elev_trigger_player_inside",
        cab = { "2_203_elev_button_elevator" }, door = "2_203_elev_anim_door" } },
    a3_hotel_street = { { lift = "elev_base_ent", aboard = "trigger_player_on_elev_2", cab = { "elev_button_elevator" },
        door = "elev_anim_door", proxy = "substation_player_proxy" } },
    a3_c17_processing_plant = { { lift = "1517_3301_lift_tracktrain_mover", aboard = "1517_3301_lift_trigger_player_inside",
        hold = { "lift_button_up", "lift_button_down" } } },
    a4_c17_parking_garage = { { lift = "@elev_base_ent", aboard = "trigger_parent_player_to_elevator",
        cab = { "18918_5316_button_center_pusher" } },
        -- (the beam at the end: it starts by itself, only its riders need placing)
        { lift = "mover_ufo_beam", aboard = "trigger_parent_player_to_elevator" } },
    a4_c17_tanker_yard = { { lift = "@elevator_train", aboard = "elev_trigger_player_inside" } },
    -- (the cranes' levers have no name: where they stand)
    a4_c17_water_tower = { { lift = "mover_crane_3", hold = { "lift_button_up", "lift_button_down" } },
        { lift = "mover_crane_1", lever = { 2638, 5881, -31 } }, { lift = "mover_crane_2", lever = { 2638, 5874, -31 } } },
}
HK.LIFT_SAME = 48             -- cabs closer than this count as at the same place for a rider (or we're in ours too)
HK.CAB_HALF = 56              -- in a cab, when its trigger doesn't say how big it is: this close to its middle
HK.LIFT_BEAT = 1              -- a rider whose lift stands still says so this often
HK.LIFT_SILENT = 3            -- no word for this long: not riding any more
HK.LIFT_FIX = { 2, 32 }       -- a crane that stopped this far from theirs is put where theirs is
HK.HOLD_ECHO = 1.5            -- a replayed held control: our own hook's echo comes within this, once per replay
W.holdEcho = {}               -- "ref output" -> { left, till }
W.riders = {}                 -- player -> { l, snaps, last }: aboard a lift in their world
W.liftWaits = {}              -- lift -> { name, from, outs }: a cab button they pressed without us aboard

function HK.bare(e) return (e:GetName():gsub("^%[PR#%]", "")) end

-- this level's lifts: { def, e, trig }. Found once, again when one is gone.
function HK.lifts()
    local map = GetMapName()
    local defs = HK.LIFTS[map]
    if not defs then return {} end
    local l = W.liftList
    if l and l.map == map then
        local good = #l == #defs
        for _, it in ipairs(l) do if not IsValidEntity(it.e) then good = false end end
        if good or Time() < l.again then return l end
    end
    l = { map = map, again = Time() + 5 }
    for _, def in ipairs(defs) do
        local it
        for _, e in ipairs(Entities:FindAllByClassname("func_tracktrain")) do
            if HK.bare(e) == def.lift then it = { def = def, e = e } end
        end
        if it and def.aboard then
            -- (the garage has two triggers of that name: the one at the lift)
            local best
            for _, t in ipairs(Entities:FindAllByClassname("trigger_multiple")) do
                if HK.bare(t) == def.aboard then
                    local d = (t:GetOrigin() - it.e:GetOrigin()):Length()
                    if not best or d < best then best, it.trig = d, t end
                end
            end
        end
        if it then l[#l + 1] = it end
    end
    -- (in the log: whether the names in the map data are the ones the game uses)
    local found = {}
    for _, it in ipairs(l) do found[#found + 1] = it.def.lift .. (it.def.aboard and not it.trig and " (no trigger)" or "") end
    local line = string.format("lifts here: %d of %d found: %s", #l, #defs, table.concat(found, ", "))
    if line ~= W.liftLine then
        W.liftLine = line
        dbg("%s", line)
    end
    W.liftList = l
    return l
end

function HK.aboard(it, p)
    if it.trig == nil or not IsValidEntity(it.trig) then return false end
    -- attached by the level itself (the plant's attaches to the trigger)
    local anchor = p:GetHMDAnchor()
    local to = anchor and anchor:GetMoveParent()
    local yes = to ~= nil and (to == it.e or to == it.trig)
    if not yes then
        local ok, mins, maxs = pcall(function() return it.trig:GetBoundingMins(), it.trig:GetBoundingMaxs() end)
        if ok and mins and maxs and (maxs - mins):Length() > 1 then
            yes = nearTrigger(it.trig, p)
        else
            -- (most of these start disabled, and one that is may not give its size: by where it is. They float
            -- up to 82 units over the cab's floor)
            local d = p:GetOrigin() - it.trig:GetOrigin()
            yes = math.sqrt(d.x * d.x + d.y * d.y) < HK.CAB_HALF and d.z > -110 and d.z < 30
        end
    end
    if yes ~= it.was then
        it.was = yes
        dbg("lift %s: %s", it.def.lift, yes and "we're aboard" or "we're not aboard")
    end
    return yes
end

-- the lift a control works: it, "cab" | "hold" (nil: none)
function W.liftControl(e)
    local lifts = HK.lifts()
    if #lifts == 0 then return nil end
    local class = e:GetClassname()
    local name = HK.bare(e)
    for _, it in ipairs(lifts) do
        for _, b in ipairs(it.def.cab or {}) do
            if name == b or name == b .. "_handpose" then return it, "cab" end
        end
        for _, b in ipairs(it.def.hold or {}) do if name == b then return it, "hold" end end
        local v = it.def.lever
        if v and class == "prop_animinteractable" then
            -- (two levers 7 units apart)
            local o = e:GetOrigin()
            if math.abs(o.x - v[1]) < 3 and math.abs(o.y - v[2]) < 3 and math.abs(o.z - v[3]) < 3 then return it, "hold" end
        end
    end
    return nil
end

-- we worked a control ourselves
function W.liftWorked(e)
    local it = W.liftControl(e)
    if not it then return end
    it.mine = true
    it.fix = nil
    W.liftWaits[it.e] = nil
end

-- our lift stayed behind or is under way while they work their cab's door: it isn't this door they're at. Ours
-- would open on the move, or lock the button we still need.
function HK.cabDoorApart(e)
    if W.journal or e:GetClassname() ~= "prop_animinteractable" then return false end
    for _, it in ipairs(HK.lifts()) do
        if it.def.door and HK.bare(e) == it.def.door then
            return W.liftWaits[it.e] ~= nil or (it.movedAt ~= nil and Time() - it.movedAt < 0.5)
        end
    end
    return false
end

-- a held control's hook echoing a replay (one each)
function W.holdEchoed(id)
    local h = W.holdEcho[id]
    if not h or h.left <= 0 or Time() > h.till then return false end
    h.left = h.left - 1
    return true
end

-- another player pressed a button in their cab: if we aren't in ours, it doesn't leave without us
function HK.leftBehind(from, e, ref, output)
    local it, kind = W.liftControl(e)
    if not it then return false end
    it.mine = nil
    if kind ~= "cab" or W.journal or W.liftSend then return false end
    local p = Entities:GetLocalPlayer()
    if not p or not it.trig or not IsValidEntity(it.trig) or HK.aboard(it, p) then return false end
    if e:GetClassname() == "prop_handpose" then return true end      -- (it only presses the button, which comes by itself)
    local wait = W.liftWaits[it.e]
    if not wait or wait.ref ~= ref then
        wait = { ref = ref, from = from, outs = {} }
        W.liftWaits[it.e] = wait
    end
    wait.outs[output] = true      -- (which ones fired: OnPressed, OnIn...)
    -- (closing the cab's door turned saving off until the lift arrives, and ours isn't going: the host must be able to)
    if it.def.proxy then
        for _, q in ipairs(Entities:FindAllByClassname("logic_playerproxy")) do
            if HK.bare(q) == it.def.proxy then DoEntFireByInstanceHandle(q, "SetEnableSaving", "", 0, nil, nil) end
        end
    end
    -- (theirs is at another floor already: there's nothing to tell)
    local r = W.riders[from]
    local theirs = r and r.it.e == it.e and r.snaps[#r.snaps]
    if theirs and (theirs.pos - it.e:GetOrigin()):Length() > HK.LIFT_SAME then return true end
    dbg("lift %s: %d left without us, ours stays (%s %s)", it.def.lift, from, ref, output)
    if Time() >= (it.nextNote or 0) then
        it.nextNote = Time() + 10
        A.Note(W.playerName(from) .. " took the lift. Yours is still here: ride it when you're ready.")
    end
    return true
end

function W.playerName(id)
    local pp = A.puppets and A.puppets[id]
    return (pp and pp.name or ("Player" .. tostring(id))):gsub("_", " ")
end

function HK.tickLifts(now, p)
    for _, it in ipairs(HK.lifts()) do
        local o = it.e:GetOrigin()
        if not it.at or (o - it.at):Length() > 0.05 then it.movedAt = now end
        it.at = o
        local still = now - (it.movedAt or now) > 0.5
        if it.movedAt == now and it.beenStill then W.liftWaits[it.e] = nil end   -- (ours went too, whatever sent it)
        it.beenStill = still
        local aboard = HK.aboard(it, p)
        if aboard then
            local since = now - (it.sentAt or -100)
            if since >= HK.LIFT_BEAT or (since >= (propTiming()) and (o - it.sentPos):Length() > 0.2) then
                send("lp", refOf(it.e), 1, f1(o.x), f1(o.y), f1(o.z))
                it.sentAt, it.sentPos = now, o
            end
        elseif it.sentAt then
            it.sentAt = nil
            send("lp", refOf(it.e), 0, f1(o.x), f1(o.y), f1(o.z))
        end
        if it.mine and it.def.hold or it.mine and it.def.lever then
            if not still then
                it.worked = true
            elseif it.worked then
                it.worked = nil
                send("lp", refOf(it.e), 2, f1(o.x), f1(o.y), f1(o.z))
            end
        end
        -- theirs stopped a little away from ours: put it right once ours has stopped too
        if it.fix and still then
            local d = (it.fix - o):Length()
            dbg("lift %s stopped %.1f from theirs", it.def.lift, d)
            -- (one carried by a moving model isn't ours to place)
            if d >= HK.LIFT_FIX[1] and d <= HK.LIFT_FIX[2] and not it.e:GetMoveParent() and not aboard
                and (p:GetOrigin() - o):Length() > 200 then
                it.e:SetAbsOrigin(it.fix)
            end
            it.fix = nil
        end
    end
end

function HK.liftHeard(from, ref, how, pos)
    local e = resolve(ref)
    if not e then return end
    for _, it in ipairs(HK.lifts()) do
        if it.e == e then
            if how == 2 then
                if not it.mine then it.fix = pos end
            elseif how == 1 then
                local r = W.riders[from]
                if not r or r.it.e ~= e then
                    r = { it = it, snaps = {} }
                    W.riders[from] = r
                end
                r.last = Time()
                -- they took it without us and came back: nothing to catch up on
                local wait = W.liftWaits[e]
                if wait and wait.from == from then
                    local d = (pos - e:GetOrigin()):Length()
                    if d > HK.LIFT_SAME then wait.away = true
                    elseif wait.away and d < 4 then W.liftWaits[e] = nil end
                end
                table.insert(r.snaps, { t = r.last, pos = pos, ang = { 0, 0, 0 } })
                if #r.snaps > 20 then table.remove(r.snaps, 1) end
            else
                W.riders[from] = nil
            end
        end
    end
end

-- for main.lua: a player riding a lift, shown at the time rt: how far to move them so they stand in our cab as
-- they do in theirs, and where our cab is. nil: not riding, or our lift is somewhere else altogether.
function W.Riding(from, rt)
    local r = W.riders[from]
    if not r then return nil end
    if Time() - r.last > HK.LIFT_SILENT or not IsValidEntity(r.it.e) then
        W.riders[from] = nil
        return nil
    end
    local base = r.it.e:GetOrigin()
    local shift = base - (W.sample(r.snaps, rt))
    if shift:Length() > HK.LIFT_SAME then
        local p = Entities:GetLocalPlayer()
        if not p or not HK.aboard(r.it, p) then return nil end
    end
    return shift, base
end

-- For "Go to them": someone at this spot is in their lift, which isn't where ours is. Beside them there's only our
-- empty shaft: go to the same place in our own cab (the button they pressed is replayed then, and it follows).
function W.LiftSpot(pos)
    for from, r in pairs(W.riders) do
        if Time() - r.last <= HK.LIFT_SILENT and IsValidEntity(r.it.e) and #r.snaps > 0 then
            local theirs = r.snaps[#r.snaps].pos
            local pp = A.puppets and A.puppets[from]
            local last = pp and pp.snaps[#pp.snaps]
            if last and (last.pos - pos):Length() < 100 then
                return pos + (r.it.e:GetOrigin() - theirs), true
            end
        end
    end
    return pos
end

---------------------------------------------------------------------------------------------------
-- fork: barnacles. Damage and deaths already go both ways (nd, nh, kd), so shooting one that holds another
-- player, in your own world, kills theirs. The others are told who is caught, and where.
--   bg  ref 1|0     a barnacle caught us here / let go
-- The event doesn't name it: the living one closest to straight above us.
HK.BARNACLE_REACH = 160       -- sideways
W.caught = {}                 -- player -> the barnacle (ours) that holds them in their world

function HK.barnacleEvent(grabbed)
    local p = Entities:GetLocalPlayer()
    if not p then return end
    if not grabbed then
        if W.myBarnacle then send("bg", W.myBarnacle.ref, 0) end
        W.myBarnacle = nil
        return
    end
    local at = p:GetOrigin()
    local best, bestD = nil, HK.BARNACLE_REACH
    for _, e in ipairs(Entities:FindAllByClassname("npc_barnacle")) do
        local o = e:GetOrigin()
        local d = math.sqrt((o.x - at.x) ^ 2 + (o.y - at.y) ^ 2)
        if d < bestD and o.z > at.z and e:IsAlive() then best, bestD = e, d end
    end
    dbg("caught by a barnacle: %s", best and refOf(best) or "none found above us")
    if not best then return end
    W.myBarnacle = { e = best, ref = refOf(best) }
    send("bg", W.myBarnacle.ref, 1)
end

-- the release event may not come when it's killed from outside
function HK.tickBarnacle()
    local b = W.myBarnacle
    if b and (not IsValidEntity(b.e) or not b.e:IsAlive()) then HK.barnacleEvent(false) end
end

function HK.barnacleHeard(from, ref, held)
    if not held then
        if W.caught[from] then A.Note(W.playerName(from) .. " is free.") end
        W.caught[from] = nil
        return
    end
    local e = resolve(ref, NPC_TOLERANCE)
    if e and e:GetClassname() ~= "npc_barnacle" then return end
    if e and not e:IsAlive() then
        -- ours is dead already, so there's nothing here to shoot: theirs should be too
        local o = e:GetOrigin()
        dbg("barnacle %s holds %d but is dead here: killing theirs", ref, from)
        send("kd", ref, f1(o.x), f1(o.y), f1(o.z))
        return
    end
    if W.caught[from] then return end
    W.caught[from] = true
    -- (none here: removed, or never appeared)
    if not e then
        dbg("barnacle %s that holds %d isn't in our world", ref, from)
        A.Note(W.playerName(from) .. " is caught by a barnacle! They'll have to shoot it themselves.")
        return
    end
    A.Note(W.playerName(from) .. " is caught by a barnacle! Shoot it to free them.")
end

local function onOutput(ref, output, from)
    local e = resolve(ref)
    if not e then return end
    local class = e:GetClassname()
    if HK.mineHeard(e, ref, output, from) then return end
    if HK.looseHeard(e, ref, output, from) then return end
    local allowed = IO_SET[class]
    if not allowed or not allowed[output] then return W.skip("in io", ref, output, "not shared for %s", class) end
    if W.panelOpened(e, ref, output, from) then return end
    if TRIGGERS[class] then       -- (not shared: see onLocalOutput; an older build may still send them)
        dbg("not replaying %s %s %s: our own copy fires when we get there", class, ref, output)
        return
    end
    -- Another player can open a door for us, never shut one: the level closes doors behind whoever got
    -- through (often with the player's hand nowhere near, so it counts as theirs), and closing ours from
    -- here would shut out a player who isn't through yet. Our own copy of the level closes ours when we get
    -- there (C3). A door closed by hand stays open here, which is harmless.
    if DOOR_SHUT[output] and DOOR_CLASSES[class] and not W.journal then
        dbg("not closing %s %s: only our own level shuts doors on us", class, ref)
        return
    end
    -- Nor is "fully open": all it does in the campaign is lock the tunnel gates open (a1_intro_world_2), and a gate
    -- that's still shut here would be locked shut. Ours says so itself when it gets there.
    if output == "OnFullyOpen" and DOOR_CLASSES[class] then return end
    if HK.leftBehind(from, e, ref, output) then return end
    if W.isShut(e) then return W.skip("in io", ref, output, "the level shut ours behind us") end
    if HK.cabDoorApart(e) then return W.skip("in io", ref, output, "their lift's door, and ours is elsewhere") end
    local id = ref .. " " .. output
    local now = Time()
    local _, control = W.liftControl(e)
    local hold = control == "hold"       -- (worked in quick short presses: every one counts)
    if not W.journal and not hold and now - (W.ioSeen[id] or -100) < IO_DUPLICATE then
        return W.skip("in io", ref, output, "just happened here already")
    end
    W.ioSeen[id] = now
    if hold then
        local h = W.holdEcho[id]
        if not h or now > h.till then h = { left = 0 } end
        h.left, h.till = h.left + 1, now + HK.HOLD_ECHO
        W.holdEcho[id] = h
    else
        W.ioQuiet[id] = now + IO_ECHO
    end
    local p = Entities:GetLocalPlayer()
    if class == "prop_animinteractable" and output:sub(1, 12) == "OnCompletion" and not W.journal then settleAnim(e, output) end
    local input = IO_INPUTS[class] and IO_INPUTS[class][output]
    if input then
        DoEntFireByInstanceHandle(e, input, "", 0, p, p)
    else
        e:FireOutput(output, p, e, nil, 0)
    end
    if class == "prop_animinteractable" and output:sub(1, 13) == "OnCompletionA" then animCompleted(e) end
    HK.keepOpen(e, output)
end

-- a use we're replaying runs NoVR's script, which often goes on to use other things nearby (a lock
-- opens its door); those are part of the replay, not something the local player did
local function partOfReplay(e, now)
    local c = e:GetCenter()
    for i = #W.replays, 1, -1 do
        local r = W.replays[i]
        if now > r.untilT then
            table.remove(W.replays, i)
        elseif (r.pos - c):Length() < 400 then
            return true
        end
    end
    return false
end

-- NoVR runs scripts/vscripts/useextra.lua on whatever the player presses E on or picks up; that's
-- where its story handling lives (put on the headset, take the gloves, pull levers...). The launcher
-- adds a line at its top that calls this, and the others run the same script on their copy.
function AMP_OnUseExtra(e)
    if not AMP or AMP.World ~= W or not active() or not e or not IsValidEntity(e) or ours(e) then return end
    local ref = refOf(e)
    local now = Time()
    W.useSeen[ref] = now
    if now < (W.useQuiet[ref] or 0) or partOfReplay(e, now) then return end   -- it's our replay running
    local class = e:GetClassname()
    if consumable(class) then return end
    if class == "prop_door_rotating_physics" or (e:GetModelName() or ""):find("doorhandle", 1, true) then return end
    if class == "prop_animinteractable" then
        -- NoVR animates it for as long as E is held; the others follow how far it gets (ai), and
        -- running NoVR's script on their copy would animate it a second time (or freeze them in place)
        animTouched(e, false)
        return
    end
    send("us", ref)
end

local function runUses(now)
    local i = 1
    while i <= #W.useQueue do
        local u = W.useQueue[i]
        if now >= u.due then
            table.remove(W.useQueue, i)
            if u.journal or now - (W.useSeen[u.ref] or -100) >= USE_SEEN then
                local e = resolve(u.ref)
                if e and not consumable(e:GetClassname()) and e:GetClassname() ~= "prop_animinteractable" then
                    W.useSeen[u.ref] = now
                    W.useQuiet[u.ref] = now + USE_SEEN
                    table.insert(W.replays, { pos = e:GetCenter(), untilT = now + 0.6 })
                    local p = Entities:GetLocalPlayer()
                    if A.isVR and (questItem(e) or e:GetClassname():sub(1, 16) == "item_hlvr_weapon") then
                        -- no wrist pockets (or NoVR's instant weapon pickup) in VR: put our copy right
                        -- in front of us to grab. Not one we hold or pocket, one already fitted into
                        -- something (a battery in its socket), or on a catch-up: the level we just loaded
                        -- already has every copy where the story left it.
                        -- Nor one we've had in hand already (second session: the host had carried and put down
                        -- their bug canister; the guest taking theirs pulled it up in front of the host, where it
                        -- hung and couldn't be grabbed). Never a health station canister: each world keeps its
                        -- own where the level put it, for its own player's station.
                        if not u.journal and not held(e) and not e:GetMoveParent()
                            and e:Attribute_GetIntValue("amp_had", 0) == 0
                            and e:GetClassname() ~= "item_hlvr_health_station_vial" then
                            local hmd = p:GetHMDAvatar()
                            local eye = hmd and hmd:GetCenter() or p:EyePosition()
                            local dir = (hmd or p):GetForwardVector()
                            dir = Vector(dir.x, dir.y, 0):Normalized()
                            e:SetAbsOrigin(eye + dir * 16 - Vector(0, 0, 16))
                            W.settle(e)
                            dbg("quest copy %s put in front of us", u.ref)
                        end
                    else
                        DoEntFireByInstanceHandle(e, "RunScriptFile", "useextra", 0, p, p)
                    end
                end
            end
        else
            i = i + 1
        end
    end
end

---------------------------------------------------------------------------------------------------
-- shots: the shooter sends where their bullet landed; we draw a tracer from their gun to there

local TRACERS = { [1] = "particles/tracer_fx/pistol_tracer.vpcf", [2] = "particles/tracer_fx/pistol_tracer.vpcf", [3] = "particles/tracer_fx/smg_tracer.vpcf" }
local IMPACT = "particles/impact_fx/impact_concrete.vpcf"

local function muzzleOf(from)
    local pp = A.puppets and A.puppets[from]
    if not pp then return nil end
    local gun = pp.weaponEnt
    if gun and IsValidEntity(gun) then
        local att = gun:ScriptLookupAttachment("muzzle")
        if att and att > 0 then return gun:GetAttachmentOrigin(att) end
        return gun:GetCenter()
    end
    if pp.alyx and IsValidEntity(pp.alyx) then return pp.alyx:GetCenter() + Vector(0, 0, 20) end
    return nil
end

local function shotFx(start, stop, hit, normal, weapon)
    local fx = ParticleManager:CreateParticle(TRACERS[weapon] or TRACERS[1], PATTACH_CUSTOMORIGIN, nil)
    ParticleManager:SetParticleControl(fx, 0, start)
    ParticleManager:SetParticleControl(fx, 1, stop)
    ParticleManager:ReleaseParticleIndex(fx)
    if hit then
        local imp = ParticleManager:CreateParticle(IMPACT, PATTACH_CUSTOMORIGIN, nil)
        ParticleManager:SetParticleControl(imp, 0, stop)
        ParticleManager:SetParticleControlForward(imp, 0, normal)
        ParticleManager:ReleaseParticleIndex(imp)
    end
end

local function onShot(from, weapon, pos, hit, normal)
    local start = muzzleOf(from)
    if not start then return end
    shotFx(start, pos, hit, normal, weapon)
    if weapon == 2 then
        -- shotgun: a few more pellets spread across the surface around the aim point
        local up = math.abs(normal.z) > 0.9 and Vector(1, 0, 0) or Vector(0, 0, 1)
        local t1 = normal:Cross(up):Normalized()
        local t2 = normal:Cross(t1):Normalized()
        local spread = math.min((pos - start):Length() * 0.05, 60)
        for _ = 1, 4 do
            shotFx(start, pos + t1 * RandomFloat(-spread, spread) + t2 * RandomFloat(-spread, spread), hit, normal, weapon)
        end
    end
end

---------------------------------------------------------------------------------------------------
-- fork: grenades. Supplies aren't synced (W.ownItem), so the others wouldn't see one thrown. They get a
-- stand-in: a model with no physics and no damage that follows ours, and the explosion's effect and sound
-- where ours goes off. What the real one does to enemies and breakables reaches them as it always did (nd,
-- kd, bk); nothing is hurt twice, and the other players aren't hurt by it at all.
--   gn  id kind x y z pitch yaw roll   our live grenade is here (streamed)
--   gx  id kind x y z                  it went off here
-- Only grenades we've had in hand: one a soldier throws is each world's own. It's live once the game says
-- it was armed (player_armed_grenade, which doesn't name it: the one nearest our hands). The files only show the
-- pin grenades sending that event, so a xen one also counts once thrown from a hand (not just dropped, and not
-- pulled over by the gloves).

HK.GRENADES = {
    { class = "item_hlvr_grenade_frag", model = "models/weapons/vr_grenade/vr_grenade_01.vmdl",
      glow = "particles/weapon_fx/vr_grenade_glow.vpcf", snd = "Grenade.Explode",
      boom = "particles/entity/env_explosion/explosion_grenade.vpcf" },
    { class = "item_hlvr_grenade_xen", model = "models/weapons/vr_xen_grenade/vr_xen_grenade.vmdl",
      glow = "particles/weapon_fx/vr_xen_grenade_glow.vpcf", snd = "XenGrenade.Explode",
      boom = "particles/entity/env_explosion/explosion_xen_grenade.vpcf" },
}
HK.THROW_SPEED = 150          -- away from our hands and faster sideways than this (units/s): thrown (a drop isn't)
HK.THROW_REACH = 40
HK.THROW_WINDOW = 0.5         -- ...and it was within reach of a hand this recently
HK.ARM_SWAP = 1               -- gone this soon after arming: not the fuse (the game may have swapped the entity)
HK.IDLE_CHECK = 0.1           -- one that isn't live is looked at this often
HK.THROWN_LIVE = 10           -- one thrown without the armed event counts as live this long
HK.GHOST_TIMEOUT = 2          -- a stand-in we hear nothing about goes
HK.GHOST_MAX = 6              -- stand-ins at once, per player
HK.FX_BURST, HK.FX_RATE = 6, 3 -- new stand-ins and explosions, per player: this many at once, then so many a second
W.grenades = {}               -- ours: entity -> { id, kind, pos, at, armed (when), thrown (when), handAt, pocket, sent, sentPos }
W.grenadeId = 0
W.ghosts = {}                 -- theirs: "player:id" -> { e, fx, snaps, last, from }
W.fxBudget = {}               -- player -> { left, at }

function HK.trackGrenade(e, armed)
    if not active() or not e or not IsValidEntity(e) then return end
    local rec = W.grenades[e]
    if not rec then
        local class = e:GetClassname()
        local kind
        for i, g in ipairs(HK.GRENADES) do if g.class == class then kind = i end end
        if not kind then return end
        W.grenadeId = W.grenadeId % 999 + 1
        rec = { id = W.grenadeId, kind = kind, pos = e:GetCenter(), at = Time() }
        W.grenades[e] = rec
    end
    rec.thrown = nil          -- (back in hand)
    if armed then rec.armed = Time() end
    return rec
end

function HK.sendGrenades(now, p)
    if next(W.grenades) == nil then return end
    local spots
    local function nearHand(at)
        if not spots then
            spots = {}
            local _, hands = vrHands(p)
            for _, hand in ipairs(hands) do table.insert(spots, hand:GetOrigin()) end
            if #spots == 0 then table.insert(spots, p:EyePosition()) end
        end
        for _, o in ipairs(spots) do if (at - o):Length() < HK.THROW_REACH then return true end end
        return false
    end
    for e, rec in pairs(W.grenades) do
        local live = rec.armed or rec.thrown
        if not IsValidEntity(e) then
            -- gone: it went off, unless it was never live (put away, say)
            if rec.armed and now - rec.armed < HK.ARM_SWAP then
                dbg("grenade %d gone %.2f s after arming: not counted as an explosion", rec.id, now - rec.armed)
            elseif live and not rec.pocket then
                send("gx", rec.id, rec.kind, f1(rec.pos.x), f1(rec.pos.y), f1(rec.pos.z))
            end
            W.grenades[e] = nil
        elseif live or now - rec.at >= HK.IDLE_CHECK then
            local c = e:GetCenter()
            local dt = now - rec.at
            -- (an armed one isn't put away: a pocket mark on it is a leftover, its removal event was missed)
            rec.pocket = pocketed(e) and not rec.armed
            if rec.pocket then
                rec.thrown = nil
            elseif rec.kind == 2 and not live and dt > 0 then
                if nearHand(c) then
                    rec.handAt = now
                elseif rec.handAt and now - rec.handAt < HK.THROW_WINDOW then
                    local v = c - rec.pos
                    if math.sqrt(v.x * v.x + v.y * v.y) / dt > HK.THROW_SPEED then rec.thrown = now end
                end
            end
            if dt > 0 then rec.pos, rec.at = c, now end
            if rec.thrown and now - rec.thrown > HK.THROWN_LIVE and not rec.armed then
                W.grenades[e] = nil      -- a dud: it's just lying there
            elseif (rec.armed or rec.thrown) and not rec.pocket then
                local since = now - (rec.sent or -100)
                local o = e:GetOrigin()
                if since >= 0.5 or (since >= (propTiming()) and (o - rec.sentPos):Length() > 0.5) then
                    local a = e:GetAngles()
                    send("gn", rec.id, rec.kind, f1(o.x), f1(o.y), f1(o.z), f1(a.x), f1(a.y), f1(a.z))
                    rec.sent, rec.sentPos = now, o
                end
            end
        end
    end
end

function HK.dropGhost(key)
    local g = W.ghosts[key]
    if not g then return end
    W.ghosts[key] = nil
    if g.fx then
        pcall(function()
            ParticleManager:DestroyParticle(g.fx, true)
            ParticleManager:ReleaseParticleIndex(g.fx)
        end)
    end
    if g.e and IsValidEntity(g.e) then g.e:Kill() end
end

-- what one player's grenades may cost us: their game (or a broken one) can't flood ours with effects
function HK.fxAllowed(from)
    local now = Time()
    local b = W.fxBudget[from]
    if not b then
        b = { left = HK.FX_BURST, at = now }
        W.fxBudget[from] = b
    end
    b.left = math.min(HK.FX_BURST, b.left + math.max(now - b.at, 0) * HK.FX_RATE)
    b.at = now
    if b.left < 1 then return false end
    b.left = b.left - 1
    return true
end

function HK.grenadeMoved(from, id, kind, pos, ang)
    local key = from .. ":" .. id
    local g = W.ghosts[key]
    if not g then
        local count = 0
        for _, o in pairs(W.ghosts) do if o.from == from then count = count + 1 end end
        if count >= HK.GHOST_MAX or not HK.fxAllowed(from) then return end
        local def = HK.GRENADES[kind]
        -- (named like the avatars' parts, so main.lua clears one left in a save, and nothing here syncs it)
        local e = SpawnEntityFromTableSynchronous("prop_dynamic_override", { targetname = "amp_pp", model = def.model,
            origin = string.format("%.2f %.2f %.2f", pos.x, pos.y, pos.z), solid = 0 })
        if not e then return end
        g = { e = e, snaps = {}, from = from }
        local ok, fx = pcall(function() return ParticleManager:CreateParticle(def.glow, PATTACH_ABSORIGIN_FOLLOW or 1, e) end)
        if ok then g.fx = fx end
        W.ghosts[key] = g
    end
    g.last = Time()
    table.insert(g.snaps, { t = Time(), pos = pos, ang = ang })
    if #g.snaps > 20 then table.remove(g.snaps, 1) end
end

function HK.grenadeGone(from, id, kind, pos)
    HK.dropGhost(from .. ":" .. id)
    if not HK.fxAllowed(from) then return end
    HK.boom(kind == HK.MINE_KIND and HK.MINE_FX or HK.GRENADES[kind], pos)
end

function HK.boom(def, pos)
    local fx = ParticleManager:CreateParticle(def.boom, PATTACH_CUSTOMORIGIN, nil)
    ParticleManager:SetParticleControl(fx, 0, pos)
    ParticleManager:ReleaseParticleIndex(fx)
    StartSoundEventFromPosition(def.snd, pos)
end

---------------------------------------------------------------------------------------------------
-- tripmines: disarming one or setting it off counts for everyone. Replaying the outputs alone left the other
-- player's mine armed on the wall: the game's own inputs take care of it instead.
--   io <mine> OnHackSuccess     disarmed: ours is too, and from here on each player has their own to take (the mines'
--                               movement isn't shared; PreventTripping until it's in our hand)
--   io <mine> OnExplode         went off on the wall: ours goes, with the effect but without the blast
--   io <mine> OnExplodeTaken    one they had taken went off: ours stays. gx (kind 3) says where, for the effect
-- What the level hangs on an explosion (a door blown open, soldiers coming) happens here too, once.
HK.MINE = "item_hlvr_weapon_tripmine"
HK.MINE_STATE = "amp_mine"    -- on the mine, saved with the game: 1 disarmed, 2 went off
HK.MINE_HACKED = { OnHackSuccess = true, OnPuzzleSuccess = true }
HK.MINE_PLUG = "_tripmine_hacking_plug$"     -- the hacking socket the game puts on a mine: "<n>_tripmine_hacking_plug"
HK.MINE_REACH = 48            -- the mine nearest the socket, or the hand that hacked it, within this
HK.MINE_SAME = 8              -- theirs and ours stand in the same spot (some are 24 apart)
HK.MINE_EVENT = 0.5           -- the game's "a mine was hacked" doesn't say which: wait this long for an output that does
-- (the trap room's mines: all they set off is the death of the player in there)
HK.MINE_QUIET = { ["270_trip_mine_item_1"] = true }
-- (what one sets off that mustn't happen again when our own goes off later: the hotel street's soldiers)
HK.MINE_ONCE = { a3_hotel_street = "167_18945_bridge_squad_relay_spawn" }
HK.MINE_TAKEN = 32            -- this far from where it was put, it's been taken (if the game didn't say so)
HK.MINE_ECHO = 1.5            -- our hook hears a replayed explosion too, within this
HK.MINE_FX = { snd = "Tripmine.Explode", boom = "particles/entity/env_explosion/explosion_tripmine.vpcf" }
HK.MINE_KIND = 3              -- in gx (1 and 2 are the grenades)
W.mineEcho = {}

-- (an armed one that moved is on something that moves: the zoo has two on a door)
function HK.mineOwn(e, state)
    return held(e) or e:Attribute_GetIntValue("amp_had", 0) == 1
        or state == 1 and (e:GetOrigin() - infoOf(e).pos):Length() > HK.MINE_TAKEN
end

-- which mine a socket is on: its name starts with the mine's number; else what it hangs on, else the nearest
function HK.socketMine(plug)
    local idx = tonumber(plug:GetName():match("(%d+)_tripmine"))
    for _, e in ipairs({ idx and EntIndexToHScript(idx) or false, plug:GetMoveParent() or false }) do
        if e and IsValidEntity(e) and e:GetClassname() == HK.MINE
            and (e:GetCenter() - plug:GetCenter()):Length() < HK.MINE_REACH then return e end
    end
    return HK.nearestMine(plug:GetCenter())
end

function HK.disarmMine(e)
    DoEntFireByInstanceHandle(e, "PreventTripping", "", 0, nil, nil)
    DoEntFireByInstanceHandle(e, "DeactivateMine", "", 0, nil, nil)
end

-- after a load: in case the game doesn't save that a mine was disarmed for us
function HK.minesLoaded()
    for _, e in ipairs(Entities:FindAllByClassname(HK.MINE)) do
        if e:Attribute_GetIntValue(HK.MINE_STATE, 0) == 1 and not HK.mineOwn(e, 1) then HK.disarmMine(e) end
    end
end

function HK.nearestMine(at)
    local best, bestD = nil, HK.MINE_REACH
    for _, e in ipairs(Entities:FindAllByClassname(HK.MINE)) do
        local d = (e:GetCenter() - at):Length()
        if d < bestD and e:Attribute_GetIntValue(HK.MINE_STATE, 0) == 0 then best, bestD = e, d end
    end
    return best
end

function HK.mineDone(e, state, output)
    if output == "OnHackSuccess" then W.mineAt = Time() end
    local was = e:Attribute_GetIntValue(HK.MINE_STATE, 0)
    if was >= state then return end       -- (told already, or it came from them)
    e:Attribute_SetIntValue(HK.MINE_STATE, state)
    if state == 2 and HK.mineOwn(e, was) then
        local at = e:GetCenter()
        W.grenadeId = W.grenadeId % 999 + 1
        send("gx", W.grenadeId, HK.MINE_KIND, f1(at.x), f1(at.y), f1(at.z))
        output = "OnExplodeTaken"
    end
    send("io", refOf(e), output)
end

-- an output of a mine or of the socket on it, here. True if it was about one.
function W.mineOutput(e, output)
    local class = e:GetClassname()
    if class == HK.MINE then
        if output == "OnExplode" then
            local echo = W.mineEcho[e]
            W.mineEcho[e] = nil
            if not echo or Time() > echo then HK.mineDone(e, 2, output) end
        elseif HK.MINE_HACKED[output] then HK.mineDone(e, 1, "OnHackSuccess") end
        return true
    end
    if class == "info_hlvr_holo_hacking_plug" and e:GetName():find(HK.MINE_PLUG) then
        local mine = HK.MINE_HACKED[output] and HK.socketMine(e)
        if mine then HK.mineDone(mine, 1, "OnHackSuccess") end
        return true
    end
    return false
end

-- the game's event tripmine_hacked (main.lua): in case neither the mine nor its socket said so
function W.MineHacked()
    if not active() or not A.core then return end
    A.core:SetThink(function()
        if Time() - (W.mineAt or -100) < HK.MINE_EVENT * 4 then return nil end
        local p = Entities:GetLocalPlayer()
        if not p then return nil end
        local _, hands = vrHands(p)
        local best, bestD
        for _, hand in ipairs(hands) do
            local e = HK.nearestMine(hand:GetOrigin())
            local d = e and (e:GetCenter() - hand:GetOrigin()):Length()
            if e and (not best or d < bestD) then best, bestD = e, d end
        end
        dbg("a mine was hacked, and no output said which: %s", best and refOf(best) or "none within reach")
        if best then HK.mineDone(best, 1, "OnHackSuccess") end
        return nil
    end, "amp_minehack", HK.MINE_EVENT)
end

-- another player's mine: ours too. True if it was about one.
function HK.mineHeard(e, ref, output, from)
    local class = e:GetClassname()
    if class == "info_hlvr_holo_hacking_plug" and e:GetName():find(HK.MINE_PLUG) then return true end
    if class ~= HK.MINE then return false end
    local boom = output == "OnExplode" or output == "OnExplodeTaken"
    if not boom and not HK.MINE_HACKED[output] then return true end
    local x, y, z = ref:match("@(%-?%d+),(%-?%d+),(%-?%d+)$")
    local at = x and Vector(tonumber(x), tonumber(y), tonumber(z))
    if not at or (infoOf(e).pos - at):Length() > HK.MINE_SAME then
        W.refCache[ref] = nil
        W.skip("in io", ref, output, "ours is gone; the nearest is another mine")
        return true
    end
    local state = e:Attribute_GetIntValue(HK.MINE_STATE, 0)
    if state == 2 then return true end
    local own = HK.mineOwn(e, state)
    if state == 0 and not own then
        e:Attribute_SetIntValue(HK.MINE_STATE, 1)
        HK.disarmMine(e)
    end
    if not boom then
        W.mineAt = Time()
        return true
    end
    if e:Attribute_GetIntValue("amp_mine_out", 0) == 0 and not HK.MINE_QUIET[HK.bare(e)] then
        e:Attribute_SetIntValue("amp_mine_out", 1)
        W.mineEcho[e] = Time() + HK.MINE_ECHO
        e:FireOutput("OnExplode", nil, e, nil, 0)
        local once = HK.MINE_ONCE[GetMapName()]
        for _, t in ipairs(once and HK.windMovers(once) or {}) do
            DoEntFireByInstanceHandle(t, "Disable", "", 0.2, nil, nil)
        end
    end
    if output == "OnExplode" then
        if not W.journal and HK.fxAllowed(from) then HK.boom(HK.MINE_FX, at) end
        if not own then
            e:Attribute_SetIntValue(HK.MINE_STATE, 2)
            DoEntFireByInstanceHandle(e, "Kill", "", 0.3, nil, nil)     -- (what it set off has run by then)
        end
    end
    return true
end

-- in our hand: it works like any other from here on
function HK.mineTaken(e)
    if e:GetClassname() == HK.MINE and e:Attribute_GetIntValue(HK.MINE_STATE, 0) == 1 then
        DoEntFireByInstanceHandle(e, "AllowTripping", "", 0, nil, nil)
    end
end

function HK.renderGrenades(now)
    local _, interp = propTiming()
    for key, g in pairs(W.ghosts) do
        if not IsValidEntity(g.e) or now - g.last > HK.GHOST_TIMEOUT then
            HK.dropGhost(key)
        else
            local pos, ang = W.sample(g.snaps, now - interp)
            g.e:SetAbsOrigin(pos)
            g.e:SetAngles(ang[1], ang[2], ang[3])
        end
    end
end

---------------------------------------------------------------------------------------------------
-- enemies: the host's game decides. Every game keeps its own copy of each enemy (so it moves, shoots,
-- talks and dies with the game's own animation and sound), but the copies follow the host's: where it
-- is, who it's after, how much health it has and when it dies.
--   host:    nh (health), np (position), ne (which player it's after: an id, or -1 for nobody)
--   clients: their copy is steered to the host's spot and set on the same player; damage they deal
--            goes to the host (nd) and counts as coming from their avatar

local function isNpc(e)
    return e.IsNPC and e:IsNPC() and not SKIP_NPCS[e:GetClassname()] and not ours(e)
end

local function npcRec(e)
    local rec = W.npcs[e]
    if not rec then
        rec = {}
        W.npcs[e] = rec
    end
    return rec
end

local function refreshNpcList()
    local list = {}
    local e = Entities:First()
    while e do
        if isNpc(e) then table.insert(list, e) end
        e = Entities:Next(e)
    end
    W.npcList = list
end

-- enemies spawned mid-game are stamped (named) where they appear, before they walk off: every game
-- then names them alike (a spawner's are named after the spawner, see stampSpawned). They also report when they find or lose an enemy (the host uses that).
local function stampNewNpcs()
    for _, class in ipairs(HOSTILE_NPCS) do
        for _, e in ipairs(Entities:FindAllByClassname(class)) do
            -- the check after it appears: a spawner's OnSpawnNPC (stampSpawned) arrives a frame after the
            -- enemy, and names it after the spawner
            if not W.info[e] and not ours(e) then
                if W.fresh[e] then infoOf(e) else W.fresh[e] = true end
            end
            if e:Attribute_GetIntValue("amp_ne", 0) == 0 then
                e:Attribute_SetIntValue("amp_ne", 1)
                e:RedirectOutput("OnFoundEnemy", "AMP_NpcFoundEnemy", e)
                e:RedirectOutput("OnLostEnemy", "AMP_NpcLostEnemy", e)
            end
        end
    end
end

-- every game's enemies also go after the other players' avatars: each avatar carries an invisible
-- npc_bullseye named amp_target_<id> (main.lua) and these always-on relationships cover enemies and
-- avatars that appear later too. (0.5.0/0.5.1 saves carry amp_rel ones aimed at the old single name.)
local function ensureRelationships()
    if Entities:FindByName(nil, "amp_rel2") then return end
    for _, old in ipairs(Entities:FindAllByName("amp_rel")) do old:Kill() end
    for _, class in ipairs(HOSTILE_NPCS) do
        local rel = SpawnEntityFromTableSynchronous("ai_relationship", {
            targetname = "amp_rel2", subject = class, target = TARGET_PREFIX .. "*", disposition = 1, rank = 0,
            StartActive = 1, Reciprocal = 0,
        })
        if rel then DoEntFireByInstanceHandle(rel, "ApplyRelationship", "", 0.1, nil, nil) end
    end
end

function AMP_NpcFoundEnemy(self)
    if AMP and AMP.World and AMP.World.NpcCombat and self and IsValidEntity(self) then AMP.World.NpcCombat(self, true) end
end

function AMP_NpcLostEnemy(self)
    if AMP and AMP.World and AMP.World.NpcCombat and self and IsValidEntity(self) then AMP.World.NpcCombat(self, false) end
end

-- an avatar's bullseye was hit: whatever hit it is after that player
function AMP_AvatarHit(self, args)
    if AMP and AMP.World and AMP.World.AvatarHit and self and IsValidEntity(self) then
        AMP.World.AvatarHit(self, args and args.activator)
    end
end

function W.IsHostile(e) return HOSTILE_SET[e:GetClassname()] == true end

function W.NpcCombat(e, on)
    npcRec(e).combat = on
end

function W.AvatarHit(bullseye, attacker)
    if not attacker or not IsValidEntity(attacker) or not isNpc(attacker) then return end
    local id = tonumber((bullseye:GetName() or ""):match("_(%d+)$") or "")
    if not id then return end
    local rec = npcRec(attacker)
    rec.hitBy, rec.hitAt = id, Time()
end

-- Which player the host's enemy is after. What it last hit tells for sure; otherwise, once it's in a
-- fight, it's the player it faces (soldiers aim at their enemy, zombies and headcrabs face where they go).
local function npcTarget(e, rec, now)
    if rec.hitBy and now - (rec.hitAt or -100) < NPC_HIT_MEMORY then return rec.hitBy end
    if not rec.combat then return -1 end
    local fwd = e:GetForwardVector()
    local fl = math.max(math.sqrt(fwd.x * fwd.x + fwd.y * fwd.y), 0.001)
    local eye = e:EyePosition()
    local best, bestScore = nil, nil
    local function consider(id, pos)
        local d = pos - eye
        local flat = math.sqrt(d.x * d.x + d.y * d.y)
        if flat < 1 or flat > 3000 then return end
        local facing = (fwd.x * d.x + fwd.y * d.y) / (flat * fl)
        if facing < 0.7 then return end   -- more than ~45 degrees off
        local score = (1 - facing) * 4 + flat / 1500
        if not bestScore or score < bestScore then best, bestScore = id, score end
    end
    local p = Entities:GetLocalPlayer()
    if p and p:GetHealth() > 0 then consider(myId(), p:EyePosition()) end
    for id, pp in pairs(A.puppets or {}) do
        if pp.target and IsValidEntity(pp.target) then consider(id, pp.target:GetOrigin()) end
    end
    if best then return best end
    return rec.target or -1   -- turning between targets: keep the last one
end

local function hostSendNpcs(now)
    for _, e in ipairs(W.npcList) do
        if IsValidEntity(e) and e:IsAlive() then
            local rec = npcRec(e)
            local ref = refOf(e)
            local hp = e:GetHealth()
            if hp ~= rec.hp then
                send("nh", ref, hp)
                rec.hp = hp
            end
            if not STATIC_NPCS[e:GetClassname()] then
                local o = e:GetOrigin()
                local yaw = e:GetAngles().y
                if not rec.pos or (o - rec.pos):Length() > NPC_POS_STEP or math.abs(angDiff(yaw, rec.yaw or yaw)) > NPC_YAW_STEP
                    or (now - (rec.posAt or 0) > 2 and (o - rec.pos):Length() > 4) then
                    send("np", ref, f1(o.x), f1(o.y), f1(o.z), f1(yaw))
                    rec.pos, rec.yaw, rec.posAt = o, yaw, now
                end
            end
            if HOSTILE_SET[e:GetClassname()] then
                local t = npcTarget(e, rec, now)
                -- repeated now and then while it's after someone (a client may have just met it)
                if t ~= rec.target or (t ~= -1 and now - (rec.targetAt or -100) > NPC_TARGET_RESEND) then
                    send("ne", ref, t)
                    rec.target, rec.targetAt = t, now
                end
            end
        end
    end
end

-- clients: notice health lost in our world and report it so the host's enemy takes it too
local function clientCheckDamage(p)
    local here = p:GetOrigin()
    for _, e in ipairs(W.npcList) do
        if IsValidEntity(e) and isNpc(e) and (e:GetOrigin() - here):Length() < 2500 then
            local rec = npcRec(e)
            local hp = e:GetHealth()
            if rec.lastHp and hp < rec.lastHp and hp ~= rec.expectHp then
                local o = e:GetOrigin()
                send("nd", W.npcClaim[e] or refOf(e), rec.lastHp - hp, f1(o.x), f1(o.y), f1(o.z))
            end
            rec.lastHp = hp
        end
    end
end

-- The enemy another game means. Normally its ref finds it; enemies that spawned while moving can be
-- stamped a little apart in each game, so failing that take the nearest one of the same kind (hash)
-- around where the sender says it is that isn't already matched to something else.
local function npcByRef(ref, near)
    local e = resolve(ref, NPC_TOLERANCE)
    if e and isNpc(e) then
        local claim = W.npcClaim[e]
        if claim and claim ~= ref and refOf(e) == ref then
            -- it was paired with another of the host's enemies as a guess, but it's this one exactly
            if W.refCache[claim] == e then W.refCache[claim] = nil end
            claim = nil
        end
        if claim == nil or claim == ref then
            W.npcClaim[e] = ref
            return e
        end
    end
    if not near then return nil end
    local hs = ref:match("^(%x+)[#@]")
    local h = hs and tonumber(hs, 16)
    if not h then return nil end
    local best, bestD = nil, NPC_MATCH
    for _, c in ipairs(W.byHash[h] or {}) do
        if IsValidEntity(c) and isNpc(c) and c:IsAlive() and (W.npcClaim[c] == nil or W.npcClaim[c] == ref) then
            local d = (c:GetOrigin() - near):Length()
            if d < bestD then best, bestD = c, d end
        end
    end
    if best then
        W.npcClaim[best] = ref
        W.refCache[ref] = best
    end
    return best
end

local function onNpcHealth(ref, hp)
    local e = npcByRef(ref)
    if not e then return end
    local rec = npcRec(e)
    if hp < e:GetHealth() then
        rec.expectHp = hp
        rec.lastHp = hp
        DoEntFireByInstanceHandle(e, "SetHealth", tostring(hp), 0, nil, nil)
    end
end

-- The host's enemy `ref` is at `pos`, but the one we matched to it is far from there while another of
-- its kind is right there: two that spawned together got swapped. Swap them back.
local function rebind(ref, e, pos)
    if (e:GetOrigin() - pos):Length() < NPC_REBIND then return e end
    local h = infoOf(e).h
    local best, bestD = nil, NPC_REBIND_NEAR
    for _, c in ipairs(W.byHash[h] or {}) do
        if c ~= e and IsValidEntity(c) and isNpc(c) and c:IsAlive() then
            local d = (c:GetOrigin() - pos):Length()
            -- (one that's matched to another enemy only if that one is far from it too)
            local theirs = W.npcClaim[c]
            local free = not theirs or (W.hostPos[theirs] and (c:GetOrigin() - W.hostPos[theirs]):Length() > NPC_REBIND)
            if d < bestD and free then best, bestD = c, d end
        end
    end
    if not best then return e end
    local other = W.npcClaim[best]
    W.npcClaim[e] = other
    if other then W.refCache[other] = e end
    W.npcClaim[best] = ref
    W.refCache[ref] = best
    return best
end

local function onNpcPos(ref, pos, yaw)
    local e = npcByRef(ref, pos)
    if not e or STATIC_NPCS[e:GetClassname()] then return end
    W.hostPos[ref] = pos
    e = rebind(ref, e, pos)
    local rec = npcRec(e)
    -- only while the host's copy is in a fight: before that both copies run the same scripts (a zombie
    -- breaking through a wall, a scripted walk), and being moved would break them out of it
    if not rec.target or rec.target == -1 then return end
    local d = (e:GetOrigin() - pos):Length()
    if d > NPC_TELEPORT then
        e:SetAbsOrigin(pos)
        if yaw then e:SetAngles(0, yaw, 0) end
        rec.steerTo = nil
    elseif d > NPC_STEER then
        -- walk it there (it keeps fighting on the way); don't nag it with the same goal every update
        local now = Time()
        if not rec.steerTo or (rec.steerTo - pos):Length() > 40 or now - (rec.steerAt or -100) > NPC_STEER_EVERY then
            rec.steerTo, rec.steerAt = pos, now
            pcall(function() e:NpcForceGoPosition(pos, true, 24) end)
        end
    end
end

local function relate(e, who, how)
    DoEntFireByInstanceHandle(e, "SetRelationship", who .. " " .. how, 0, nil, nil)
end

-- the host's copy is after player `target` (-1: nobody): set ours on the same one
local function onNpcEnemy(ref, target)
    local e = npcByRef(ref)
    if not e or not e:IsAlive() or not HOSTILE_SET[e:GetClassname()] then return end
    local rec = npcRec(e)
    local me = myId()
    local pp = target ~= me and A.puppets and A.puppets[target]
    local avatar = pp and pp.target and IsValidEntity(pp.target) and pp.target or nil
    -- relationships hold the entities they were given, so set them again when that avatar was respawned
    if rec.target == target and rec.targetEnt == avatar then return end
    -- drop the one it was after, or it keeps shooting at it for a few seconds before switching
    if rec.target and rec.target ~= target then
        local old = rec.target == me and "!player" or (rec.targetEnt and IsValidEntity(rec.targetEnt) and rec.targetEnt:GetName())
        if old then DoEntFireByInstanceHandle(e, "ForgetEntity", old, 0, nil, nil) end
    end
    rec.target, rec.targetEnt = target, avatar
    -- every avatar by its own name: the SetRelationship input takes no wildcards
    for id, other in pairs(A.puppets or {}) do
        if other.target and IsValidEntity(other.target) then
            local how = (target == -1 and "D_HT 0") or (id == target and "D_HT 99") or "D_NU 99"
            relate(e, other.target:GetName(), how)
        end
    end
    if target == -1 then
        relate(e, "player", "D_HT 0")
    elseif target == me then
        relate(e, "player", "D_HT 99")
        DoEntFireByInstanceHandle(e, "UpdateEnemyMemory", "!player", 0, nil, nil)
    elseif avatar then
        relate(e, "player", "D_NU 99")
        DoEntFireByInstanceHandle(e, "UpdateEnemyMemory", avatar:GetName(), 0, nil, nil)
    end
end

-- a client hurt this enemy in their game: the host's copy takes it, from that player's avatar
local function onNpcDamage(from, ref, dmg, near)
    if not isHost() or not dmg or dmg <= 0 then return end
    dmg = math.min(dmg, 400)    -- (what one shot can do; the launcher drops anything bigger)
    local e = npcByRef(ref, near)
    if not e or not e:IsAlive() then return end
    local pp = A.puppets and A.puppets[from]
    local attacker = pp and pp.target and IsValidEntity(pp.target) and pp.target or Entities:GetLocalPlayer()
    local info = CreateDamageInfo(attacker, attacker, Vector(0, 0, 0), e:GetCenter(), dmg, 2)
    e:TakeDamage(info)
    DestroyDamageInfo(info)
end

-- ---------------------------------------------------------------- audits and automatic resync
-- Every few seconds the host lists the enemies alive in its world, and where. Each client pairs them with
-- its own: by name first, then the nearest of the kind around the host's spot, then (for ones that stay
-- unpaired) any of the kind, brought to the host's spot. What's left over of ours is a ghost - the host
-- killed it, or never had it - and goes. When the host keeps listing enemies we have nothing for, our
-- world fell behind the host's: we ask for it again (the launcher loads it).

local function needResync(why)
    local now = Time()
    if isHost() or now - W.lastResync < RESYNC_GAP then return end
    W.lastResync = now
    A.Emit("resync", why)
end

local function kindOf(ref)
    local hs = ref:match("^(%x+)[#@]")
    if hs then return tonumber(hs, 16) end
    local e = resolve(ref)
    return e and infoOf(e).h
end

-- host: the enemies alive in its world, in parts that fit a message
local function hostSendAudit()
    if W.passes < 1 then return end      -- (the list of them isn't complete yet)
    W.auditSeq = W.auditSeq % 999 + 1
    local entries = {}
    for _, e in ipairs(W.npcList) do
        if IsValidEntity(e) and e:IsAlive() and HOSTILE_SET[e:GetClassname()] then
            local o = e:GetOrigin()
            -- ("|", not ":" - the console splits arguments at colons)
            table.insert(entries, string.format("%s|%d,%d,%d", refOf(e), math.floor(o.x + 0.5), math.floor(o.y + 0.5), math.floor(o.z + 0.5)))
        end
    end
    local parts, part = {}, {}
    local len = 0
    for _, en in ipairs(entries) do
        if len + #en + 1 > 440 then
            table.insert(parts, part)
            part, len = {}, 0
        end
        table.insert(part, en)
        len = len + #en + 1
    end
    table.insert(parts, part)
    if #parts > 20 then return end
    for i, pt in ipairs(parts) do
        send("na", W.auditSeq, i, #parts, #pt > 0 and table.concat(pt, " ") or "-")
    end
    -- and where a few of the objects that were moved rest, round robin
    local refs = {}
    for ref, e in pairs(W.moved) do
        if IsValidEntity(e) then table.insert(refs, ref) else W.moved[ref] = nil end
    end
    table.sort(refs)
    for _ = 1, math.min(AUDIT_PROPS, #refs) do
        W.auditPropCursor = W.auditPropCursor % #refs + 1
        local ref = refs[W.auditPropCursor]
        local e = W.moved[ref]
        local st = W.props[e]
        -- (not ones that fell out of the level: nothing to put right there)
        if not (st and (st.owner or st.remote)) and not held(e) and e:GetOrigin().z > -15000 then
            -- (what another player put down rests where they left it, not where our copy of it came to lie)
            local at = W.restAt[e]
            if not at then
                local o, a = e:GetOrigin(), e:GetAngles()
                at = { o.x, o.y, o.z, a.x, a.y, a.z }
            else
                W.onPropAudit(ref, Vector(at[1], at[2], at[3]), at[4], at[5], at[6])
            end
            send("pa", ref, f1(at[1]), f1(at[2]), f1(at[3]), f1(at[4]), f1(at[5]), f1(at[6]))
        end
    end
end

local function killGhost(e)
    W.suppressKill[e] = true
    npcRec(e).expectHp = 0      -- (not damage we dealt: nothing to tell the host)
    DoEntFireByInstanceHandle(e, "SetHealth", "0", 0, nil, nil)
    if A.core then A.core:SetThink(function()
        if IsValidEntity(e) and e:GetHealth() > 0 then e:Kill() end
        return nil
    end, "amp_ghost_" .. e:GetEntityIndex(), 1.0) end
end

-- client: a whole audit arrived
local function onAudit(entries)
    if W.passes < 1 then return end
    local now = Time()
    local mine = {}                        -- our living enemies, by kind
    for _, e in ipairs(W.npcList) do
        if IsValidEntity(e) and e:IsAlive() and HOSTILE_SET[e:GetClassname()] then
            local h = infoOf(e).h
            mine[h] = mine[h] or {}
            table.insert(mine[h], e)
        end
    end
    local byName = {}                      -- a name says nothing about the kind: ours of that name do
    for h, list in pairs(mine) do
        for _, e in ipairs(list) do
            local name = infoOf(e).ref:match("^(=[^@]+)@")
            if name then byName[name] = h end
        end
    end
    local taken = {}                       -- ours -> the host's entry it's paired with now
    local function take(en, e)
        taken[e] = en
        en.e = e
    end
    -- 1. by name (or the pairing we already had)
    for _, en in ipairs(entries) do
        en.h = kindOf(en.ref) or byName[en.ref:match("^(=[^@]+)@") or ""]
        W.hostPos[en.ref] = en.pos
        local e = resolve(en.ref, NPC_TOLERANCE)
        if e and IsValidEntity(e) and e:IsAlive() and isNpc(e) and not taken[e] then take(en, e) end
    end
    -- 2. the nearest unpaired one of its kind around the host's spot; a pair far apart while one of the
    --    kind is right at the host's spot: swapped, so take that one instead
    for _, en in ipairs(entries) do
        if en.h then
            local far = en.e and (en.e:GetOrigin() - en.pos):Length() > NPC_REBIND
            if not en.e or far then
                local best, bestD = nil, en.e and NPC_REBIND_NEAR or NPC_MATCH
                for _, c in ipairs(mine[en.h] or {}) do
                    local d = (c:GetOrigin() - en.pos):Length()
                    local other = taken[c]
                    local free = not other or (other ~= en and (c:GetOrigin() - other.pos):Length() > NPC_REBIND)
                    if d < bestD and free then best, bestD = c, d end
                end
                if best then
                    local other = taken[best]
                    if en.e then
                        -- swap: ours that was paired with this entry goes to the one `best` was paired with
                        taken[en.e] = other
                        if other then other.e = en.e end
                    elseif other then
                        other.e = nil
                    end
                    take(en, best)
                end
            end
        end
    end
    -- 3. still unpaired, two audits running: any left over of the kind, wherever it is, brought over
    local au = W.audit
    au.unpaired = au.unpaired or {}
    local unpaired = {}
    for _, en in ipairs(entries) do
        -- (kind unknown: one with a name that we have nothing of. It counts as missing all the same)
        if not en.e then
            unpaired[en.ref] = (au.unpaired[en.ref] or 0) + 1
            if unpaired[en.ref] >= 2 then
                local best, bestD = nil, math.huge
                for _, c in ipairs(en.h and mine[en.h] or {}) do
                    if not taken[c] and (au.misses[c] or 0) >= 1 then
                        local d = (c:GetOrigin() - en.pos):Length()
                        if d < bestD then best, bestD = c, d end
                    end
                end
                if best then
                    take(en, best)
                    unpaired[en.ref] = nil
                    if bestD > NPC_TELEPORT then best:SetAbsOrigin(en.pos) end
                end
            end
        end
    end
    au.unpaired = unpaired
    -- the pairs stand until the next audit
    for _, list in pairs(mine) do
        for _, e in ipairs(list) do
            local en = taken[e]
            W.npcClaim[e] = en and en.ref or nil
            if en then W.refCache[en.ref] = e end
        end
    end
    -- 4. ours that are left over: ghosts. (Not when none of the host's enemies are ours at all: that's
    --    another world, not a few ghosts - the resync below handles that.)
    local paired = false
    for _ in pairs(taken) do paired = true break end
    local trusted = paired or #entries == 0
    -- (a trigger we walked into may have started an ambush that the host's copy of the level holds back until
    -- they get there: our enemies aren't ghosts until that's had time to settle - review HIGH-3)
    if now - (W.ownTgAt or -1000) < HK.AMBUSH_SETTLE then trusted = false end
    local misses = au.misses
    local removed = 0
    for _, list in pairs(mine) do
        for _, e in ipairs(list) do
            if taken[e] then
                misses[e] = nil
                npcRec(e).leftSince = nil
            elseif trusted then
                local rec = npcRec(e)
                rec.leftSince = rec.leftSince or now
                misses[e] = (misses[e] or 0) + 1
                if misses[e] >= GHOST_AUDITS and now - rec.leftSince > GHOST_AGE and removed < GHOSTS_PER_AUDIT then
                    misses[e] = nil
                    removed = removed + 1
                    killGhost(e)
                end
            end
        end
    end
    -- 5. the host's that we keep having nothing for (the same ones, audit after audit): we're behind
    local behind = 0
    for _, count in pairs(unpaired) do
        if count >= BEHIND_AUDITS then behind = behind + 1 end
    end
    -- (nor are we behind while a trigger the host set off waits for us, or just fired here: its enemies
    -- come when we get there, not by loading the host's world mid-fight)
    local waiting = next(W.pendingTg) ~= nil or now - (W.tgFiredAt or -1000) < HK.AMBUSH_CATCHUP
    if behind >= BEHIND_ENEMIES and waiting then
        dbg("audit: %d of the host's enemies aren't here yet, but a trigger is waiting for us", behind)
    elseif behind >= BEHIND_ENEMIES then
        au.unpaired = {}
        needResync("enemies")
    end
end

local function onAuditPart(seq, part, parts, a)
    local au = W.audit
    if au.seq ~= seq then
        au.seq = seq
        au.parts = {}
    end
    local entries = {}
    for i = 4, #a do
        local ref, x, y, z = a[i]:match("^(.+)|(%-?%d+),(%-?%d+),(%-?%d+)$")
        if ref then
            table.insert(entries, { ref = ref, pos = Vector(tonumber(x), tonumber(y), tonumber(z)) })
        elseif a[i] ~= "-" then
            -- something we can't read: this audit can't be trusted (it would make everything look like a ghost)
            au.seq = nil
            au.parts = {}
            return
        end
    end
    au.parts[part] = entries
    for i = 1, parts do if not au.parts[i] then return end end
    local all = {}
    for i = 1, parts do for _, en in ipairs(au.parts[i]) do table.insert(all, en) end end
    au.parts = {}
    onAudit(all)
end

-- client: where the host's copy of a moved object rests; ours goes there if it drifted (unless we moved
-- it a moment ago: the host may not have heard yet)
local function onPropAudit(ref, pos, ax, ay, az)
    local e = resolve(ref)
    if not e or not propClass(e) or held(e) or W.panelIsOpen(e) then return end
    local st = W.props[e]
    if st and (st.owner or st.remote or Time() < (st.quietUntil or 0) + 3) then return end
    local a = e:GetAngles()
    if (e:GetOrigin() - pos):Length() < 12 and math.abs(angDiff(a.x, ax)) < 15 and math.abs(angDiff(a.y, ay)) < 15
        and math.abs(angDiff(a.z, az)) < 15 then
        if W.auditTries then W.auditTries[e] = nil end   -- (it stayed put: only tries in a row count)
        return
    end
    -- Once put right, it's woken and falls onto whatever is under it here. If what it rests on over there
    -- isn't here, it ends up somewhere else again and the next audit would lift it back up: it would keep
    -- popping up and dropping. A few tries, then it's left where physics puts it.
    W.auditTries = W.auditTries or setmetatable({}, { __mode = "k" })
    local tries = (W.auditTries[e] or 0) + 1
    W.auditTries[e] = tries
    local was = e:GetOrigin()
    if tries > 3 then
        if tries == 4 then dbg("audit: %s keeps ending up elsewhere here: left where it is", ref) end
        return
    end
    dbg("audit: %s %s '%s' was at %.0f,%.0f,%.0f, put at %.0f,%.0f,%.0f", ref, e:GetClassname(), e:GetName(),
        was.x, was.y, was.z, pos.x, pos.y, pos.z)
    e:SetAbsOrigin(pos)
    e:SetAngles(ax, ay, az)
    W.settle(e)
    propState(e).quietUntil = Time() + SETTLE_TIME
    W.seen[e] = pose(e)
end

W.onPropAudit = onPropAudit         -- (the host's own copy, for the audit above)

local function onKilled(ref, near)
    local e = npcByRef(ref, near)
    if not e then return end
    W.suppressKill[e] = true
    npcRec(e).expectHp = 0      -- (not damage we dealt: nothing to tell the host)
    if W.journal then
        -- catch-up after loading the level: it died long ago over there. Right after a load an enemy can still
        -- be setting itself up (no health yet, so SetHealth 0 does nothing): remove it outright
        e:Kill()
        return
    end
    if e:GetHealth() <= 0 then return end
    -- (it may be holding a player: let go first, so nobody is left hanging)
    if e:GetClassname() == "npc_barnacle" then DoEntFireByInstanceHandle(e, "LetGo", "", 0, nil, nil) end
    DoEntFireByInstanceHandle(e, "SetHealth", "0", 0, nil, nil)
    -- some enemies ignore SetHealth 0 (scripted states); remove those
    if A.core then A.core:SetThink(function()
        if IsValidEntity(e) and (e:GetHealth() > 0 or e:IsAlive()) then e:Kill() end
        return nil
    end, "amp_kill_" .. ref, 1.0) end
end

---------------------------------------------------------------------------------------------------
-- entry points used by main.lua

function W.Start()
    stampAll()
    hookAll()
    refreshNpcList()
    HK.collectMarked()
    HK.minesLoaded()
    local props = {}
    for class in pairs(PROP_CLASSES) do
        for _, e in ipairs(Entities:FindAllByClassname(class)) do table.insert(props, e) end
    end
    W.propList = props
    W.passes = 0
    W.nextStamp = Time() + STAMP_SCAN
    W.nextHook = Time() + 5
end

-- the waiting catch-up entries, in order: each once its entity is there (or it waited long enough - then it
-- goes ahead anyway, and the usual fallbacks get their chance)
local function replayWaiting(now)
    while #W.journalWait > 0 do
        local j = W.journalWait[1]
        if j.args[1] and not resolve(j.args[1], NPC_TOLERANCE) and now < j.giveUp then return end
        table.remove(W.journalWait, 1)
        W.journal = true
        local ok, err = pcall(W.Receive, j.from, j.kind, j.args)
        W.journal = false
        if not ok then A.Emit("err", "journal", tostring(err)) end
    end
end

-- The heavy periodic jobs (each goes through whole entity lists) all start at load and have periods that
-- are multiples of each other, so they'd keep landing in the same frame: a VR frame has ~11 ms. At most
-- one of them runs per frame; one that's due while another ran waits for the next frame.
local function heavyDue(now, key, period)
    if W.heavyRan or now < (W[key] or 0) then return false end
    W[key] = now + period
    W.heavyRan = true
    return true
end

function W.Tick(now, p)
    if not active() or not p then return end
    W.heavyRan = false
    walk(p)
    if #W.journalWait > 0 and now >= (W.nextJournalTry or 0) then
        W.nextJournalTry = now + 0.5
        replayWaiting(now)
    end
    if heavyDue(now, "nextStamp", STAMP_SCAN) then ensureRelationships() end
    if heavyDue(now, "nextNpcStamp", NPC_STAMP_SCAN) then stampNewNpcs() end
    if now >= W.nextScan then
        W.nextScan = now + PROP_CHECK
        scanProps(now, p)
    end
    sendOwned(now)
    W.tickPanels(now)
    renderRemote(now)
    HK.sendGrenades(now, p)
    HK.renderGrenades(now)
    HK.tickLifts(now, p)
    HK.tickBarnacle()
    sendAnims(now)
    renderAnims(now)
    runUses(now)
    if heavyDue(now, "nextItems", 0.25) then
        scanItems(now, p)
        checkPendingTriggers(p)
    end
    if heavyDue(now, "nextHeldSweep", 1) then HK.sweepMarked(p) end
    if heavyDue(now, "nextHook", 5) then
        hookSpawners()
        hookTriggers()
        HK.stations()
    else
        hookSome()   -- (one class a frame: light)
        HK.grabs(now)
    end
    if isHost() then
        if heavyDue(now, "nextNpcSend", 0.25) then hostSendNpcs(now) end
        if heavyDue(now, "nextAudit", AUDIT_EVERY) then hostSendAudit() end
    elseif now >= W.nextNpcCheck then
        W.nextNpcCheck = now + 0.1
        clientCheckDamage(p)
    end
end

function W.Receive(from, kind, a)
    if kind == "J" then
        local rest = {}
        for i = 2, #a do rest[i - 1] = a[i] end
        -- what the others did before we loaded. Its entity may not exist yet (some are spawned a moment
        -- after the level starts): then it waits, and so does everything after it, to keep the order
        if #W.journalWait > 0 or (rest[1] and not resolve(rest[1], NPC_TOLERANCE)) then
            table.insert(W.journalWait, { from = from, kind = a[1], args = rest, giveUp = Time() + JOURNAL_WAIT })
            return
        end
        W.journal = true
        local ok, err = pcall(W.Receive, from, a[1], rest)
        W.journal = false
        if not ok then error(err) end
        return
    end
    local n = function(i) return tonumber(a[i]) end
    if kind == "sh" then
        local weapon, x, y, z, hit, nx, ny, nz = n(1), n(2), n(3), n(4), n(5), n(6), n(7), n(8)
        if nz then onShot(from, weapon, Vector(x, y, z), hit == 1, Vector(nx, ny, nz)) end
        return
    end
    if kind == "gu" then
        if A.OnGunUpgrades then A.OnGunUpgrades(from, a) end
        return
    end
    if kind == "gn" or kind == "gx" then
        if debugging() and W.logStream("in", kind, tostring(from) .. ":" .. tostring(a[1])) then
            dbg("in %d %s %s", from, kind, table.concat(a, " "))
        end
        local id, what, x, y, z = n(1), n(2), n(3), n(4), n(5)
        if z and (HK.GRENADES[what] or kind == "gx" and what == HK.MINE_KIND) and not W.journal then
            local ang = n(8) and { n(6), n(7), n(8) } or nil
            if kind == "gx" then HK.grenadeGone(from, id, what, Vector(x, y, z))
            elseif ang then HK.grenadeMoved(from, id, what, Vector(x, y, z), ang) end
        end
        return
    end
    local ref = a[1]
    if not ref then return end
    if debugging() and kind ~= "na" and W.logStream("in", kind, ref) then
        -- (look it up without leaving a cached match behind: the log mustn't change what happens)
        local cached = W.refCache[ref]
        local e = W.resolveHash(ref, NPC_TOLERANCE)   -- (not resolve: that stamps what it doesn't know)
        W.refCache[ref] = cached
        local p = Entities:GetLocalPlayer()
        local what = "MISSING"
        if e then
            what = string.format("%s '%s' %s at %.0f%s", e:GetClassname(), e:GetName(),
                held(e) and "HELD" or "free", p and (e:GetCenter() - p:GetOrigin()):Length() or -1,
                e:GetMoveParent() and " parented" or "")
        end
        dbg("in %d%s %s %s -> %s", from, W.journal and " J" or "", kind, table.concat(a, " "), what)
    end
    -- enemy health / position / target are the host's to say (the host is player 1; the launcher checks
    -- this too)
    if (kind == "nh" or kind == "np" or kind == "ne" or kind == "na" or kind == "pa") and (isHost() or from ~= 1) then return end
    if kind == "na" then
        local seq, part, parts = n(1), n(2), n(3)
        if seq and part and parts and part >= 1 and part <= parts and parts <= 20 then onAuditPart(seq, part, parts, a) end
        return
    end
    if kind == "p" or kind == "pr" then
        local x, y, z, ax, ay, az = n(2), n(3), n(4), n(5), n(6), n(7)
        if az then onPropMsg(from, ref, kind == "pr", x, y, z, ax, ay, az) end
    elseif kind == "pg" then
        local e = resolve(ref)
        local class = e and e:GetClassname() or ""
        if class:sub(1, 5) == "item_" and not personalItem(class) and not W.ownItem(class) and not held(e)
            and (not questItem(e) or HK.batteryUsed(e, from)) then
            W.suppressItem[ref] = true
            -- (our own name for it can differ from theirs: what we'd send when it goes)
            if W.items[e] then W.suppressItem[W.items[e].ref] = true end
            W.props[e] = nil
            if class:sub(1, 15) == "item_item_crate" then
                -- smashed over there: break ours too, so it drops our supplies instead of just vanishing
                -- (a bk may have come just before, with the break still on its way)
                if not W.suppressBreak[e] then
                    W.suppressBreak[e] = true
                    DoEntFireByInstanceHandle(e, "Break", "", 0, nil, nil)
                end
            else
                e:Kill()
            end
        end
    elseif kind == "bk" then
        local e = resolve(ref)
        if e and not W.ownItem(e:GetClassname()) and not W.suppressBreak[e] then
            W.suppressBreak[e] = true
            if W.items[e] then W.suppressItem[W.items[e].ref] = true end   -- (a crate: not one we took)
            DoEntFireByInstanceHandle(e, "Break", "", 0, nil, nil)
        end
    elseif kind == "lp" then
        if n(5) then HK.liftHeard(from, ref, n(2), Vector(n(3), n(4), n(5))) end
    elseif kind == "bg" then
        if n(2) then HK.barnacleHeard(from, ref, n(2) == 1) end
    elseif kind == "kd" then
        onKilled(ref, n(4) and Vector(n(2), n(3), n(4)) or nil)
    elseif kind == "tg" then
        onTrigger(ref, from, a[2])
    elseif kind == "io" then
        if a[2] then onOutput(ref, a[2], from) end
    elseif kind == "ai" then
        if n(2) then onAnimMsg(from, ref, n(2), n(3)) end
    elseif kind == "us" then
        if W.journal then
            -- one after another, the way they happened
            W.lastJournalUse = math.max(Time() + USE_DELAY, W.lastJournalUse + 0.35)
            table.insert(W.useQueue, { ref = ref, due = W.lastJournalUse, journal = true })
        else
            table.insert(W.useQueue, { ref = ref, due = Time() + USE_DELAY })
        end
    elseif kind == "nh" then
        if n(2) and not isHost() then onNpcHealth(ref, n(2)) end
    elseif kind == "np" then
        if n(4) and not isHost() then onNpcPos(ref, Vector(n(2), n(3), n(4)), n(5)) end
    elseif kind == "nd" then
        if n(2) then onNpcDamage(from, ref, n(2), n(5) and Vector(n(3), n(4), n(5)) or nil) end
    elseif kind == "ne" then
        if n(2) and not isHost() then onNpcEnemy(ref, n(2)) end
    elseif kind == "pa" then
        if n(7) then onPropAudit(ref, Vector(n(2), n(3), n(4)), n(5), n(6), n(7)) end
    end
end

-- brought to the others: the lifts they took without us go now
function HK.sendLifts(why)
    local waits = W.liftWaits
    W.liftWaits = {}
    for _, wait in pairs(waits) do
        dbg("lift: sending ours (%s)", why)
        W.liftSend = true
        for output in pairs(wait.outs) do pcall(onOutput, wait.ref, output, wait.from) end
        W.liftSend = false
    end
end

function W.OnBreak(idx)
    if not active() then return end
    local e = EntIndexToHScript(idx)
    if not e or not IsValidEntity(e) then return end
    if W.suppressBreak[e] then
        W.suppressBreak[e] = nil
        return
    end
    if W.ownItem(e:GetClassname()) then return end
    send("bk", refOf(e))
end

--- an enemy died in our game
function W.OnKilled(idx)
    if not active() then return end
    local e = EntIndexToHScript(idx)
    if not e or not IsValidEntity(e) or not isNpc(e) then return end
    if W.suppressKill[e] then
        W.suppressKill[e] = nil
        return
    end
    local o = e:GetOrigin()
    send("kd", W.npcClaim[e] or refOf(e), f1(o.x), f1(o.y), f1(o.z))
end

--- the local player fired: tell the others where the bullet went
-- Part of a player's own gun or hands (the hand-pose helper on every gun fires OnHandPosed in your hand): each
-- player's gear is their own, never the other's entity. Second session: 35 of these went out and missed.
function W.onPlayersGear(e)
    local q = e:GetMoveParent()
    for _ = 1, 4 do
        if not q then return false end
        local c = q:GetClassname()
        if c:find("^hlvr_weapon_") or c == "hlvr_multitool" or c == "player" or c:find("hand") or c:find("hmd") then return true end
        q = q:GetMoveParent()
    end
    return false
end

-- the upgrades on the gun in our hand (main.lua A.GunUpgrades): "gu <weapon> <part slot x y z pitch yaw roll>..."
function W.SendGunUpgrades(weapon, parts)
    if not active() then return end
    send("gu", weapon, parts)
end

function W.LocalShot(weapon, pos, hit, normal)
    if not active() then return end
    send("sh", weapon, f1(pos.x), f1(pos.y), f1(pos.z), hit and 1 or 0,
        string.format("%.2f", normal.x), string.format("%.2f", normal.y), string.format("%.2f", normal.z))
end

-- for tools and debugging
W.RefOf, W.Resolve = refOf, resolve

--- a physics pickup (physgun_pickup: NoVR's, and in VR the hand's grab, which fires it with the exact
--- entity in the same frame as item_pickup): we're holding this object now, so we drive it
function W.OnPickup(idx)
    local e = EntIndexToHScript(idx)
    if e and IsValidEntity(e) then W.lastGrab = { e = e, t = Time() } end
    HK.trackGrenade(e)
    if not e or not IsValidEntity(e) or not propClass(e) then return end
    if W.mixedUp(e) then return end
    W.gone[e], W.restAt[e], W.strayTries[e] = nil, nil, nil
    local st = propState(e)
    if st.remote then releaseRemote(st) end
    st.owner = myId()
    st.lastMove = Time()
    st.lastSend = -100
end

---------------------------------------------------------------------------------------------------
-- VR: what the local player holds and pockets (see held at the top). The game's events name the item's
-- class (and targetname, if it has one), not the entity, except the gravity gloves' catch. As AlyxLib
-- does (github.com/FrostSource/alyxlib, player/events.lua): a grab is the entity physgun_pickup named in
-- the same frame; an item put in a wrist pocket is the one just let go of. Failing those, the one of that
-- class nearest the hands, among those in the state the event moves it from.

local HELD_FIND = 72          -- an item a hand just took is about this close to it
local POCKET_FIND = 140       -- an item just put in (or taken out of) a wrist pocket: near the hands or body

local function nearestItem(class, name, from, radius)
    local p = Entities:GetLocalPlayer()
    if not p or not class or class == "" then return nil end
    local _, hands = vrHands(p)
    local spots = {}
    for _, hand in ipairs(hands) do table.insert(spots, hand:GetOrigin()) end
    if #spots == 0 then table.insert(spots, p:EyePosition()) end
    table.insert(spots, p:GetCenter())
    local best, bestD = nil, radius
    for _, e in ipairs(Entities:FindAllByClassname(class)) do
        local mark = e:Attribute_GetIntValue(HELD_ATTR, 0)
        if (name == nil or name == "" or e:GetName() == name) and (from == nil or from[mark]) then
            for _, at in ipairs(spots) do
                local d = (e:GetCenter() - at):Length()
                if d < bestD then best, bestD = e, d end
            end
        end
    end
    return best
end

local function markHeld(e, how)
    if not e or not IsValidEntity(e) then
        dbg("held: no item found to mark %d", how)
        return
    end
    dbg("held: %s '%s' -> %d", e:GetClassname(), e:GetName(), how)
    e:Attribute_SetIntValue(HELD_ATTR, how)
    W.marked[e] = how ~= 0 or nil
    -- (a quest item we've had in hand is ours: another player taking theirs never moves it. Kept with the
    -- save, like the mark)
    if how ~= 0 then e:Attribute_SetIntValue("amp_had", 1) end
    if how == HELD_POCKET and active() then HK.pocketTaken(e) end
    if how ~= 0 then
        -- someone else's stream may have had it frozen in our world: it's ours now
        local st = W.props[e]
        if st and st.remote then releaseRemote(st, true) end
    end
    if how == HELD_HAND and active() then
        trackTaken(e)
        HK.trackGrenade(e)
        HK.mineTaken(e)
        -- a quest item (battery, keycard, vial...): the others get their own copy, put in front of them
        -- (what NoVR's use hook does for its players, which never runs in VR)
        if questItem(e) then
            local ref = refOf(e)
            if not W.questSent[ref] then
                W.questSent[ref] = true
                W.useSeen[ref] = Time()
                send("us", ref)
            end
        end
    end
end

-- A shared item (not supplies: W.ownItem, nor quest items) put in a wrist pocket is taken, like one put in the
-- backpack: the others lose their copy now, not when we use it. Otherwise theirs, frozen to follow our
-- hand, drops to the floor under our avatar once our stream stops, for them to take as well (review HIGH-2).
-- Sent once: when we use it later, the same ref could match another copy lying where this one was.
function HK.pocketTaken(e)
    local class = e:GetClassname()
    if class:sub(1, 5) ~= "item_" or personalItem(class) or W.ownItem(class) or questItem(e) then return end
    local it = W.items[e]
    if not it then
        it = { ref = refOf(e), pos = e:GetOrigin() }
        W.items[e] = it
    end
    it.mine = true
    if not W.suppressItem[it.ref] then
        W.suppressItem[it.ref] = true
        send("pg", it.ref)
    end
end

-- Held marks are saved with the game, and the game's pickup and release events don't always fire (AlyxLib
-- says so), so a mark can outlive the grip: a "held" item is never removed, moved or corrected for the
-- others, and leaves duplicates and floating copies (review HIGH-1). A hand mark goes once the item is
-- nowhere near our hands; a pocket mark once the item is far from us and moving (a pocketed item either
-- goes where we go or stays put wherever the game keeps it: it doesn't fly about on its own).
HK.STALE_HAND = 110           -- a held item's middle is within this of a hand
HK.STALE_POCKET = 320         -- a pocketed item stays this close to us...
HK.POCKET_MOVED = 8           -- ...or doesn't move this far between sweeps
function HK.collectMarked()
    W.marked = setmetatable({}, { __mode = "k" })
    local n = 0
    for _, e in ipairs(Entities:FindAllInSphere(Vector(0, 0, 0), 100000)) do
        if e.Attribute_GetIntValue and e:Attribute_GetIntValue(HELD_ATTR, 0) ~= 0 then
            W.marked[e] = true
            n = n + 1
        end
    end
    if n > 0 then dbg("held: %d marked items in this world", n) end
end

function HK.sweepMarked(p)
    local _, hands = vrHands(p)
    local spots = {}
    for _, hand in ipairs(hands) do table.insert(spots, hand:GetOrigin()) end
    table.insert(spots, p:EyePosition())
    local me = p:GetCenter()
    W.markedAt = W.markedAt or setmetatable({}, { __mode = "k" })
    for e in pairs(W.marked) do
        local mark = IsValidEntity(e) and e:Attribute_GetIntValue(HELD_ATTR, 0) or 0
        local c = mark ~= 0 and e:GetCenter()
        local stale = false
        if mark == HELD_HAND and not attachedToPlayer(e) then
            stale = true
            for _, at in ipairs(spots) do
                if (c - at):Length() < HK.STALE_HAND then stale = false end
            end
        elseif mark == HELD_POCKET and not attachedToPlayer(e) and (c - me):Length() > HK.STALE_POCKET then
            local was = W.markedAt[e]
            stale = was ~= nil and (c - was):Length() > HK.POCKET_MOVED
        end
        if mark == 0 then
            W.marked[e] = nil
        elseif stale then
            dbg("held: %s '%s' isn't with us any more: mark %d cleared", e:GetClassname(), e:GetName(), mark)
            e:Attribute_SetIntValue(HELD_ATTR, 0)
            W.marked[e] = nil
        end
        if c then W.markedAt[e] = c end
    end
end

local FROM_FREE = { [0] = true }
local FROM_HAND = { [HELD_HAND] = true }
local FROM_POCKET = { [HELD_POCKET] = true }
local FROM_HAND_OR_FREE = { [0] = true, [HELD_HAND] = true }

local function onVrItemEvent(event, info)
    if A.World ~= W or not info then return end
    if debugging() then
        local fields = {}
        for k, v in pairs(info) do table.insert(fields, tostring(k) .. "=" .. tostring(v)) end
        table.sort(fields)
        dbg("event %s %s", event, table.concat(fields, " "))
    end
    local now = Time()
    local function recent(r)
        return r and IsValidEntity(r.e) and now - r.t < 0.1 and (not info.item or r.e:GetClassname() == info.item) and r.e or nil
    end
    if event == "grabbity_glove_catch" then
        markHeld(info.entindex and EntIndexToHScript(info.entindex), HELD_HAND)
    elseif event == "item_pickup" then
        markHeld(recent(W.lastGrab)
            or nearestItem(info.item, info.item_name, FROM_FREE, HELD_FIND)
            or nearestItem(info.item, info.item_name, FROM_POCKET, POCKET_FIND), HELD_HAND)
    elseif event == "item_released" then
        -- (only one that was in a hand: one that went into a pocket stays marked as pocketed)
        local e = nearestItem(info.item, info.item_name, FROM_HAND, POCKET_FIND)
        if e then
            markHeld(e, 0)
            W.lastRelease = { e = e, t = now }
        end
    elseif event == "player_stored_item_in_itemholder" then
        markHeld(recent(W.lastRelease)
            or nearestItem(info.item, info.item_name, FROM_HAND_OR_FREE, POCKET_FIND), HELD_POCKET)
    elseif event == "player_removed_item_from_itemholder" then
        markHeld(nearestItem(info.item, nil, FROM_POCKET, POCKET_FIND), HELD_HAND)
    elseif event == "player_armed_grenade" then
        -- it's in a hand (or just let go of): of our grenades, the one nearest a hand
        local best, bestD = nil, POCKET_FIND
        local p = Entities:GetLocalPlayer()
        local _, hands = vrHands(p)
        for _, g in ipairs(HK.GRENADES) do
            local e = nearestItem(g.class, nil, FROM_HAND_OR_FREE, POCKET_FIND)
            for _, hand in ipairs(e and hands or {}) do
                local d = (e:GetCenter() - hand:GetOrigin()):Length()
                if d < bestD then best, bestD = e, d end
            end
        end
        if best then HK.trackGrenade(best, true) end
        dbg("grenade armed: %s", best and best:GetClassname() or "none found near our hands")
    elseif event == "player_grabbed_by_barnacle" or event == "player_released_by_barnacle" then
        if active() then HK.barnacleEvent(event == "player_grabbed_by_barnacle") end
    elseif event == "player_upgraded_weapon" then
        W.LogGun("upgraded")
    end
end
W.OnVrItemEvent = onVrItemEvent

-- health stations: only logged (debug log), to find out why a station works for the host only
function W.OnStationOutput(output, self, args)
    if A.World ~= W or not debugging() or not self or not IsValidEntity(self) then return end
    local act = args and args.activator
    local vials = {}
    for _, v in ipairs(Entities:FindAllByClassname("item_hlvr_health_station_vial")) do
        if (v:GetCenter() - self:GetCenter()):Length() < 64 then table.insert(vials, string.format("%s'%s' mark %d parent %s", refOf(v), v:GetName(),
            v:Attribute_GetIntValue(HELD_ATTR, 0), v:GetMoveParent() and v:GetMoveParent():GetClassname() or "-")) end
    end
    dbg("station %s '%s' %s by %s; vials here: %s", refOf(self), self:GetName(), output,
        act and IsValidEntity(act) and act:GetClassname() or "-", #vials > 0 and table.concat(vials, ", ") or "none")
end
-- weapon upgrades: only logged (debug log), to learn how they sit on a gun in VR before showing them on
-- avatars. The upgrade models are separate (vr_alyxgun_attach_shroud, shotgun_laser_upgrade...); whether
-- they're child entities of the gun in the hand is what this shows.
function W.LogGun(why)
    if A.World ~= W or not debugging() then return end
    local p = Entities:GetLocalPlayer()
    local _, hands = vrHands(p)
    for i, hand in ipairs(hands) do
        local ok, gun = pcall(function() return hand:GetHandAttachment() end)
        if ok and gun and IsValidEntity(gun) then
            local kids = {}
            local ok2, children = pcall(function() return gun:GetChildren() end)
            for _, c in ipairs(ok2 and children or {}) do
                if IsValidEntity(c) then table.insert(kids, c:GetClassname() .. " " .. (c:GetModelName() or "")) end
            end
            dbg("gun (%s) hand %d: %s %s; children: %s", why, i, gun:GetClassname(), gun:GetModelName() or "",
                #kids > 0 and table.concat(kids, ", ") or "none")
        end
    end
end

for _, o in ipairs(HK.STATION_OUTPUTS) do
    _G["AMP_StationOutput_" .. o] = function(self, args)
        if AMP and AMP.World and AMP.World.OnStationOutput then AMP.World.OnStationOutput(o, self, args) end
    end
end

-- game event listeners are global to the game and survive a reload of this file: main.lua stops the ones
-- in A.listeners before including us again, so register ours there
-- (the station events are only logged: onVrItemEvent prints every event's fields when debugging)
for _, event in ipairs({ "item_pickup", "item_released", "grabbity_glove_catch", "player_stored_item_in_itemholder",
    "player_removed_item_from_itemholder", "player_using_healthstation", "health_station_open",
    "player_upgraded_weapon", "player_armed_grenade", "player_grabbed_by_barnacle",
    "player_released_by_barnacle" }) do
    local id = ListenToGameEvent(event, function(info)
        if AMP and AMP.World and AMP.World.OnVrItemEvent then
            local ok, err = pcall(AMP.World.OnVrItemEvent, event, info)
            if not ok then A.Emit("err", "held", tostring(err)) end
        end
    end, nil)
    if A.listeners then table.insert(A.listeners, id) end
end
