"""Scenario tests: two fake VR games running the real AlyxMP Lua.

Tests named test_* pass against CURRENT behavior. Tests marked xfail are KNOWN BUGS (finding IDs from
docs/VR_IMPROVEMENT_PLAN.md) written for the CORRECT behavior: when a fix lands they XPASS, and the marker
should then be removed.
"""
import re

import pytest

from harness import Scenario, Session

CLIP = "item_hlvr_clip_energygun"          # supplies: each player has their own, never synced
PEN = "item_healthvial"                    # likewise
SHARED = "item_hlvr_combine_console_tank"  # an item that is still shared: one takes it, gone for everyone
PROP = "prop_physics"
FAR = (500, 0, 0)                          # where the action is; the host stays at the origin

known_bug = lambda finding, why: pytest.mark.xfail(reason="%s: %s" % (finding, why), strict=False)


def run_until(session, cond, timeout=5.0):
    t = 0.0
    while not cond() and t < timeout:
        session.step()
        t += 1 / 30
    return cond()


def world_session(**kw):
    """Host at the origin, guest next to the action at (480,0,0); some entities near the guest."""
    return Session(world_session_scenario(), **kw)


def world_session_scenario():
    sc = Scenario()
    sc.add(CLIP, key="clip", name="", origin=(500, 0, 0), model="models/props/clip.vmdl")
    sc.add(SHARED, key="vial", origin=(510, 20, 0), model="models/props/vial.vmdl")
    sc.add(PROP, key="crate", origin=(520, -30, 20), model="models/props/crate.vmdl")
    sc.add(PROP, key="barrel", name="the_barrel", origin=(540, 40, 20), model="models/props/barrel.vmdl")
    sc.add("trigger_once", key="trig", name="door_trigger", origin=(480, 0, 0))
    sc.place_player("guest", (480, 0, 0))
    return sc


# ---- 1. harness smoke -----------------------------------------------------------------------------
def test_both_games_load_and_say_hello():
    s = world_session()
    for g in s.games.values():
        assert g.errors() == []
        assert g.is_ready()
        hello = [l for l in g.amp_lines("hello")]
        assert hello and hello[0].split()[1] == "7"            # A.PROTO
        assert hello[0].split()[4] == "1"                      # VR
        assert g.amp_lines("ready") == ["ready a2_quarantine_entrance"]
        assert g.lua.eval("AMP.cfg.mp") == "1"
    assert s.host.lua.eval("AMP.cfg.role") == "host" and s.host.lua.eval("AMP.cfg.id") == "1"
    assert s.guest.lua.eval("AMP.cfg.role") == "client" and s.guest.lua.eval("AMP.cfg.id") == "2"


def test_games_are_isolated_lua_states():
    s = world_session()
    s.host.lua.execute("HOST_ONLY = 1")
    assert s.guest.G["HOST_ONLY"] is None
    assert s.host.F.nextIndex != s.guest.F.nextIndex     # different entity index spaces


def test_remote_player_state_reaches_the_other_game_without_errors():
    s = world_session()
    s.run(2.0)
    assert any(m.verb == "s" for m in s.messages)
    assert s.errors() == {}
    # each game now has a puppet for the other player
    assert s.host.lua.eval("AMP.puppets[2] ~= nil")
    assert s.guest.lua.eval("AMP.puppets[1] ~= nil")


def test_novr_game_also_boots():
    sc = Scenario()
    s = Session(sc, novr=True)
    assert s.host.lua.eval("AMP.isVR") in (False, None)
    assert s.errors() == {}


# ---- 2. entity identity ---------------------------------------------------------------------------
def test_same_entity_gets_same_ref_in_both_games_and_resolves():
    s = world_session()
    for key in ("clip", "crate", "barrel", "trig"):
        eh, eg = s.host.e(key), s.guest.e(key)
        assert eh["_idx"] != eg["_idx"]                         # entity indexes differ between games
        rh, rg = s.host.ref_of(eh), s.guest.ref_of(eg)
        assert rh == rg
        assert s.host.same(s.host.resolve(rh), eh) and s.guest.same(s.guest.resolve(rg), eg)


def test_named_entities_use_the_name_in_the_ref():
    s = world_session()
    assert s.host.ref_of(s.host.e("barrel")).startswith("=the_barrel@540,40,20")


def test_resolve_tolerates_small_position_drift():
    s = world_session()
    ref = s.host.ref_of(s.host.e("crate"))
    h, x = ref.split("@")
    xs = [int(v) for v in x.split(",")]
    near = "%s@%d,%d,%d" % (h, xs[0] + 30, xs[1], xs[2])        # within REF_TOLERANCE 64
    far = "%s@%d,%d,%d" % (h, xs[0] + 300, xs[1], xs[2])
    assert s.guest.same(s.guest.resolve(near), s.guest.e("crate"))
    assert s.guest.resolve(far) is None


# ---- 3. shared consumable pickup ------------------------------------------------------------------
def test_guest_pickup_of_a_shared_item_removes_hosts_copy():
    s = world_session()
    s.run(1.0)                                    # scanItems notes items within 220 of the guest
    assert s.host.valid(s.host.e("vial"))
    s.guest.e("vial").Kill(s.guest.e("vial"))     # the guest's game took it (inventory / backpack)
    run_until(s, lambda: not s.host.valid(s.host.e("vial")))
    assert not s.host.valid(s.host.e("vial"))
    assert [m.kind for m in s.sent(src=2, kind="pg")] == ["pg"]
    # the host's copy was removed quietly: it must not echo a pickup back
    s.run(1.0)
    assert s.sent(src=1, kind="pg") == []
    assert s.errors() == {}


def test_pickup_far_from_the_player_is_not_reported():
    """scanItems only reports an item that vanished within 160 units of the player (current heuristic)."""
    s = world_session()
    s.run(1.0)
    s.guest.teleport_player((480, 300, 0))        # still tracked? it leaves the 220 sphere, so it is not
    s.run(1.0)
    s.guest.e("vial").Kill(s.guest.e("vial"))
    s.run(1.0)
    assert s.sent(src=2, kind="pg") == []
    assert s.host.valid(s.host.e("vial"))


def test_personal_items_are_never_removed_from_others():
    sc = Scenario().add("item_hlvr_weapon_shotgun", key="gun", origin=(500, 0, 0)).place_player("guest", (480, 0, 0))
    s = Session(sc)
    ref = s.host.ref_of(s.host.e("gun"))
    s.inject(1, 2, "pg " + ref)
    s.run(0.2)
    assert s.host.valid(s.host.e("gun"))


# ---- 4. physics prop ownership --------------------------------------------------------------------
def push_prop(session, game, ent, dx, seconds=0.5, vel=(100, 0, 0)):
    """Move a prop steadily in `game` (as physics would), leaving it with non-zero velocity while it moves."""
    x, y, z = game.origin(ent)
    steps = int(seconds * 30)
    for i in range(steps):
        game.set_origin(ent, (x + dx * (i + 1) / steps, y, z))
        game.set_velocity(ent, vel)
        session.step()
    game.set_velocity(ent, (0, 0, 0))


def test_guest_moving_a_prop_makes_hosts_copy_follow_then_return_to_physics():
    s = world_session()
    s.run(1.0)
    g_crate, h_crate = s.guest.e("crate"), s.host.e("crate")
    start = s.host.origin(h_crate)
    push_prop(s, s.guest, g_crate, dx=80)
    s.run(0.3)
    assert s.sent(src=2, kind="p"), "guest should stream the prop it is moving"
    assert s.host.frozen(h_crate)                                    # host DisableMotion()s and follows
    hx = s.host.origin(h_crate)[0]
    assert hx > start[0] + 40
    # at rest: the guest says `pr`, the host puts it there and hands it back to physics
    run_until(s, lambda: not s.host.frozen(h_crate), timeout=4)
    assert not s.host.frozen(h_crate)
    assert s.sent(src=2, kind="pr")
    gx, hx = s.guest.origin(g_crate)[0], s.host.origin(h_crate)[0]
    assert abs(gx - hx) < 1.0
    assert s.errors() == {}


def test_prop_far_from_a_guest_is_not_claimed_by_the_guest():
    """A guest only claims props that start moving within CLAIM_RANGE 200 of them (the host streams the rest)."""
    s = world_session()
    s.run(1.0)
    s.guest.teleport_player((480, 900, 0))
    s.run(1.0)
    push_prop(s, s.guest, s.guest.e("crate"), dx=80)
    assert s.sent(src=2, kind="p") == []


# ---- 5. remote trigger (C3 fixed: held back until the player gets there) ---------------------------
def test_host_trigger_once_replays_on_a_guest_standing_there_and_is_killed():
    s = world_session()
    s.run(0.5)
    g_trig, h_trig = s.guest.e("trig"), s.host.e("trig")
    s.guest.record_output(g_trig, "OnTrigger")
    # the guest stands at the trigger (480,0,0)
    s.host.fire_output(h_trig, "OnTrigger")       # the host player (activator) walked through it
    run_until(s, lambda: not s.guest.valid(g_trig))
    assert [m.kind for m in s.sent(src=1, kind="tg")] == ["tg"]
    fired = s.guest.outputs_fired(g_trig, "OnTrigger")
    assert len(fired) == 1 and s.guest.same(fired[0][1], s.guest.player)      # local player as activator
    assert not s.guest.valid(g_trig)                              # trigger_once is deleted
    assert s.errors() == {}


def test_C3_remote_trigger_does_not_fire_for_a_player_far_away():
    s = world_session()
    s.run(0.5)
    g_trig, h_trig = s.guest.e("trig"), s.host.e("trig")
    s.guest.record_output(g_trig, "OnTrigger")
    s.guest.teleport_player((-3000, 0, 0))
    s.host.fire_output(h_trig, "OnTrigger")
    s.run(1.0)
    assert s.guest.outputs_fired(g_trig, "OnTrigger") == []
    assert s.guest.valid(g_trig)                   # still there to walk into


def test_C3_held_back_trigger_fires_once_the_player_gets_there():
    s = world_session()
    s.run(0.5)
    g_trig, h_trig = s.guest.e("trig"), s.host.e("trig")
    s.guest.record_output(g_trig, "OnTrigger")
    s.guest.teleport_player((-3000, 0, 0))
    s.host.fire_output(h_trig, "OnTrigger")
    s.run(1.0)
    s.guest.teleport_player((470, 0, 0))           # catches up
    run_until(s, lambda: not s.guest.valid(g_trig))
    fired = s.guest.outputs_fired(g_trig, "OnTrigger")
    assert len(fired) == 1 and s.guest.same(fired[0][1], s.guest.player)
    assert not s.guest.valid(g_trig)
    assert s.errors() == {}


def test_C3_scripted_door_close_is_not_replayed_but_open_is():
    sc = Scenario().add("func_door", key="door", name="gate_door", origin=(40, 0, 0))
    s = Session(sc)
    g_door = s.guest.e("door")
    s.guest.record_output(g_door, "OnOpen")
    s.guest.record_output(g_door, "OnClose")
    s.host.fire_output(s.host.e("door"), "OnOpen")
    run_until(s, lambda: s.guest.outputs_fired(g_door, "OnOpen"))
    assert len(s.guest.outputs_fired(g_door, "OnOpen")) == 1
    s.run(4.0)                                     # past the repeat window
    s.host.fire_output(s.host.e("door"), "OnClose")
    s.run(1.0)
    assert [m for m in s.sent(src=1, kind="io") if "OnClose" in m.payload]    # the host still reports it...
    assert s.guest.outputs_fired(g_door, "OnClose") == []   # ...but the guest's door stays open
    assert s.errors() == {}


def fired_inputs(game, e, name):
    """Values of the inputs (DoEntFire...) that reached e, e.g. fired_inputs(g, wheel, 'SetCompletionValue')."""
    out = []
    for r in game.F.fired.values():
        if game.same(r.ent, e) and r.input == name:
            out.append(r.value)
    return out


def russell_lab_session():
    """Russell's lab entrance (a1_intro_world_2): the lockers slide open, and a trigger_once 95 units past them
    (64 wide) closes them and turns on a clip behind whoever walks in. The guest waits outside the lockers."""
    sc = Scenario()
    sc.add("trigger_once", key="trig", name="locker_close_trigger", origin=(-1836, 76, 144),
           mins="-32 -48 -64", maxs="32 48 64")
    sc.place_player("guest", (-1720, 76, 80))      # in front of the lockers, 116 units from the trigger's middle
    return Session(sc)


def test_C3_trigger_past_a_door_waits_until_the_player_is_inside_it():
    s = russell_lab_session()
    g_trig = s.guest.e("trig")
    s.guest.record_output(g_trig, "OnTrigger")
    s.host.fire_output(s.host.e("trig"), "OnTrigger")      # the host went in
    s.run(2.0)
    assert s.guest.outputs_fired(g_trig, "OnTrigger") == []   # the lockers stay open in front of the guest
    s.guest.teleport_player((-1780, 76, 80))       # between the lockers: still not in the trigger
    s.run(1.0)
    assert s.guest.outputs_fired(g_trig, "OnTrigger") == []
    s.guest.teleport_player((-1830, 76, 80))       # through, and in it
    run_until(s, lambda: s.guest.outputs_fired(g_trig, "OnTrigger"))
    assert len(s.guest.outputs_fired(g_trig, "OnTrigger")) == 1
    assert s.errors() == {}


def test_remote_trigger_multiple_is_never_replayed():
    """Review CRITICAL-1: a lift's trigger_multiple attaches !activator to the lift; replayed, it would weld the
    other player to a lift they aren't on. Each player's own copy fires when they walk in."""
    sc = Scenario().add("trigger_multiple", key="lift", name="elev_trigger_player_inside", origin=(480, 0, 0),
                        mins="-64 -64 0", maxs="64 64 96")
    sc.place_player("guest", (480, 0, 0))          # even standing in it
    s = Session(sc)
    g_lift = s.guest.e("lift")
    s.guest.record_output(g_lift, "OnStartTouch")
    s.guest.record_output(g_lift, "OnTrigger")
    s.host.fire_output(s.host.e("lift"), "OnStartTouch")
    s.host.fire_output(s.host.e("lift"), "OnTrigger")
    s.run(2.0)
    assert s.sent(src=1, kind="io") == []          # not sent at all
    s.inject(2, 1, "io %s OnStartTouch" % s.host.ref_of(s.host.e("lift")))   # (an older build still sends it)
    s.run(1.0)
    assert s.guest.outputs_fired(g_lift, "OnStartTouch") == []
    assert s.guest.outputs_fired(g_lift, "OnTrigger") == []
    assert s.errors() == {}


def test_trigger_set_off_by_an_object_replays_with_no_activator():
    """Review CRITICAL-1: a reviver heart in its socket fires a trigger whose relay parents !activator to the
    socket. The other side fires it with no activator, so its player isn't the one welded there."""
    s = world_session()
    s.run(0.5)
    g_trig, h_trig = s.guest.e("trig"), s.host.e("trig")
    s.guest.record_output(g_trig, "OnTrigger")
    heart = s.host.spawn("prop_physics", origin=(4, 0, 40), model="models/props/heart.vmdl")
    s.host.parent(heart, s.host.hand(1))           # in the host's hand: theirs
    s.host.fire_output(h_trig, "OnTrigger", activator=heart)
    run_until(s, lambda: not s.guest.valid(g_trig))
    assert [m.payload.split()[-1] for m in s.sent(src=1, kind="tg")] == ["o"]
    fired = s.guest.outputs_fired(g_trig, "OnTrigger")
    assert len(fired) == 1 and fired[0][1] is None
    assert s.errors() == {}


def test_ambush_trigger_from_the_map_rules_fires_at_once_far_away():
    """Review HIGH-3: a trigger_once listed as ambush-only (trigger_rules.lua) fires on the other side at once,
    so both worlds get the enemies together."""
    sc = Scenario().add("trigger_once", key="amb", origin=(-2290, 2750, 200))   # listed for a2_quarantine_entrance
    sc.add("trigger_once", key="other", origin=(-2290, 2650, 200))             # not listed
    sc.place_player("guest", (3000, 0, 0))
    s = Session(sc)
    g_amb, g_other = s.guest.e("amb"), s.guest.e("other")
    s.guest.record_output(g_amb, "OnTrigger")
    s.guest.record_output(g_other, "OnTrigger")
    s.host.fire_output(s.host.e("amb"), "OnTrigger")
    s.host.fire_output(s.host.e("other"), "OnTrigger")
    run_until(s, lambda: s.guest.outputs_fired(g_amb, "OnTrigger"))
    s.run(1.0)
    assert len(s.guest.outputs_fired(g_amb, "OnTrigger")) == 1
    assert s.guest.outputs_fired(g_other, "OnTrigger") == []      # held back: we're far away
    assert s.errors() == {}


@pytest.mark.parametrize("src", ["host", "guest"])
def test_an_ambush_behind_a_trigger_multiple_comes_for_both(src):
    """Session of 2026-12-15: only trigger_once was shared, so zombies, headcrabs and manhacks behind a trigger_multiple
    were in one player's world only (a2_headcrabs_tunnel's second darkness room, a2_drainage, a2_train_yard)."""
    sc = Scenario(map="a2_headcrabs_tunnel").add("trigger_multiple", key="amb", origin=(1216, -2044, -68))
    sc.add("trigger_multiple", key="own", origin=(0, 500, 0))                  # (not listed: each player's own)
    sc.place_player("host", (0, 0, 0)).place_player("guest", (0, 50, 0))
    s = Session(sc)
    a, b = (s.host, s.guest) if src == "host" else (s.guest, s.host)
    for key in ("amb", "own"):
        b.record_output(b.e(key), "OnTrigger")
    theirs, own = b.e("amb"), b.e("own")
    a.fire_output(a.e("amb"), "OnTrigger")
    a.fire_output(a.e("own"), "OnTrigger")
    s.run(1.5)
    a.fire_output(a.e("amb"), "OnTrigger")        # (still standing in it)
    s.run(1.0)
    assert len(b.outputs_fired(theirs, "OnTrigger")) == 1
    assert b.outputs_fired(own, "OnTrigger") == []
    me, them = (1, 2) if src == "host" else (2, 1)
    assert len([m for m in s.sent(src=me, kind="tg")]) == 1 and not s.sent(src=them, kind="tg")
    assert s.errors() == {}


def test_an_ambush_we_already_set_off_is_not_started_again():
    sc = Scenario(map="a2_headcrabs_tunnel").add("trigger_multiple", key="amb", origin=(58, -602, 16))   # (keep)
    sc.place_player("host", (0, 0, 0)).place_player("guest", (0, 50, 0))
    s = Session(sc)
    g = s.guest.e("amb")
    s.guest.record_output(g, "OnTrigger")
    s.guest.fire_output(g, "OnTrigger")
    s.run(0.05)
    s.host.fire_output(s.host.e("amb"), "OnTrigger")
    s.run(2.0)
    assert len(s.guest.outputs_fired(g, "OnTrigger")) == 1
    assert s.guest.valid(g)                       # (it does more than start the ambush)
    assert s.errors() == {}


def test_the_games_own_npc_proxy_is_not_sent_as_an_enemy():
    s = world_session()
    s.host.spawn("npc_proxy", origin=(50, 0, 0))
    z = s.host.spawn("npc_zombie", name="real_one", origin=(90, 0, 0), model="models/zombie.vmdl")
    s.run(6.0)
    refs = {str(m) for m in s.sent(src=1, kind="nh")}
    assert len(refs) == 1 and "real_one" in refs.pop()
    assert s.errors() == {}


def test_teleport_to_a_player_fires_their_held_back_triggers_in_order():
    """Review HIGH-4: "Go to them" puts you past the triggers; they fire then, oldest first."""
    sc = Scenario().add("trigger_once", key="t1", origin=(1000, 0, 0))
    sc.add("trigger_once", key="t2", origin=(1500, 0, 0))
    sc.place_player("guest", (-3000, 0, 0))
    s = Session(sc)
    g1, g2 = s.guest.e("t1"), s.guest.e("t2")
    s.guest.record_output(g1, "OnTrigger")
    s.guest.record_output(g2, "OnTrigger")
    s.host.fire_output(s.host.e("t1"), "OnTrigger")
    s.run(0.5)
    s.host.fire_output(s.host.e("t2"), "OnTrigger")
    s.run(1.0)
    assert s.guest.outputs_fired(g1, "OnTrigger") == [] and s.guest.outputs_fired(g2, "OnTrigger") == []
    s.guest.A.TeleportNear(2000, 0, 0)
    s.run(0.5)
    f1, f2 = s.guest.outputs_fired(g1, "OnTrigger"), s.guest.outputs_fired(g2, "OnTrigger")
    assert len(f1) == 1 and len(f2) == 1
    log = s.guest.lua.eval("FAKE.outputlog")
    seq = [log[i]["ent"] for i in range(1, len(log) + 1) if log[i]["output"] == "OnTrigger"]
    assert s.guest.same(seq[0], g1) and s.guest.same(seq[1], g2)
    assert s.errors() == {}


def test_catch_up_replay_fires_triggers_with_no_activator():
    """A joining player's catch-up: whatever the trigger did to "!activator" was done to whoever set it off."""
    s = world_session()
    s.run(0.5)
    g_trig = s.guest.e("trig")
    s.guest.record_output(g_trig, "OnTrigger")
    s.guest.teleport_player((-3000, 0, 0))
    s.inject(2, 1, "J tg %s p" % s.host.ref_of(s.host.e("trig")))
    run_until(s, lambda: s.guest.outputs_fired(g_trig, "OnTrigger"))
    fired = s.guest.outputs_fired(g_trig, "OnTrigger")
    assert len(fired) == 1 and fired[0][1] is None
    assert s.errors() == {}


def test_remote_hand_door_close_is_not_replayed():
    """Another player can open a door for you, never shut one (prop_door_rotating: closed by input)."""
    sc = Scenario().add("prop_door_rotating", key="door", name="apt_door", origin=(40, 0, 0))
    s = Session(sc)
    g_door = s.guest.e("door")
    s.host.fire_output(s.host.e("door"), "OnOpen")
    run_until(s, lambda: fired_inputs(s.guest, g_door, "Open"))
    assert len(fired_inputs(s.guest, g_door, "Open")) == 1
    s.run(4.0)
    s.host.fire_output(s.host.e("door"), "OnClose")
    s.run(1.0)
    assert fired_inputs(s.guest, g_door, "Close") == []
    assert s.errors() == {}


def test_crank_finished_by_another_player_stays_where_they_left_it():
    """a2_pistol's roller door: the crank drives the door through Position, springs back when let go, and
    disables itself once completed. The guest's copy must end up fully turned, its Position sent, and stay
    there, before the completion (which locks it) runs."""
    sc = Scenario().add("prop_animinteractable", key="wheel", name="4464_135_interactive_wheel", origin=(30, 0, 0),
                        model="models/interaction/anim_interact/hand_crank_wheel/hand_crank_wheel.vmdl")
    s = Session(sc)
    g_wheel = s.guest.e("wheel")
    ref = s.guest.ref_of(g_wheel)
    for v in (0.25, 0.5, 0.75, 1.0):
        s.inject(2, 1, "ai %s %.4f %.4f" % (ref, v, v))
        s.run(0.1)
    s.run(0.5)
    s.run(1.5)                                     # the stream ended: ours is anyone's again
    s.inject(2, 1, "io %s OnCompletionA" % ref)
    s.run(0.5)
    assert "1.0000" in fired_inputs(s.guest, g_wheel, "SetCompletionValue")
    assert fired_inputs(s.guest, g_wheel, "SetReturnToCompletionAmount") == ["1.0000"]
    assert [c for c in s.guest.F.console.values() if "Position 1.0000" in c]
    assert s.errors() == {}


def test_debug_log_lines_when_switched_on():
    s = world_session()
    s.guest.exec("amp_cfg debug 1")
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.fire_event("item_pickup", userid=2, item=SHARED, item_name="", wasparentedto=0)
    s.inject(2, 1, "pg " + s.guest.ref_of(v))
    s.run(0.3)
    s.guest.drain()
    dbg = [l for l in s.guest.lines if l.startswith("[AMPDBG]")]
    assert any("event item_pickup" in l for l in dbg)
    assert any(" in 1 pg " in l and "HELD" in l for l in dbg)
    assert not [l for l in s.host.lines if l.startswith("[AMPDBG]")]    # off by default
    assert s.errors() == {}


def test_debug_log_throttles_streamed_updates_but_not_one_off_events():
    """Review MEDIUM-6: an object streamed 15-30 times a second is logged once every couple of seconds."""
    s = world_session(cmdline=["-ampdebug"])
    s.run(0.5)
    push_prop(s, s.guest, s.guest.e("crate"), dx=300, seconds=3.0)
    s.guest.drain()
    s.host.drain()
    sent = len(s.sent(src=2, kind="p"))
    out = [l for l in s.guest.lines if "] out p " in l or l.split(" ", 2)[-1].startswith("out p ")]
    inn = [l for l in s.host.lines if " in 2 p " in l]
    assert sent >= 30
    assert 1 <= len(out) <= 3 and 1 <= len(inn) <= 3
    s.inject(2, 1, "pg " + s.guest.ref_of(s.guest.e("vial")))
    s.guest.drain()
    assert any(" in 1 pg " in l for l in s.guest.lines)     # one-off: always logged
    assert s.errors() == {}


# ---- 6. C1 (fixed): pocket / hand items survive a remote pickup --------------------------------------
@pytest.mark.parametrize("how", ["pocket_event", "pocket_event_parented", "hand_event"])
def test_C1_pocketed_or_held_item_survives_remote_pickup(how):
    s = world_session()
    s.run(0.5)
    g_vial = s.guest.e("vial")
    ref = s.guest.ref_of(g_vial)
    if how.startswith("pocket_event"):
        s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=SHARED, item_name="")
    else:
        s.guest.fire_event("item_pickup", userid=2, item=SHARED, item_name="", wasparentedto=0)
    if how == "pocket_event_parented" or how == "hand_event":
        s.guest.parent(g_vial, s.guest.hand(1))
    s.inject(2, 1, "pg " + ref)                    # the host picked up its copy of the same vial
    s.run(0.3)
    assert s.guest.valid(g_vial)


def test_pg_deletes_an_ordinary_item_in_the_guests_world():
    """Baseline for C1: with nothing held, `pg` removes the item (that is the intended sharing)."""
    s = world_session()
    ref = s.guest.ref_of(s.guest.e("vial"))
    s.inject(2, 1, "pg " + ref)
    assert not s.guest.valid(s.guest.e("vial"))


def test_released_item_is_shared_again():
    """After item_released the mark is gone, so a remote pickup removes it as usual."""
    s = world_session()
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.fire_event("item_pickup", userid=2, item=SHARED, item_name="", wasparentedto=0)
    s.guest.fire_event("item_released", userid=2, item=SHARED, item_name="")
    s.inject(2, 1, "pg " + s.guest.ref_of(v))
    s.run(0.3)
    assert not s.guest.valid(v)


def test_item_stays_protected_from_pocket_back_to_hand():
    """Pocketed, then taken out into the hand: still protected; let go: shared again."""
    s = world_session()
    s.run(0.5)
    v = s.guest.e("vial")
    ref = s.guest.ref_of(v)
    s.guest.fire_event("item_pickup", userid=2, item=SHARED, item_name="", wasparentedto=0)
    s.guest.fire_event("item_released", userid=2, item=SHARED, item_name="")
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=SHARED, item_name="")
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 2
    s.guest.fire_event("player_removed_item_from_itemholder", userid=2, item=SHARED)
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 1
    s.inject(2, 1, "pg " + ref)
    s.run(0.3)
    assert s.guest.valid(v)


def test_glove_catch_marks_the_exact_entity():
    s = world_session()
    s.run(0.5)
    c = s.guest.e("crate")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=c.GetEntityIndex(c), item=PROP)
    assert c.Attribute_GetIntValue(c, "amp_held", 0) == 1


def test_pickup_uses_the_entity_physgun_pickup_named_in_the_same_frame():
    """VR fires physgun_pickup (with entindex) alongside item_pickup: that exact entity wins over a nearer one."""
    s = world_session()
    near = s.guest.spawn(SHARED, origin=(494, 12, 40), model="models/props/vial.vmdl")   # right at the hand
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.fire_event("physgun_pickup", userid=2, entindex=v.GetEntityIndex(v))
    s.guest.fire_event("item_pickup", userid=2, item=SHARED, item_name="", wasparentedto=0)
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 1
    assert near.Attribute_GetIntValue(near, "amp_held", 0) == 0


def test_pocketed_item_is_the_one_just_let_go_of():
    s = world_session()
    near = s.guest.spawn(SHARED, origin=(494, 12, 40), model="models/props/vial.vmdl")
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=v.GetEntityIndex(v), item=SHARED)
    s.guest.fire_event("item_released", userid=2, item=SHARED, item_name="")
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=SHARED, item_name="")
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 2
    assert near.Attribute_GetIntValue(near, "amp_held", 0) == 0


def test_pocketing_a_shared_item_takes_it_from_the_others_once():
    """Review HIGH-2: a pocketed health pen is taken, like one put in the backpack: the other's copy goes now.
    Using it later sends nothing more (the same ref could match another pen lying there)."""
    s = world_session()
    s.host.spawn(SHARED, key="vial2", origin=(530, 20, 0), model="models/props/vial.vmdl")
    s.guest.spawn(SHARED, key="vial2", origin=(530, 20, 0), model="models/props/vial.vmdl")
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.fire_event("item_pickup", userid=2, item=SHARED, item_name="", wasparentedto=0)
    s.guest.fire_event("item_released", userid=2, item=SHARED, item_name="")
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=SHARED, item_name="")
    run_until(s, lambda: not s.host.valid(s.host.e("vial")))
    assert not s.host.valid(s.host.e("vial"))
    v.Kill(v)                                      # used, later
    s.run(1.0)
    assert len(s.sent(src=2, kind="pg")) == 1
    assert s.host.valid(s.host.e("vial2"))         # the pen next to it is still there
    assert s.errors() == {}


def test_stale_hand_mark_is_cleared_once_the_item_is_nowhere_near_our_hands():
    """Review HIGH-1: a release event that never came leaves an item marked held; the sweep clears it."""
    s = world_session()
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.fire_event("item_pickup", userid=2, item=SHARED, item_name="", wasparentedto=0)
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 1
    s.run(2.5)
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 1     # at our hand: kept
    s.guest.set_origin(v, (1500, 0, 0))            # thrown, and no item_released
    s.run(2.5)
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 0
    s.inject(2, 1, "pg " + s.guest.ref_of(v))
    s.run(0.3)
    assert not s.guest.valid(v)                    # shared again
    assert s.errors() == {}


def test_pocket_mark_is_kept_unless_the_item_moves_about_far_from_us():
    s = world_session()
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=SHARED, item_name="")
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 2
    s.guest.set_origin(v, (480, 0, -5000))         # wherever the game keeps pocketed items: still
    s.run(3.0)
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 2
    for i in range(4):                             # lying in the world, kicked about
        s.guest.set_origin(v, (2000 + 50 * i, 0, 0))
        s.run(1.0)
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 0
    assert s.errors() == {}


def test_held_marks_from_a_save_are_swept_after_loading():
    """A mark saved with the game is found at load and cleared if the item isn't with us."""
    sc = world_session_scenario()
    s = Session(sc, boot=False)
    for g in (s.host, s.guest):
        e = g.e("crate")
        e.Attribute_SetIntValue(e, "amp_held", 1)
    s.boot()
    s.run(2.5)
    g_crate = s.guest.e("crate")                   # 60 units from the guest's hand: could be in it
    h_crate = s.host.e("crate")                    # 500 units from the host
    assert g_crate.Attribute_GetIntValue(g_crate, "amp_held", 0) == 1
    assert h_crate.Attribute_GetIntValue(h_crate, "amp_held", 0) == 0
    assert s.errors() == {}


BATTERY = "item_hlvr_prop_battery"         # a quest item: everyone gets their own copy


def test_glove_pulled_item_is_reported_even_though_the_scan_never_saw_it_near_us():
    sc = Scenario().add(SHARED, key="far_item", origin=(480, 700, 0), model="models/props/clip.vmdl")
    sc.place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(0.5)
    c = s.guest.e("far_item")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=c.GetEntityIndex(c), item=SHARED)
    s.guest.teleport_player((480, -700, 0))       # wherever we are when it goes into the backpack
    c.Kill(c)
    run_until(s, lambda: not s.host.valid(s.host.e("far_item")))
    assert not s.host.valid(s.host.e("far_item"))
    assert len(s.sent(src=2, kind="pg")) == 1
    assert s.errors() == {}


def test_quest_item_taken_in_vr_puts_a_copy_in_front_of_the_other_player():
    sc = Scenario().add(BATTERY, key="bat", origin=(500, 60, 0), model="models/props/battery.vmdl")
    sc.place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(0.5)
    b = s.guest.e("bat")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=b.GetEntityIndex(b), item=BATTERY)
    s.guest.fire_event("item_released", userid=2, item=BATTERY, item_name="")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=b.GetEntityIndex(b), item=BATTERY)
    s.run(2.0)
    assert len(s.sent(src=2, kind="us")) == 1      # once, however often it's picked up again
    hb = s.host.e("bat")
    o = hb.GetOrigin(hb)
    assert abs(o.x) < 40 and abs(o.y) < 40          # was at (500,60): now right in front of the host
    assert s.guest.valid(b)                        # the guest keeps theirs
    assert s.errors() == {}


def test_quest_copy_is_not_moved_out_of_the_other_players_hand():
    sc = Scenario().add(BATTERY, key="bat", origin=(500, 60, 0), model="models/props/battery.vmdl")
    sc.place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(0.5)
    hb, gb = s.host.e("bat"), s.guest.e("bat")
    s.host.fire_event("grabbity_glove_catch", userid=1, entindex=hb.GetEntityIndex(hb), item=BATTERY)
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=gb.GetEntityIndex(gb), item=BATTERY)
    s.run(2.0)
    for g, e in ((s.host, hb), (s.guest, gb)):
        o = e.GetOrigin(e)
        assert (o.x, o.y) == (500, 60), g.name
    assert s.errors() == {}


def test_lan_mode_shows_the_other_player_closer_to_live():
    normal, lan = world_session(), world_session(cmdline=["-amplan"])
    for s in (normal, lan):
        s.run(2.0)
        assert s.errors() == {}
    assert normal.guest.lua.eval("AMP.puppets[1].interp") >= 0.1
    assert lan.guest.lua.eval("AMP.puppets[1].interp") < 0.1


def test_lan_mode_switches_while_playing():
    """The launcher turns LAN timing on and off in a running game (amp_cfg lan 1/0), from the measured ping."""
    s = world_session()
    s.run(2.0)
    assert not s.guest.lua.eval("AMP.LanOn()")
    for g in (s.host, s.guest):
        g.exec("amp_cfg lan 1")
    s.run(1.0)
    assert s.guest.lua.eval("AMP.LanOn()")
    assert s.guest.lua.eval("AMP.puppets[1].interp") < 0.1
    for g in (s.host, s.guest):
        g.exec("amp_cfg lan 0")
    s.run(1.0)
    assert not s.guest.lua.eval("AMP.LanOn()")
    assert s.guest.lua.eval("AMP.puppets[1].interp") >= 0.1
    assert s.errors() == {}


def test_pickup_far_from_the_hands_marks_nothing():
    """An item of the same class across the room isn't the one in your hand."""
    s = world_session()
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.teleport_player((-3000, 0, 0))
    s.guest.fire_event("item_pickup", userid=2, item=SHARED, item_name="", wasparentedto=0)
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 0


def test_pocketed_prop_is_not_streamed():
    """A pocketed item isn't anywhere in the world: the guest doesn't keep sending its position."""
    s = world_session()
    s.run(0.5)
    c = s.guest.e("crate")
    s.guest.fire_event("item_pickup", userid=2, item=PROP, item_name="", wasparentedto=0)
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=PROP, item_name="")
    before = len(s.sent(src=2, kind="p"))
    for i in range(10):
        s.guest.set_origin(c, (520 + 5 * i, -30, 20))
        s.run(0.1)
    assert len(s.sent(src=2, kind="p")) == before


def test_pg_for_a_noVR_held_item_is_ignored():
    """The NoVR path keeps working: an item flagged picked_up=1 is not deleted."""
    s = world_session()
    v = s.guest.e("vial")
    v.Attribute_SetIntValue(v, "picked_up", 1)
    s.inject(2, 1, "pg " + s.guest.ref_of(v))
    assert s.guest.valid(v)


# ---- 7. C2: a held item is moved/frozen by a remote `p` ----------------------------------------------
def held_prop_session(parented):
    s = world_session()
    s.run(0.5)
    g_crate = s.guest.e("crate")
    s.guest.fire_event("item_pickup", userid=2, item=PROP, item_name="", wasparentedto=0)
    if parented:
        s.guest.parent(g_crate, s.guest.hand(1))
    return s, g_crate, s.guest.ref_of(g_crate)


def test_C2_held_item_is_not_moved_or_frozen_by_remote_prop_message():
    s, g_crate, ref = held_prop_session(parented=False)
    before = s.guest.origin(g_crate)
    for i in range(5):
        s.inject(2, 1, "p %s %.1f 0.0 20.0 0.0 0.0 0.0" % (ref, 600 + 10 * i))
        s.run(0.1)
    assert not s.guest.frozen(g_crate)
    assert s.guest.origin(g_crate) == before


def test_parented_item_is_ignored_by_remote_prop_messages():
    """Current protection: only parented items are skipped (propClass)."""
    s, g_crate, ref = held_prop_session(parented=True)
    before = s.guest.origin(g_crate)
    for i in range(5):
        s.inject(2, 1, "p %s %.1f 0.0 20.0 0.0 0.0 0.0" % (ref, 600 + 10 * i))
        s.run(0.1)
    assert not s.guest.frozen(g_crate)
    assert s.guest.origin(g_crate) == before


def test_remote_p_message_freezes_and_moves_an_unheld_prop():
    s = world_session()
    g_crate = s.guest.e("crate")
    ref = s.guest.ref_of(g_crate)
    for i in range(5):
        s.inject(2, 1, "p %s %.1f 0.0 20.0 0.0 0.0 0.0" % (ref, 600 + 10 * i))
        s.run(0.1)
    assert s.guest.frozen(g_crate)
    assert s.guest.origin(g_crate)[0] > 590


# ---- 8. H4: triggers created after load are never hooked --------------------------------------------
def test_trigger_once_present_at_load_sends_tg_when_the_host_fires_it():
    s = world_session()
    s.run(0.5)
    s.host.fire_output(s.host.e("trig"), "OnTrigger")
    s.run(0.2)
    assert len(s.sent(src=1, kind="tg")) == 1


def test_H4_late_spawned_trigger_once_is_hooked():
    s = world_session()
    s.run(0.5)
    late = s.host.spawn("trigger_once", name="late_trigger", origin=(10, 0, 0))
    s.run(6.0)                                     # longer than any background hook round
    s.host.fire_output(late, "OnTrigger")
    s.run(0.3)
    assert len(s.sent(src=1, kind="tg")) == 1


def test_late_spawned_hooked_class_gets_hooked_by_the_round_robin():
    """hookSome covers IO_HOOKS classes (not trigger_once): a button spawned later is hooked within a round."""
    s = world_session()
    s.run(0.5)
    btn = s.host.spawn("func_button", name="late_button", origin=(30, 0, 0))
    s.run(7.0)
    s.host.fire_output(btn, "OnPressed")
    s.run(0.3)
    assert [m.payload.split()[2] for m in s.sent(src=1, kind="io")] == ["OnPressed"]


# ---- more cheap ones ------------------------------------------------------------------------------
def test_io_replays_as_the_matching_input_on_the_other_side():
    sc = Scenario().add("func_button", key="btn", name="button1", origin=(40, 0, 0))
    s = Session(sc)
    s.guest.record_output(s.guest.e("btn"), "OnPressed")
    s.host.fire_output(s.host.e("btn"), "OnPressed")
    run_until(s, lambda: s.guest.outputs_fired(s.guest.e("btn"), "OnPressed"))
    assert len(s.guest.outputs_fired(s.guest.e("btn"), "OnPressed")) == 1
    assert s.errors() == {}


def test_enemy_death_is_relayed_to_the_other_game():
    sc = Scenario().add("npc_zombie", key="z", origin=(100, 0, 0), model="models/zombie.vmdl")
    s = Session(sc)
    s.run(1.5)
    z_host = s.host.e("z")
    info = s.host.lua.eval("function(e) return CreateDamageInfo(nil, nil, Vector(0,0,0), e:GetCenter(), 500, 2) end")(z_host)
    z_host.TakeDamage(z_host, info)
    s.run(0.5)
    assert [m.kind for m in s.sent(src=1, kind="kd")] == ["kd"]
    run_until(s, lambda: not s.guest.valid(s.guest.e("z")) or s.guest.e("z")["_health"] <= 0)
    assert s.guest.e("z")["_health"] <= 0 or not s.guest.valid(s.guest.e("z"))


def ghost_was_removed(s, z):
    return not s.guest.valid(z) or "0" in fired_inputs(s.guest, z, "SetHealth")


def test_enemy_only_in_the_guests_world_is_removed_as_a_ghost():
    """Baseline for the next test: the host's audit removes an enemy the host doesn't have."""
    s = world_session()
    s.guest.teleport_player((-3000, 0, 0))
    s.run(0.5)
    z = s.guest.spawn("npc_zombie", origin=(-2900, 0, 0), model="models/zombie.vmdl")
    s.run(25.0)
    assert ghost_was_removed(s, z)


@pytest.mark.parametrize("named", [False, True])
def test_a_guest_missing_the_hosts_enemies_asks_for_its_world(named):
    """Most of the campaign's enemies have names, and those were never counted as missing."""
    s = world_session()
    for i in range(4):
        s.host.spawn("npc_zombie", name="ambush_%d" % i if named else "", origin=(300 + 200 * i, 300, 0),
                     model="models/zombie.vmdl")
    s.run(40.0)
    assert len(s.guest.amp_lines("resync")) >= 1
    assert s.errors() == {}


def test_enemies_of_the_same_name_first_seen_elsewhere_are_paired_not_replaced():
    s = world_session()
    s.guest.teleport_player((-3000, 0, 0))
    ours = []
    for i in range(4):
        kv = dict(name="ambush_%d" % i, model="models/zombie.vmdl")
        s.host.spawn("npc_zombie", origin=(300 + 400 * i, 300, 0), **kv)
        ours.append(s.guest.spawn("npc_zombie", origin=(300 + 400 * i, 900, 0), **kv))
    s.run(40.0)
    assert not any(ghost_was_removed(s, z) for z in ours)
    assert s.guest.amp_lines("resync") == []
    assert s.errors() == {}


def test_guests_ambush_enemies_are_not_ghosts_while_the_hosts_trigger_waits():
    """Review HIGH-3: the guest walked into a trigger first; its enemies spawned here, the host's copy of the
    trigger waits for the host. They aren't removed as ghosts meanwhile."""
    s = world_session()
    s.run(0.5)
    s.guest.fire_output(s.guest.e("trig"), "OnTrigger")    # the guest walked in
    z = s.guest.spawn("npc_zombie", origin=(600, 0, 0), model="models/zombie.vmdl")
    s.run(25.0)
    assert not ghost_was_removed(s, z)
    assert s.errors() == {}


def test_physical_button_oni_is_synced_and_replayed_as_oni():
    # the campaign's push buttons (func_physical_button) are wired through OnIn: 69 connections, 6 on OnPressed
    sc = Scenario().add("func_physical_button", key="btn", name="lab_button", origin=(40, 0, 0))
    s = Session(sc)
    s.guest.record_output(s.guest.e("btn"), "OnIn")
    s.guest.record_output(s.guest.e("btn"), "OnPressed")
    s.host.fire_output(s.host.e("btn"), "OnIn")
    run_until(s, lambda: s.guest.outputs_fired(s.guest.e("btn"), "OnIn"))
    assert [o for o, _ in s.guest.outputs_fired(s.guest.e("btn"))] == ["OnIn"]   # not Press: no OnPressed too
    assert s.errors() == {}


def test_button_hooked_by_an_older_save_gets_the_new_outputs_once():
    # a save made with the old mod carries its hooks (OnPressed) and amp_io = 1: only OnIn/OnOut are added
    sc = Scenario().add("func_physical_button", key="btn", name="old_button", origin=(40, 0, 0))
    s = Session(sc)
    btn = s.host.e("btn")
    hooks = lambda e, o: len(e["_outputs"][o]) if e["_outputs"][o] else 0
    # fresh: one hook on each
    assert [hooks(btn, o) for o in ("OnPressed", "OnIn", "OnOut")] == [1, 1, 1]
    # what an old save looks like: only OnPressed hooked, marked 1
    late = s.host.spawn("func_physical_button", name="old_save_button", origin=(30, 0, 0))
    s.host.lua.eval("""function(e)
        e:Attribute_SetIntValue("amp_io", 1)
        e:RedirectOutput("OnPressed", "AMP_IO_OnPressed", e)
    end""")(late)
    s.run(7.0)
    assert [hooks(late, o) for o in ("OnPressed", "OnIn", "OnOut")] == [1, 1, 1]
    s.run(7.0)
    assert [hooks(late, o) for o in ("OnPressed", "OnIn", "OnOut")] == [1, 1, 1]   # not stacked later
    assert s.errors() == {}


def test_vr_shot_sends_where_the_guns_barrel_points():
    s = world_session()
    s.host.F.floor = None
    gun = s.host.spawn("hlvr_weapon_energygun", name="", origin=(10, 5, 50))
    s.host.hand(1)["_attached"] = gun
    s.host.fire_event("player_shoot")
    s.run(0.2)
    shots = s.sent(src=1, kind="sh")
    assert len(shots) == 1
    x, y, z = (float(v) for v in shots[0].payload.split()[2:5])
    # the gun faces +x (angles 0 0 0): the shot ends 4000 units ahead of the barrel, not along the view
    assert x > 3900 and abs(y - 5) < 1 and abs(z - 50) < 1
    assert s.errors() == {}


def test_vr_shot_without_a_gun_in_hand_sends_no_tracer():
    s = world_session()
    s.host.fire_event("player_shoot")
    s.run(0.2)
    assert s.sent(src=1, kind="sh") == []
    assert s.errors() == {}


def test_health_station_is_logged_and_unsynced():
    sc = Scenario().add("item_healthcharger", key="hs", name="station", origin=(60, 0, 0))
    sc.add("item_hlvr_health_station_vial", key="vial", name="", origin=(60, 0, 10))
    s = Session(sc, cmdline=["-ampdebug"])
    s.host.fire_output(s.host.e("hs"), "OnHealingPlayerStart")
    s.host.fire_event("player_using_healthstation", userid=1)
    s.run(0.3)
    s.host.drain()
    lines = [l for l in s.host.lines if l.startswith("[AMPDBG]") and "station" in l]
    assert any("OnHealingPlayerStart" in l and "vials here" in l for l in lines)
    assert any("player_using_healthstation" in l for l in lines)
    assert s.sent(src=1, kind="io") == []
    assert s.errors() == {}


def test_gun_and_its_children_are_logged_on_switch_and_upgrade():
    s = Session(Scenario(), cmdline=["-ampdebug"])
    gun = s.host.spawn("hlvr_weapon_energygun", name="", origin=(10, 5, 50), model="models/weapons/vr_alyxgun/vr_alyxgun.vmdl")
    part = s.host.spawn("prop_dynamic", name="", origin=(10, 5, 50), model="models/weapons/vr_alyxgun/vr_alyxgun_attach_shroud.vmdl")
    s.host.parent(part, gun)
    s.host.hand(1)["_attached"] = gun
    s.host.fire_event("weapon_switch", item="hlvr_weapon_energygun")
    s.host.fire_event("player_upgraded_weapon", weapon="hlvr_weapon_energygun", num_upgrades=1)
    s.run(0.1)
    s.host.drain()
    logged = [l for l in s.host.lines if l.startswith("[AMPDBG]") and "gun (" in l]
    assert len(logged) == 2 and all("attach_shroud" in l for l in logged)
    assert s.errors() == {}


def test_heavy_jobs_run_in_different_frames():
    s = world_session()
    W = s.host.lua.eval("AMP.World")
    keys = ["nextStamp", "nextNpcStamp", "nextItems", "nextHook", "nextNpcSend", "nextAudit"]
    s.run(0.1)
    for k in keys:
        W[k] = 0                       # all due at once
    s.host.advance(0.011)
    after = [W[k] for k in keys]
    assert sum(1 for v in after if v and v > 0) == 1
    s.run(0.2)
    assert all(W[k] > 0 for k in keys)
    assert s.errors() == {}


def test_host_only_audit_kinds_from_a_guest_are_ignored():
    s = world_session()
    s.inject(1, 2, "pa nothing 1 2 3 0 0 0")       # a guest cannot send host-only kinds: ignored, no error
    assert s.errors() == {}


def test_no_unexpected_engine_gaps_in_a_long_idle_run():
    s = world_session()
    s.run(10.0)
    assert s.errors() == {}


# ---- first two-headset session (2026-12-14) ---------------------------------------------------------
def test_go_to_them_waits_for_the_game_to_run():
    """Pressed from SteamVR's dashboard, the game is paused: the teleport is done on the next think."""
    s = world_session()
    s.run(0.5)
    before = s.guest.origin(s.guest.player)
    s.guest.A.TeleportNear(2000, 0, 0)
    assert s.guest.origin(s.guest.player) == before       # not while the command runs
    s.run(0.5)
    x, y, z = s.guest.origin(s.guest.player)
    assert abs(x - 2000) < 120 and abs(y) < 120
    assert s.errors() == {}


def test_an_audited_object_is_woken_so_it_can_fall():
    """A host audit puts an object where it rests over there, then wakes it (it floated on the guest)."""
    s = world_session()
    s.run(1.0)
    crate = s.guest.e("crate")
    ref = s.host.ref_of(s.host.e("crate"))
    s.inject(2, 1, "pa %s 600 0 80 0 0 0" % ref)
    s.run(0.1)
    assert s.guest.origin(crate) == (600, 0, 80)
    vel = s.guest.lua.eval("function(e) return e._vel.z end")(crate)
    assert vel < 0                                         # pushed down a little: awake
    assert s.errors() == {}


def test_an_object_that_keeps_ending_up_elsewhere_is_left_alone():
    s = world_session()
    s.run(1.0)
    crate = s.guest.e("crate")
    ref = s.host.ref_of(s.host.e("crate"))
    for i in range(5):
        s.inject(2, 1, "pa %s 600 0 80 0 0 0" % ref)
        s.run(0.3)
        s.guest.set_origin(crate, (520, -30, 20))          # falls back down here each time
        s.run(4.7)
    s.inject(2, 1, "pa %s 600 0 80 0 0 0" % ref)
    s.run(0.3)
    assert s.guest.origin(crate) == (520, -30, 20)        # given up after three tries
    assert s.errors() == {}


def test_vr_shot_uses_the_gun_near_our_hand_when_the_hand_reports_the_multitool():
    """First session: the hand reported the multitool while the player shot; 7 of 8 shots had no tracer."""
    s = world_session()
    s.host.F.floor = None
    tool = s.host.spawn("hlvr_multitool", name="", origin=(0, 0, 40))
    s.host.hand(1)["_attached"] = tool
    hand_pos = s.host.origin(s.host.hand(1))
    s.host.spawn("hlvr_weapon_energygun", name="", origin=(hand_pos[0] + 5, hand_pos[1], hand_pos[2]))
    s.host.fire_event("player_shoot")
    s.run(0.2)
    assert len(s.sent(src=1, kind="sh")) == 1
    assert s.errors() == {}


# ---- second two-headset session (2026-12-14) --------------------------------------------------------
def test_a_pickup_of_something_we_never_came_near_is_still_found():
    """An item the level made after loading, far from the host: the guest's pickup was MISSING there (resin, then)."""
    s = world_session()
    s.run(1.0)
    hr = s.host.spawn(SHARED, origin=(3000, 500, 0), model="models/resin_large.vmdl")
    gr = s.guest.spawn(SHARED, origin=(3000, 500, 0), model="models/resin_large.vmdl")
    ref = s.guest.ref_of(gr)
    s.inject(1, 2, "pg %s" % ref)
    s.run(0.5)
    assert not s.host.valid(hr)                    # found at the spot and taken away
    assert s.errors() == {}


def test_a_quest_item_we_have_had_in_hand_is_not_moved_when_they_take_theirs():
    sc = Scenario().add(BATTERY, key="bat", origin=(500, 60, 0), model="models/props/battery.vmdl")
    sc.place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(0.5)
    hb = s.host.e("bat")
    hb.Attribute_SetIntValue(hb, "amp_had", 1)     # the host had it in hand and put it down there
    b = s.guest.e("bat")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=b.GetEntityIndex(b), item=BATTERY)
    s.run(2.0)
    o = hb.GetOrigin(hb)
    assert (o.x, o.y) == (500, 60)
    assert s.errors() == {}


def test_a_player_falling_out_of_the_level_is_put_back():
    s = world_session()
    s.guest.F.floor = 0                            # the ground the guest stands on
    s.run(1.0)                                     # standing at (480,0,0) on the floor
    for k in range(1, 12):
        s.guest.teleport_player((600 + 40 * k, 0, -150 * k))
        s.run(0.26)
        if s.guest.origin(s.guest.player)[2] > -50:
            break                                  # put back: stop falling it
    x, y, z = s.guest.origin(s.guest.player)
    assert abs(x - 480) < 10 and abs(z) < 10
    assert s.errors() == {}


def test_a_short_drop_is_not_a_fall_out_of_the_level():
    s = world_session()
    s.guest.F.floor = 0                            # the ground the guest stands on
    s.run(1.0)
    s.guest.teleport_player((600, 0, -300))        # off a ledge onto something lower (no floor in the fake)
    s.run(1.0)
    assert s.guest.origin(s.guest.player)[2] == -300
    assert s.errors() == {}


def test_a_health_station_canister_is_never_moved_when_they_take_theirs():
    sc = Scenario().add("item_hlvr_health_station_vial", key="can", origin=(500, 60, 0), model="models/canister.vmdl")
    sc.place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(0.5)
    b = s.guest.e("can")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=b.GetEntityIndex(b), item="item_hlvr_health_station_vial")
    s.run(2.0)
    hc = s.host.e("can")
    o = hc.GetOrigin(hc)
    assert (o.x, o.y) == (500, 60)                 # the host's stays where the level put it
    assert s.errors() == {}


def test_weapon_upgrades_on_their_gun_reach_our_avatar_of_them():
    s = world_session()
    g = s.guest
    gun = g.spawn("hlvr_weapon_energygun", origin=(0, 0, 0), model="models/weapons/vr_alyxgun/vr_alyxgun.vmdl")
    sight = g.spawn("reflex_sights", origin=(1, 2, 3), model="models/weapons/vr_alyxgun/vr_alyxgun_attach_shroud.vmdl")
    junk = g.spawn("prop_handpose", origin=(0, 0, 0))
    g.parent(sight, gun)
    g.parent(junk, gun)
    g.hand(1)["_attached"] = gun
    s.run(3.0)
    gu = [m for m in s.messages if m.verb == "w" and m.payload.startswith("gu ")]
    assert gu, "no upgrade message went out"
    n = s.host.lua.eval("""(function()
        local pp = AMP.puppets[2]; local u = pp and pp.gunUp and pp.gunUp[1]
        return u and #u or -1 end)()""")
    assert n == 1
    assert s.host.lua.eval("AMP.puppets[2].gunUp[1][1].model") == "models/weapons/vr_alyxgun/vr_alyxgun_attach_shroud.vmdl"
    assert s.errors() == {}


def test_what_is_mounted_on_their_gun_goes_when_they_leave():
    s = world_session()
    h = s.host
    h.lua.execute("""
        local pp = AMP.puppets[2]
        TEST_PART = SpawnEntityFromTableSynchronous("prop_dynamic_override", { targetname = "amp_pp", model = "models/x.vmdl" })
        pp.upgradeEnts = { false, TEST_PART }""")
    h.exec("amp_rm 2")
    s.run(0.2)
    assert h.lua.eval("IsValidEntity(TEST_PART)") is False
    assert h.errors() in ({}, [])


def test_a_hand_pose_helper_on_our_gun_is_never_sent():
    sc = (Scenario()
          .add("hlvr_weapon_energygun", key="gun", origin=(20, 0, 40), model="models/weapons/vr_alyxgun/vr_alyxgun.vmdl")
          .add("prop_handpose", key="hp", name="Conform Helper", origin=(20, 0, 40)))
    s = Session(sc)
    s.run(0.5)
    g = s.guest
    g.parent(g.e("hp"), g.e("gun"))
    g.fire_output(g.e("hp"), "OnHandPosed")
    s.run(1.0)
    assert not [m for m in s.messages if m.verb == "w" and m.payload.startswith("io ")]
    assert s.errors() == {}


def test_a_hand_pose_helper_out_in_the_world_is_still_sent():
    sc = Scenario().add("prop_handpose", key="hp", name="Conform Helper", origin=(20, 0, 40))
    s = Session(sc)
    s.run(0.5)
    s.guest.fire_output(s.guest.e("hp"), "OnHandPosed")
    s.run(1.0)
    assert [m for m in s.messages if m.verb == "w" and m.payload.startswith("io ")]


# ---- supplies are each player's own (2026-12-14) -----------------------------------------------------
SUPPLIES = [CLIP, PEN, "item_hlvr_crafting_currency_small", "item_hlvr_grenade_frag", "item_hlvr_prop_ammobag"]


def supply_session(cls):
    sc = Scenario().add(cls, key="it", origin=(500, 0, 0), model="models/supply.vmdl").place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(1.0)
    return s


@pytest.mark.parametrize("cls", SUPPLIES)
def test_taking_supplies_leaves_the_others_copy(cls):
    s = supply_session(cls)
    g = s.guest.e("it")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=g.GetEntityIndex(g), item=cls)
    s.guest.fire_event("item_released", userid=2, item=cls, item_name="")
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=cls, item_name="")
    s.run(0.5)
    g.Kill(g)
    s.run(1.5)
    assert s.sent(src=2, kind="pg") == []
    assert s.host.valid(s.host.e("it"))
    s.inject(1, 2, "pg " + s.host.ref_of(s.host.e("it")))     # a stray one (an older build) is ignored
    assert s.host.valid(s.host.e("it"))
    assert s.errors() == {}


@pytest.mark.parametrize("cls", SUPPLIES)
def test_carrying_supplies_does_not_drag_the_others_copy(cls):
    s = supply_session(cls)
    g, h = s.guest.e("it"), s.host.e("it")
    before = s.host.origin(h)
    s.guest.fire_event("physgun_pickup", userid=2, entindex=g.GetEntityIndex(g))
    push_prop(s, s.guest, g, dx=120)
    s.run(3.0)
    assert s.sent(src=2, kind="p") == [] and s.sent(src=2, kind="pr") == []
    s.inject(1, 2, "p %s 900 0 20 0 0 0" % s.host.ref_of(h))
    s.run(0.3)
    assert s.host.origin(h) == before and not s.host.frozen(h)
    assert s.errors() == {}


def test_a_supply_crate_smashed_by_one_player_breaks_for_both():
    """Taken away without breaking, the other player would never get what their crate drops."""
    s = supply_session("item_item_crate")
    h = s.host.e("it")
    g = s.guest.e("it")
    g.Kill(g)
    s.run(1.0)
    assert len(fired_inputs(s.host, h, "Break")) == 1
    assert s.sent(src=1, kind="bk") == [] and s.sent(src=1, kind="pg") == []
    assert s.errors() == {}


# ---- grenades: the others see a stand-in and the explosion ---------------------------------------------
FRAG, XEN = "item_hlvr_grenade_frag", "item_hlvr_grenade_xen"
FRAG_BOOM = "particles/entity/env_explosion/explosion_grenade.vpcf"
XEN_BOOM = "particles/entity/env_explosion/explosion_xen_grenade.vpcf"


def stand_ins(game):
    return [e for e in game.lua.globals().Entities.FindAllByClassname(None, "prop_dynamic_override").values()
            if "grenade" in (e.GetModelName(e) or "")]


def grenade_session(cls):
    sc = Scenario().add(cls, key="nade", origin=(500, 0, 40), model="models/nade.vmdl").place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(0.5)
    g = s.guest.e("nade")
    hx, hy, hz = s.guest.origin(s.guest.hand(1))
    s.guest.set_origin(g, (hx, hy, hz))
    s.guest.fire_event("physgun_pickup", userid=2, entindex=g.GetEntityIndex(g))
    s.guest.fire_event("item_pickup", userid=2, item=cls, item_name="", wasparentedto=0)
    s.run(0.3)
    return s, g


def throw(s, g, dx=400):
    x, y, z = s.guest.origin(g)
    s.guest.fire_event("item_released", userid=2, item=g.GetClassname(g), item_name="")
    for i in range(15):
        s.guest.set_origin(g, (x + dx * (i + 1) / 15, y, z))
        s.step()


def test_an_armed_grenade_is_shown_to_the_other_player_and_explodes_there():
    s, g = grenade_session(FRAG)
    assert s.sent(src=2, kind="gn") == []                  # only held: nothing yet
    s.guest.fire_event("player_armed_grenade", userid=2)
    s.run(0.3)
    assert len(stand_ins(s.host)) == 1                     # in their hand
    throw(s, g)
    s.run(0.3)
    (ghost,) = stand_ins(s.host)
    assert abs(s.host.origin(ghost)[0] - s.guest.origin(g)[0]) < 5
    own = s.host.e("nade")
    assert s.host.origin(own) == (500, 0, 40)              # the host's own grenade isn't touched
    g.Kill(g)
    s.run(0.3)
    assert len(s.sent(src=2, kind="gx")) == 1
    assert stand_ins(s.host) == []
    assert list(s.host.F.particles.values()).count(FRAG_BOOM) == 1
    assert "Grenade.Explode" in [x[1] for x in s.host.F.sounds.values()]
    assert s.host.valid(own)
    assert s.sent(src=1, kind="gn") == [] and s.sent(src=1, kind="gx") == []     # no echo
    assert s.errors() == {}


def test_a_thrown_xen_grenade_is_shown_without_an_armed_event():
    s, g = grenade_session(XEN)
    throw(s, g)
    s.run(0.2)
    assert len(stand_ins(s.host)) == 1
    g.Kill(g)
    s.run(0.2)
    assert XEN_BOOM in list(s.host.F.particles.values())
    assert s.errors() == {}


def test_a_grenade_put_away_or_never_thrown_makes_no_explosion():
    s, g = grenade_session(FRAG)
    s.guest.fire_event("item_released", userid=2, item=FRAG, item_name="")
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=FRAG, item_name="")
    s.run(0.5)
    g.Kill(g)
    s.run(0.5)
    assert s.sent(src=2, kind="gn") == [] and s.sent(src=2, kind="gx") == []
    assert s.errors() == {}


def test_a_thrown_dud_is_forgotten():
    s, g = grenade_session(XEN)
    throw(s, g)
    s.run(13)
    assert stand_ins(s.host) == []
    g.Kill(g)
    s.run(0.5)
    assert s.sent(src=2, kind="gx") == []
    assert s.errors() == {}


def test_a_grenade_we_never_held_is_not_sent():
    """One a soldier threw: each world has its own."""
    s = world_session()
    g = s.guest.spawn(FRAG, origin=(900, 0, 40), model="models/nade.vmdl")
    s.run(0.5)
    throw(s, g, dx=-300)
    g.Kill(g)
    s.run(0.5)
    assert s.sent(src=2, kind="gn") == [] and s.sent(src=2, kind="gx") == []


def test_a_stand_in_goes_when_its_player_falls_silent_and_they_are_capped():
    s = world_session()
    for i in range(1, 40):
        s.inject(1, 2, "gn %d 1 100 0 50 0 0 0" % i)
    s.inject(1, 2, "gn 50 7 100 0 50 0 0 0")               # no such kind
    s.run(0.2)
    assert len(stand_ins(s.host)) == 6
    s.run(2.5)
    assert stand_ins(s.host) == []
    assert s.errors() == {}


# ---- fixes from the second review (2026-12-14) ---------------------------------------------------------
def test_a_frag_dropped_or_tossed_without_arming_is_not_shown():
    s, g = grenade_session(FRAG)
    throw(s, g)
    g.Kill(g)
    s.run(0.5)
    assert s.sent(src=2, kind="gn") == [] and s.sent(src=2, kind="gx") == []


def test_a_xen_grenade_dropped_or_pulled_by_the_gloves_is_not_shown():
    s, g = grenade_session(XEN)
    x, y, z = s.guest.origin(g)
    s.guest.fire_event("item_released", userid=2, item=XEN, item_name="")
    for i in range(1, 16):                                 # straight down, fast
        s.guest.set_origin(g, (x, y, z - 20 * i))
        s.step()
    s.run(1.0)
    s.guest.set_origin(g, (x + 400, y, z))                 # lying far off...
    s.run(1.0)
    for i in range(1, 16):                                 # ...and pulled back to the hand
        s.guest.set_origin(g, (x + 400 - 400 * i / 15, y, z))
        s.step()
    g.Kill(g)
    s.run(0.5)
    assert s.sent(src=2, kind="gn") == [] and s.sent(src=2, kind="gx") == []
    assert s.errors() == {}


def test_a_grenade_replaced_as_it_is_armed_is_not_an_explosion():
    s, g = grenade_session(FRAG)
    s.guest.fire_event("player_armed_grenade", userid=2)
    s.run(0.2)
    g.Kill(g)
    s.run(0.3)
    assert s.sent(src=2, kind="gx") == []


def test_an_armed_grenade_with_a_leftover_pocket_mark_still_explodes_over_there():
    s, g = grenade_session(FRAG)
    s.guest.fire_event("player_armed_grenade", userid=2)
    g.Attribute_SetIntValue(g, "amp_held", 2)
    s.run(1.5)
    g.Kill(g)
    s.run(0.3)
    assert len(s.sent(src=2, kind="gx")) == 1


def test_one_player_cannot_flood_explosions():
    s = world_session()
    for i in range(1, 60):
        s.inject(1, 2, "gx %d 1 100 0 50" % i)
    s.run(0.2)
    booms = list(s.host.F.particles.values()).count(FRAG_BOOM)
    assert 1 <= booms <= 7
    s.run(3.0)
    s.inject(1, 2, "gx 70 1 100 0 50")                     # and it recovers
    s.run(0.2)
    assert list(s.host.F.particles.values()).count(FRAG_BOOM) == booms + 1


def test_a_teleport_that_does_not_hold_is_tried_again():
    s = world_session()
    s.run(0.5)
    tries = 0
    s.guest.A.MovePlayer(s.guest.player, s.guest.lua.eval("Vector(2000, 0, 0)"))
    for _ in range(8):
        if abs(s.guest.origin(s.guest.player)[0] - 2000) < 1:
            tries += 1
            s.guest.teleport_player((0, 0, 0))             # back to where they were falling
        s.run(0.25)
    assert tries == 4                                      # the first, and three more
    assert s.errors() == {}


def test_a_safe_spot_from_before_a_load_is_forgotten():
    s = world_session()
    s.guest.F.floor = 0
    s.run(1.0)
    assert s.guest.A.safePos is not None
    s.guest.F.floor = None
    s.guest.load_mod()
    assert s.guest.A.safePos is None and s.guest.A.nextFallCheck == 0


def test_a_long_drop_with_ground_below_is_left_alone():
    s = world_session()
    s.guest.F.floor = 0
    s.run(1.0)
    s.guest.F.floor = -1500                                # a deep shaft with a bottom
    for k in range(1, 9):
        s.guest.teleport_player((600, 0, -150 * k))
        s.run(0.26)
    assert s.guest.origin(s.guest.player)[2] == -1200
    assert s.errors() == {}


def test_pocketing_something_they_were_moving_does_not_push_it():
    sc = Scenario().add(SHARED, key="it", origin=(500, 0, 40), model="models/it.vmdl").place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(0.5)
    e = s.guest.e("it")
    s.inject(2, 1, "p %s 505 0 40 0 0 0" % s.host.ref_of(s.host.e("it")))
    s.run(0.1)
    assert s.guest.frozen(e)
    s.guest.set_velocity(e, (5, 0, 0))
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=SHARED, item_name="")
    assert e.Attribute_GetIntValue(e, "amp_held", 0) == 2
    assert not s.guest.frozen(e)
    assert tuple(e._vel[k] for k in "xyz") == (5, 0, 0)


def test_audit_tries_only_count_in_a_row():
    s = world_session()
    s.run(1.0)
    crate = s.guest.e("crate")
    ref = s.host.ref_of(s.host.e("crate"))
    for i in range(5):
        x = 600 + 40 * i                                   # a new place each time, and it stays there
        for _ in range(2):
            s.inject(2, 1, "pa %s %d 0 80 0 0 0" % (ref, x))
            s.run(5.0)
        assert abs(s.guest.origin(crate)[0] - x) < 1


def test_the_debug_log_does_not_stamp_what_it_looks_up():
    s = Session(Scenario(), cmdline=["-ampdebug"])
    s.run(0.5)
    e = s.host.spawn(PROP, origin=(3000, 0, 20), model="models/new.vmdl")
    s.inject(1, 2, "nh abc@3000,0,20 5")                   # only the host may say this: looked up for the log, then dropped
    assert s.host.A.World.info[e] is None


def test_a_smashed_crate_is_broken_once_when_both_messages_come():
    sc = Scenario().add("item_item_crate", key="box", origin=(500, 0, 20), model="models/box.vmdl")
    sc.place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(0.5)
    ref = s.host.ref_of(s.host.e("box"))
    s.inject(2, 1, "bk " + ref)
    s.inject(2, 1, "pg " + ref)
    assert len(list(s.guest.F.pending.values())) == 1      # one Break on its way, not two
    s.run(0.5)
    assert not s.guest.valid(s.guest.e("box"))
    assert s.sent(src=2, kind="bk") == [] and s.sent(src=2, kind="pg") == []
    assert s.errors() == {}


# ---- lifts (names and places from the map data) ------------------------------------------------------
STATION = "a3_station_street"


def station(host=(851, 1928, -200), guest=(851, 1928, -200)):
    """The station's lift: cab at the bottom, its two buttons inside, one call button beside the shaft."""
    sc = Scenario(STATION)
    pre = "2_8127_elev_"
    sc.add("func_tracktrain", key="lift", name=pre + "base_ent", origin=(848, 1928, -200))
    sc.add("trigger_multiple", key="in", name=pre + "trigger_player_inside", origin=(851, 1928, -132),
           mins="-48 -48 -64", maxs="48 48 48")
    sc.add("func_physical_button", key="up", name=pre + "button_floor_2", origin=(891, 1889, -146))
    sc.add("func_physical_button", key="down", name=pre + "button_floor_1", origin=(891, 1889, -152))
    sc.add("func_physical_button", key="call", name=pre + "button_floor_2_call", origin=(906, 1884, 112))
    sc.place_player("host", host).place_player("guest", guest)
    s = Session(sc)
    for g in (s.host, s.guest):
        for k in ("in", "up", "down"):
            g.parent(g.e(k), g.e("lift"))
        for k in ("up", "call"):
            g.record_output(g.e(k), "OnPressed")
    s.run(1.0)
    return s


def lift_to(game, z):
    """(the fake engine doesn't move children with their parent)"""
    game.set_origin(game.e("lift"), (848, 1928, z))
    game.set_origin(game.e("in"), (851, 1928, z + 68))


def pressed(game, key):
    return len(game.outputs_fired(game.e(key), "OnPressed"))


def test_a_lift_goes_for_both_when_both_are_aboard():
    s = station()
    s.host.fire_output(s.host.e("up"), "OnPressed")
    s.run(0.5)
    assert pressed(s.guest, "up") == 1
    assert s.errors() == {}


def test_a_lift_does_not_leave_without_us():
    s = station(guest=(600, 1928, -200))
    s.host.fire_output(s.host.e("up"), "OnPressed")
    s.run(0.5)
    assert pressed(s.guest, "up") == 0
    s.guest.teleport_player((851, 1928, -200))             # we step in and press it ourselves: it's ours to ride
    s.run(0.5)
    s.guest.fire_output(s.guest.e("up"), "OnPressed")
    s.run(0.5)
    assert pressed(s.guest, "up") == 1
    assert s.errors() == {}


def test_a_lift_called_from_outside_comes_for_everyone():
    s = station(host=(906, 1850, 64), guest=(600, 1928, -200))
    s.host.fire_output(s.host.e("call"), "OnPressed")
    s.run(0.5)
    assert pressed(s.guest, "call") == 1


def test_going_to_them_sends_the_lift_they_took():
    s = station(guest=(600, 1928, -200))
    s.host.fire_output(s.host.e("up"), "OnPressed")
    s.run(0.5)
    assert pressed(s.guest, "up") == 0
    s.guest.A.TeleportNear(600, 1800, 64)
    s.run(1.0)
    assert pressed(s.guest, "up") == 1
    assert s.errors() == {}


def test_going_to_someone_up_in_their_lift_lands_in_our_own_cab():
    s = station(guest=(600, 1928, -200))
    lift_to(s.host, 64)   # theirs is up, with them in it
    s.host.teleport_player((851, 1928, 64))
    s.run(1.0)
    s.guest.A.TeleportNear(851, 1928, 64)
    s.run(1.0)
    x, y, z = s.guest.origin(s.guest.player)
    assert abs(x - 851) < 60 and abs(y - 1928) < 60 and abs(z + 200) < 10
    assert s.errors() == {}


def test_a_rider_is_shown_standing_in_our_cab():
    """Their lift is 20 units ahead of ours: the avatar stands on our floor, not 20 above it."""
    s = station()
    for i in range(60):
        z = -200 + i
        lift_to(s.host, z)
        s.host.teleport_player((851, 1928, z))
        lift_to(s.guest, z - 20)
        s.step()
        if i > 40:
            pp = s.guest.A.puppets[1]
            assert abs(pp.renderPos.z - (z - 20)) < 4
    assert s.errors() == {}


def test_a_rider_whose_lift_left_is_shown_where_they_are():
    s = station(guest=(600, 1928, -200))
    lift_to(s.host, 64)
    s.host.teleport_player((851, 1928, 64))
    s.run(1.5)
    assert abs(s.guest.A.puppets[1].renderPos.z - 64) < 4


def test_quick_presses_of_a_held_lift_control_all_arrive():
    sc = Scenario("a4_c17_water_tower")
    sc.add("func_tracktrain", key="crane", name="mover_crane_3", origin=(2432, 5840, 128))
    sc.add("func_physical_button", key="up", name="lift_button_up", origin=(2714, 5930, -26))
    sc.place_player("host", (2700, 5900, -60)).place_player("guest", (2700, 5960, -60))
    s = Session(sc)
    for o in ("OnIn", "OnOut"):
        s.guest.record_output(s.guest.e("up"), o)
    s.run(1.0)
    for _ in range(4):
        s.host.fire_output(s.host.e("up"), "OnIn")
        s.run(0.25)
        s.host.fire_output(s.host.e("up"), "OnOut")
        s.run(0.25)
    assert len(s.guest.outputs_fired(s.guest.e("up"), "OnIn")) == 4
    assert len(s.guest.outputs_fired(s.guest.e("up"), "OnOut")) == 4
    assert s.sent(src=2, kind="io") == []                  # no echo
    # it stopped a little away from theirs: ours is put where theirs is
    for i in range(1, 11):
        s.host.set_origin(s.host.e("crane"), (2432, 5840, 128 + 5 * i))
        s.guest.set_origin(s.guest.e("crane"), (2432, 5840, 128 + 4.4 * i))
        s.step()
    s.run(2.0)
    assert abs(s.guest.origin(s.guest.e("crane"))[2] - 178) < 0.2
    assert s.errors() == {}


# ---- barnacles ---------------------------------------------------------------------------------------
def barnacle_session():
    sc = Scenario().add("npc_barnacle", key="b", origin=(480, 0, 200), health=35)
    sc.add("npc_barnacle", key="far", origin=(900, 0, 200), health=35)
    sc.place_player("host", (300, 0, 0)).place_player("guest", (480, 10, 0))
    s = Session(sc)
    s.run(1.0)
    return s


def notes(game):
    return [f["text"] for f in game.A.feed.values()]


def test_the_others_hear_who_a_barnacle_caught_and_when_they_are_free():
    s = barnacle_session()
    s.guest.fire_event("player_grabbed_by_barnacle", userid=2)
    s.run(0.3)
    (m,) = s.sent(src=2, kind="bg")
    assert m.payload.split()[1] == s.guest.ref_of(s.guest.e("b"))
    assert any("caught by a barnacle" in n for n in notes(s.host))
    s.guest.fire_event("player_released_by_barnacle", userid=2)
    s.run(0.3)
    assert any("is free" in n for n in notes(s.host))
    assert s.errors() == {}


@pytest.mark.parametrize("caught", ["host", "guest"])
def test_killing_the_barnacle_in_one_world_frees_the_player_in_the_other(caught):
    s = barnacle_session()
    held, rescuer = (s.guest, s.host) if caught == "guest" else (s.host, s.guest)
    s.host.teleport_player((480, -10, 0))
    held.fire_event("player_grabbed_by_barnacle", userid=1)
    s.run(0.3)
    b = rescuer.e("b")
    b.SetHealth(b, 0)
    rescuer.fire_event("entity_killed", entindex_killed=b.GetEntityIndex(b))
    s.run(1.5)
    h = held.e("b")
    assert not held.valid(h) or not h.IsAlive(h)
    assert "LetGo" in [f["input"] for f in held.F.fired.values()]
    assert held.valid(held.e("far"))
    assert s.errors() == {}


def test_a_barnacle_already_dead_here_is_killed_there():
    s = barnacle_session()
    b = s.host.e("b")
    b.SetHealth(b, 0)                                       # (its death never reached the guest)
    s.guest.fire_event("player_grabbed_by_barnacle", userid=2)
    s.run(1.5)
    g = s.guest.e("b")
    assert not s.guest.valid(g) or not g.IsAlive(g)


# ---- fixes from the third review (2026-12-14) ----------------------------------------------------------
def test_being_aboard_works_when_the_trigger_gives_no_size():
    """Most cab triggers start disabled: the engine may not report their bounds."""
    s = station()
    for g in (s.host, s.guest):
        for k in ("_mins", "_maxs"):
            g.e("in")[k] = g.lua.eval("Vector(0, 0, 0)")
    s.host.fire_output(s.host.e("up"), "OnPressed")
    s.run(0.5)
    assert pressed(s.guest, "up") == 1
    s.guest.teleport_player((600, 1928, -200))
    s.run(4.0)
    s.host.fire_output(s.host.e("up"), "OnPressed")
    s.run(0.5)
    assert pressed(s.guest, "up") == 1                     # outside: it stays
    assert s.errors() == {}


def test_a_lift_they_took_and_brought_back_is_not_sent_later():
    s = station(guest=(600, 1928, -200))
    s.host.fire_output(s.host.e("up"), "OnPressed")
    s.run(0.5)
    for z in (64, -200):
        lift_to(s.host, z)
        s.host.teleport_player((851, 1928, z))
        s.run(1.5)
    s.guest.A.TeleportNear(600, 1800, -200)
    s.run(1.0)
    assert pressed(s.guest, "up") == 0
    assert s.errors() == {}


def hotel_lift(guest):
    """The hotel street's lift: a hand-worked door whose button unlocks once it's shut."""
    sc = Scenario("a3_hotel_street")
    sc.add("func_tracktrain", key="lift", name="elev_base_ent", origin=(2450, -862, 708))
    sc.add("trigger_multiple", key="in", name="trigger_player_on_elev_2", origin=(2454, -862, 776),
           mins="-40 -40 -60", maxs="40 40 40")
    sc.add("func_button", key="button", name="elev_button_elevator", origin=(2436, -818, 751))
    sc.add("prop_animinteractable", key="door", name="elev_anim_door", origin=(2416, -844, 700))
    sc.add("logic_playerproxy", key="proxy", name="substation_player_proxy", origin=(2400, -800, 700))
    sc.place_player("host", (2454, -862, 708)).place_player("guest", guest)
    s = Session(sc)
    s.guest.record_output(s.guest.e("door"), "OnCompletionA_Forward")
    s.run(1.0)
    return s


def test_a_lift_left_behind_can_still_save_and_keeps_its_door():
    s = hotel_lift(guest=(2200, -862, 708))
    s.host.fire_output(s.host.e("button"), "OnPressed")
    s.run(0.5)
    fired = [f["input"] for f in s.guest.F.fired.values()]
    assert "Press" not in fired and "SetEnableSaving" in fired
    s.host.fire_output(s.host.e("door"), "OnCompletionA_Forward")      # they open theirs at the bottom
    s.run(0.5)
    assert s.guest.outputs_fired(s.guest.e("door"), "OnCompletionA_Forward") == []
    assert s.errors() == {}


def test_the_cab_door_is_shared_while_the_lifts_are_together():
    s = hotel_lift(guest=(2200, -862, 708))
    s.host.fire_output(s.host.e("door"), "OnCompletionA_Forward")
    s.run(0.5)
    assert len(s.guest.outputs_fired(s.guest.e("door"), "OnCompletionA_Forward")) == 1


def test_a_late_echo_of_a_held_control_is_not_sent_back():
    sc = Scenario("a4_c17_water_tower")
    sc.add("func_tracktrain", key="crane", name="mover_crane_3", origin=(2432, 5840, 128))
    sc.add("func_physical_button", key="up", name="lift_button_up", origin=(2714, 5930, -26))
    sc.place_player("host", (2700, 5900, -60)).place_player("guest", (2700, 5960, -60))
    s = Session(sc)
    s.run(1.0)
    # (the fake's hooks run at once: hold the echo back, as the engine may)
    s.guest.lua.execute("AMP_REAL = AMP.World.OnLocalOutput; AMP.World.OnLocalOutput = function() end")
    s.host.fire_output(s.host.e("up"), "OnIn")
    s.run(0.5)
    s.guest.lua.execute("AMP.World.OnLocalOutput = AMP_REAL")
    s.guest.fire_output(s.guest.e("up"), "OnIn")           # the late echo
    s.run(0.2)
    assert s.sent(src=2, kind="io") == []
    s.guest.fire_output(s.guest.e("up"), "OnIn")           # and then really pressed
    s.run(0.2)
    assert len(s.sent(src=2, kind="io")) == 1


def test_both_garage_platforms_are_found_with_their_own_trigger():
    sc = Scenario("a4_c17_parking_garage")
    sc.add("func_tracktrain", key="elev", name="@elev_base_ent", origin=(0, -128, 538))
    sc.add("trigger_multiple", key="t1", name="trigger_parent_player_to_elevator", origin=(-20, -123, 575))
    sc.add("func_tracktrain", key="beam", name="mover_ufo_beam", origin=(1090, 678, 814))
    sc.add("trigger_multiple", key="t2", name="trigger_parent_player_to_elevator", origin=(1090, 678, 886))
    s = Session(sc)
    s.run(1.0)
    found = list(s.host.A.World.liftList.values())
    trigs = {it["def"]["lift"]: it["trig"] for it in found if not isinstance(it, (str, int, float))}
    assert s.host.same(trigs["@elev_base_ent"], s.host.e("t1"))
    assert s.host.same(trigs["mover_ufo_beam"], s.host.e("t2"))


def test_a_repeated_caught_message_makes_one_note():
    s = barnacle_session()
    ref = s.guest.ref_of(s.guest.e("b"))
    for _ in range(5):
        s.inject(1, 2, "bg %s 1" % ref)
    s.run(0.2)
    assert len([n for n in notes(s.host) if "caught by a barnacle" in n]) == 1


# ---- loading zones and text in VR --------------------------------------------------------------------
def zone_session(**kw):
    sc = Scenario().add("trigger_changelevel", key="exit", origin=(1000, 0, 0), mins="-60 -40 0", maxs="60 40 100")
    sc.place_player("host", (0, 0, 0)).place_player("guest", (0, 50, 0))
    s = Session(sc, **kw)
    for g in (s.host, s.guest):
        g.A.ZONES = None                                    # (not one of this map's real exits)
    s.run(4.0)
    return s


def floor(game, s, pos):
    """The last thing drawn on the floor with the player standing at pos (None: nothing)."""
    game.teleport_player(pos)
    s.run(0.3)
    n = len(game.F.boxes)
    s.run(0.2)
    boxes = list(game.F.boxes.values())
    return boxes[-1] if len(boxes) > n else None


def test_an_exit_is_a_filled_floor_that_fades_in_and_turns_green():
    s = zone_session()
    assert floor(s.host, s, (600, 0, 0)) is None
    far, near = floor(s.host, s, (780, 0, 0)), floor(s.host, s, (900, 0, 0))
    assert 0 < far["a"] < near["a"] < 255
    assert near["r"] > near["g"] > near["b"]                # amber
    assert (near["x"], near["hx"], near["hy"]) == (1000, 60, 40)
    inside = floor(s.host, s, (1000, 0, 0))
    assert inside["g"] > inside["r"]                        # green
    assert s.errors() == {}


def test_an_exit_somebody_waits_in_is_brighter_and_seen_from_further():
    s = zone_session()
    plain = floor(s.host, s, (900, 0, 0))
    zone = next(iter(s.host.A.zones.values()))["id"]
    s.host.exec("amp_zs %s 1 2 Player_1" % zone)
    waited = floor(s.host, s, (900, 0, 0))
    assert waited["a"] > plain["a"]
    assert floor(s.host, s, (600, 0, 0)) is not None
    s.host.exec("amp_zs -")
    assert floor(s.host, s, (600, 0, 0)) is None


def test_the_floor_is_drawn_once_a_tick_so_it_does_not_flicker():
    s = zone_session()
    floor(s.host, s, (900, 0, 0))
    boxes = list(s.host.F.boxes.values())
    assert all(b["dur"] == 0 for b in boxes)
    times = [b["t"] for b in boxes]
    assert len(times) == len(set(times))


def tiles(game, s, pos):
    """Everything drawn on the floor in the last tick, with the player at pos."""
    game.teleport_player(pos)
    s.run(1.5)
    boxes = list(game.F.boxes.values())
    last = boxes[-1]["t"]
    return [b for b in boxes if b["t"] == last]


def test_an_exits_floor_lies_on_the_ground_not_on_whoever_stands_in_it():
    """Session of 2026-12-15: exits' floors floated. The one trace from the middle of the exit hit the player in it."""
    s = zone_session()
    s.host.F.floor = 4
    s.host.F.solid_player = True
    near = tiles(s.host, s, (900, 0, 4))
    assert [(b["z"], b["x"], b["hx"], b["hy"]) for b in near] == [(4, 1000, 60, 40)]      # (flat: one piece)
    inside = tiles(s.host, s, (1000, 0, 4))
    assert [b["z"] for b in inside] == [4]
    assert s.errors() == {}


def test_an_exits_floor_follows_a_step_and_leaves_out_where_there_is_no_ground():
    s = zone_session()
    s.host.F.ground = s.host.lua.eval("""function(x, y)
        if y > 20 then return nil end              -- (nothing under it: a shaft, the far side of a wall)
        return x < 1000 and 0 or 32 end""")
    got = {round(b["z"]): b for b in tiles(s.host, s, (900, 0, 0))}
    assert set(got) == {0, 32}
    assert got[0]["x"] + got[0]["hx"] == pytest.approx(1000) and got[32]["x"] - got[32]["hx"] == pytest.approx(1000)
    assert all(b["y"] + b["hy"] <= 24.1 for b in got.values())  # (to the nearest tile)
    assert s.errors() == {}


def test_a_turned_exit_is_drawn_and_counts_where_it_really_is():
    """Many of the campaign's exits are turned (a3_hotel_*: 270, a3_distillery: 300); their bounds aren't."""
    for yaw, spot in ((270, (1000, -55, 0)), (30, (1047, 27, 0))):
        sc = Scenario().add("trigger_changelevel", key="exit", origin=(1000, 0, 0), mins="-60 -10 0", maxs="60 10 100",
                            angles=(0, yaw, 0))
        sc.place_player("host", (0, 0, 0)).place_player("guest", (0, 50, 0))
        s = Session(sc)
        s.host.A.ZONES = None
        s.run(4.0)
        b = tiles(s.host, s, (1000, -100, 0))[-1]
        if yaw == 270:
            assert (round(b["hx"]), round(b["hy"])) == (10, 60)
        else:
            assert b["dir"] == pytest.approx(30)
        tiles(s.host, s, spot)
        assert s.host.A.myZone is not None
        tiles(s.host, s, (1055, 0, 0) if yaw == 270 else (1000, 40, 0))
        assert s.host.A.myZone is None
        assert s.errors() == {}


def cornered_exit():
    """An exit (940..1060) whose carried part ends at x = 1010."""
    s = zone_session()
    for g in (s.host, s.guest):
        g.lua.execute("AMP.EXIT_VOLUMES = { [AMP.map] = { { 1000, 0, 0, { 1, 0, 1010 }, { -1, 0, -900 } } } }")
        g.A.zoneFloors = g.lua.table()
        g.F.floor = 0
    s.run(4.0)                                              # (the exits are looked up every 3 s)
    return s


def test_only_the_part_of_an_exit_that_carries_your_hands_counts():
    """Session of 2026-12-15: both left a2_drainage from a corner outside the volume that's carried along, and
    arrived without hands."""
    s = cornered_exit()
    drawn = tiles(s.host, s, (900, 0, 0))
    assert drawn and max(b["x"] + b["hx"] for b in drawn) <= 1020
    tiles(s.host, s, (1040, 0, 0))
    assert s.host.A.myZone is None                          # in the exit, but not where it carries you
    tiles(s.host, s, (1000, 0, 0))
    zone = s.host.A.myZone
    assert zone is not None
    s.host.teleport_player((1040, 0, 0))                    # stepped aside just as it goes
    s.host.exec("amp_go %s" % zone)
    assert s.host.origin(s.host.player)[0] == pytest.approx(1000)
    assert s.errors() == {}


def test_an_exit_with_no_ground_in_that_part_counts_as_a_whole():
    s = zone_session()
    h = s.host
    h.lua.execute("AMP.EXIT_VOLUMES = { [AMP.map] = { { 1000, 0, 0, { 1, 0, 1010 }, { -1, 0, -900 } } } }")
    h.F.ground = h.lua.eval("function(x, y) if x < 1012 then return nil end return 0 end")
    h.A.zoneFloors = h.lua.table()
    s.run(4.0)
    tiles(h, s, (1040, 0, 0))
    assert h.A.myZone is not None


def test_the_exit_both_players_lost_their_hands_at():
    s = Session(Scenario(map="a2_drainage"))
    h = s.host
    ok = h.lua.eval("""function(x, y)
        return AMP.Carries({ id = "t", sides = AMP.ExitSides(Vector(1496.604, -1782.531, 112)) }, Vector(x, y, 32)) end""")
    assert not ok(1435.9, -1807.4) and not ok(1406.0, -1840.7)      # where they stood
    assert ok(1528, -1740)


@pytest.mark.parametrize("novr", [False, True])
def test_messages_and_labels_are_only_drawn_without_a_headset(novr):
    s = zone_session(novr=novr)
    s.host.exec("amp_msg 5 Player_2_joined_the_game")
    floor(s.host, s, (1000, 0, 0))
    texts = list(s.host.F.texts.values())
    assert bool(texts) == novr
    if novr:
        assert any("joined the game" in t for t in texts)
    assert s.errors() == {}


# ---- debug log: why nothing happened, and marked moments ----------------------------------------------
def debug_lines(game, word):
    game.drain()
    return [l for l in game.lines if l.startswith("[AMPDBG]") and word in l]


def test_the_log_says_why_an_output_was_not_shared():
    sc = Scenario().add("func_button", key="far", name="far_button", origin=(5000, 0, 0))
    s = Session(sc, cmdline=["-ampdebug"])
    s.run(1.0)
    b = s.guest.e("far")
    for _ in range(5):
        s.guest.fire_output(b, "OnPressed")
        s.run(0.5)
    assert not s.sent(src=2, kind="io")
    assert len(debug_lines(s.guest, "not our doing")) == 1  # (once, not five times)
    assert s.errors() == {}


def test_the_log_says_why_a_message_did_nothing():
    sc = Scenario().add("func_button", key="b", name="a_button", origin=(100, 0, 0))
    s = Session(sc, cmdline=["-ampdebug"])
    s.run(1.0)
    s.inject(1, 2, "io %s OnNoSuchThing" % s.host.ref_of(s.host.e("b")))
    s.inject(1, 2, "tg nowhere@1,2,3 p")
    s.run(0.3)
    assert debug_lines(s.host, "not shared for func_button")
    assert debug_lines(s.host, "not here")
    assert s.errors() == {}


def test_a_marked_problem_logs_what_is_around_without_changing_anything():
    sc = Scenario().add("func_button", key="b", name="a_button", origin=(100, 0, 0))
    sc.add("func_button", key="far", name="far_button", origin=(5000, 0, 0))
    s = Session(sc, cmdline=["-ampdebug"])
    s.run(1.0)
    before = len(s.sent())
    s.host.exec("amp_mark 2 21-04-11.250")
    s.host.exec("amp_info role=host id=1 build=1a2b3c4d")
    s.run(0.3)
    assert debug_lines(s.host, "MARK by player 2 at 21-04-11.250")
    assert debug_lines(s.host, "MARK near: func_button 'a_button'")
    assert not debug_lines(s.host, "MARK near: func_button 'far_button'")
    assert debug_lines(s.host, "build=1a2b3c4d")
    assert len(s.sent()) == before
    assert s.errors() == {}


def test_without_the_debug_log_none_of_it_is_printed():
    s = Session(Scenario().add("func_button", key="far", origin=(5000, 0, 0)))
    s.run(1.0)
    s.guest.fire_output(s.guest.e("far"), "OnPressed")
    s.guest.exec("amp_mark 2 21-04-11.250")
    s.run(0.3)
    assert not debug_lines(s.guest, "")
    assert s.errors() == {}


# ---------------------------------------------------------------------------------------------------
# windows and vent covers opened by hand and climbed through (positions and names from the map data)

VENT = (540.9, -2331.5, -108.9)
VENT_OPEN = (540.9, -2331.5, -68.9)


def vent_session():
    """a1_intro_world: the vent cover slides up without friction; at the top it sets off a trigger that stops its
    motion and lets the player climb through. (The trigger's own connections aren't modelled: see level_opens.)"""
    sc = Scenario(map="a1_intro_world")
    sc.add("prop_physics_override", key="panel", name="[PR#]563_vent_door", origin=VENT,
           model="models/industrial/industrial_vent_cover001.vmdl")
    sc.add("trigger_multiple", key="trig", name="[PR#]563_vent_door_trigger", origin=(541.4, -2331.5, -53.9))
    sc.place_player("host", (500, -2331, -170)).place_player("guest", (480, -2300, -170))
    s = Session(sc)
    s.run(0.5)
    return s


def lift_panel(s, g, pos, freeze):
    """g's player pushes the panel up by hand; at the top the level's trigger fires for it."""
    panel = g.e("panel")
    start = g.origin(panel)
    g.set_velocity(panel, (0, 0, 40))
    for i in range(1, 11):
        g.set_origin(panel, tuple(a + (b - a) * i / 10 for a, b in zip(start, pos)))
        s.run(0.05)
    if freeze:
        panel.DisableMotion(panel)
    g.fire_output(g.e("trig"), "OnStartTouch", activator=panel)
    g.set_velocity(panel, (0, 0, 0))


@pytest.mark.parametrize("opener", ["host", "guest"])
def test_vent_opened_by_either_player_stays_open_for_both(opener):
    s = vent_session()
    me, other = (s.host, s.guest) if opener == "host" else (s.guest, s.host)
    other.record_output(other.e("trig"), "OnStartTouch")
    lift_panel(s, me, VENT_OPEN, True)
    s.run(8.0)                                     # rest, audits
    panel = other.e("panel")
    assert other.frozen(panel)                     # held up there, as the level holds the opener's
    assert abs(other.origin(panel)[2] - VENT_OPEN[2]) < 1
    assert len(other.outputs_fired(other.e("trig"), "OnStartTouch")) == 1     # climbing through is on
    assert me.frozen(me.e("panel"))
    assert len([m for m in s.sent(kind="io")]) == 1
    assert s.errors() == {}


def test_open_vent_is_never_pulled_shut_by_the_other_player():
    s = vent_session()
    lift_panel(s, s.guest, VENT_OPEN, True)
    s.run(1.0)
    panel = s.guest.e("panel")
    ref = s.guest.ref_of(panel)
    for kind in ("p", "pr", "pa"):
        s.inject(2, 1, "%s %s %.1f %.1f %.1f 0.0 0.0 0.0" % ((kind, ref) + VENT))
        s.run(3.5)
        assert abs(s.guest.origin(panel)[2] - VENT_OPEN[2]) < 1, kind
        assert s.guest.frozen(panel), kind
    assert s.errors() == {}


def test_vent_lifted_partway_still_follows_and_falls_like_any_object():
    s = vent_session()
    h, g = s.host.e("panel"), s.guest.e("panel")
    s.host.set_velocity(h, (0, 0, 40))
    for i in range(1, 8):
        s.host.set_origin(h, (VENT[0], VENT[1], VENT[2] + 3 * i))
        s.run(0.05)
    assert s.guest.origin(g)[2] > VENT[2] + 6
    s.host.set_velocity(h, (0, 0, 0))
    s.run(2.0)
    assert not s.guest.frozen(g)
    assert s.sent(kind="io") == []
    assert s.errors() == {}


def sliding_window_session():
    """a3_station_street: a brush window on a slide; the mod doesn't follow brushes as objects."""
    sc = Scenario(map="a3_station_street")
    sc.add("func_physbox", key="panel", name="[PR#]2860_window_sliding1", origin=(1448, -1378, 185), model="maps/w.vmdl")
    sc.add("trigger_multiple", key="trig", name="[PR#]2860_window_sliding_trigger", origin=(1448, -1380, 228))
    sc.place_player("host", (1448, -1420, 130)).place_player("guest", (1400, -1420, 130))
    s = Session(sc)
    s.run(0.5)
    return s


@pytest.mark.parametrize("opener", ["host", "guest"])
def test_sliding_window_opened_by_either_player_opens_for_both(opener):
    s = sliding_window_session()
    me, other = (s.host, s.guest) if opener == "host" else (s.guest, s.host)
    other.record_output(other.e("trig"), "OnStartTouch")
    lift_panel(s, me, (1448, -1378, 225), False)
    me.set_origin(me.e("panel"), (1448, -1378, 229))          # still in the hand: a little further
    s.run(2.0)
    panel = other.e("panel")
    assert abs(other.origin(panel)[2] - 229) < 1
    assert not other.frozen(panel)                            # it can be worked like before
    assert len(other.outputs_fired(other.e("trig"), "OnStartTouch")) == 1
    # shut by hand over there, it stays open here; ours can be shut and opened again ourselves
    me.fire_output(me.e("trig"), "OnEndTouch", activator=me.e("panel"))
    me.set_origin(me.e("panel"), (1448, -1378, 185))
    s.run(2.0)
    assert abs(other.origin(panel)[2] - 229) < 1
    assert s.errors() == {}


def test_panel_touching_its_trigger_at_level_start_is_not_an_opening():
    s = sliding_window_session()
    s.host.fire_output(s.host.e("trig"), "OnStartTouch", activator=s.host.e("panel"))
    s.run(2.0)
    assert s.sent(kind="io") == [] and s.sent(kind="pr") == []
    assert s.errors() == {}


def entry_window_session():
    """a1_intro_world_2: the window into Russell's. A trigger 188 units past it shuts and locks it."""
    sc = Scenario(map="a1_intro_world_2")
    sc.add("prop_animinteractable", key="win", name="[PR#]russell_entry_window", origin=(-1728, 316, 114),
           model="models/interaction/anim_interact/window_apartment/window_apartment.vmdl")
    sc.add("trigger_once", key="trig", name="[PR#]russell_window_trigger", origin=(-1728, 128, 144),
           mins="-32 -32 -64", maxs="32 32 64")
    sc.place_player("host", (-1728, 350, 66)).place_player("guest", (-1700, 380, 66))
    s = Session(sc)
    s.run(0.5)
    return s


def work(s, g, value, release=True):
    win = g.e("win")
    g.fire_output(win, "OnInteractStart")
    for i in range(1, 11):
        win.SetCycle(win, value * i / 10)
        s.run(0.05)
    if release:
        g.fire_output(win, "OnInteractStop")
        s.run(0.2)


def completion(g):
    vals = fired_inputs(g, g.e("win"), "SetCompletionValue")
    return float(vals[-1]) if vals else None


@pytest.mark.parametrize("opener", ["host", "guest"])
@pytest.mark.parametrize("how", ["trigger", "animation"])
def test_window_the_level_shuts_behind_us_stays_open_for_the_other_player(opener, how):
    s = entry_window_session()
    me, other = (s.host, s.guest) if opener == "host" else (s.guest, s.host)
    work(s, me, 1.0)
    s.run(1.0)
    assert completion(other) == 1.0
    win = me.e("win")
    me.teleport_player((-1728, 128, 80))           # in, within the 20 seconds its movement was still ours to send
    if how == "trigger":
        me.fire_output(me.e("trig"), "OnTrigger")
    else:
        win._seq = "choreo_window_close"
    for v in (0.0, 0.3, 0.6, 0.2):
        win.SetCycle(win, v)
        s.run(0.3)
    s.run(2.0)
    assert completion(other) == 1.0
    assert s.errors() == {}


def test_window_shut_behind_us_ignores_the_other_player_opening_theirs():
    s = entry_window_session()
    s.host.teleport_player((-1728, 128, 80))
    s.host.fire_output(s.host.e("trig"), "OnTrigger")
    s.run(0.5)
    win = s.host.e("win")
    s.host.record_output(win, "OnCompletionA_Forward")
    work(s, s.guest, 1.0)
    s.guest.fire_output(s.guest.e("win"), "OnCompletionA_Forward")
    s.run(1.0)
    assert completion(s.host) is None
    assert s.host.outputs_fired(win, "OnCompletionA_Forward") == []
    assert s.errors() == {}


def test_guest_can_open_a_window_the_host_only_tried():
    """The host let go of it a moment ago: it's no longer theirs, so theirs follows the guest's hand."""
    s = entry_window_session()
    work(s, s.host, 0.2)
    s.run(2.0)
    s.guest.e("win").SetCycle(s.guest.e("win"), 0.2)
    work(s, s.guest, 1.0)
    s.run(1.0)
    assert completion(s.host) == 1.0
    assert s.errors() == {}


def test_window_grabbed_while_the_other_lets_go_is_ours_once_they_stop():
    s = entry_window_session()
    work(s, s.host, 0.2)                           # (the guest still follows it for a second)
    win = s.guest.e("win")
    s.guest.fire_output(win, "OnInteractStart")
    s.run(2.0)
    for v in (0.4, 0.7, 1.0):
        win.SetCycle(win, v)
        s.run(0.2)
    s.run(1.0)
    assert completion(s.host) == 1.0
    assert s.errors() == {}


# What devtools/scan_blockers.py found (docs/agent/BLOCKERS.md): single things that open the way, in classes whose
# outputs aren't shared; and shared ones that shut the way in on a player who isn't in yet.
LOOSE = [
    ("a1_intro_world_2", "prop_physics", "621_5007_padlock", "OnTakeDamage"),
    ("a2_pistol", "prop_physics", "9074_rebar", "OnTakeDamage"),
    ("a2_headcrabs_tunnel", "item_hlvr_prop_flashlight", "flashlight", "OnAttachedToHand"),    # (black headcrabs)
    ("a2_train_yard", "prop_physics_override", "combine_console_handle", "OnPhysGunPickup"),
    ("a3_station_street", "trigger_multiple", "control_door_1_lock_trigger", "OnTrigger"),
    ("a3_hotel_underground_pit", "scripted_sequence", "seq_hcr_escape_to_arena", "OnEndSequence"),
    ("a4_c17_tanker_yard", "logic_relay", "19_6766_logic_relay_combine_spawn", "OnTrigger"),   # (soldiers)
    ("a4_c17_water_tower", "func_physbox", "2679_6664_phys_grate_01", "OnDamaged"),
]


def one_thing_session(map, cls, name):
    sc = Scenario(map=map)
    sc.add(cls, key="it", name="[PR#]" + name, origin=(0, 0, 40))
    sc.place_player("host", (1500, 0, 0)).place_player("guest", (1600, 0, 0))      # (shot from far away)
    s = Session(sc)
    s.run(0.5)
    for g in (s.host, s.guest):
        for out in ("OnTakeDamage", "OnPhysGunPickup", "OnTrigger", "OnEndSequence", "OnDamaged", "OnFullyOpen",
                    "OnAttachedToHand"):
            g.record_output(g.e("it"), out)
    return s


@pytest.mark.parametrize("doer", ["host", "guest"])
@pytest.mark.parametrize("map,cls,name,output", LOOSE)
def test_what_opens_the_way_for_one_opens_it_for_both_once(map, cls, name, output, doer):
    s = one_thing_session(map, cls, name)
    me, other = (s.host, s.guest) if doer == "host" else (s.guest, s.host)
    me.fire_output(me.e("it"), output)
    s.run(1.0)
    assert len(other.outputs_fired(other.e("it"), output)) == 1
    s.run(6.0)                                     # well past the checks for repeats
    me.fire_output(me.e("it"), output)
    other.fire_output(other.e("it"), output)       # (the other does it too: nothing comes back)
    s.run(1.0)
    assert len(other.outputs_fired(other.e("it"), output)) == 2
    assert len(me.outputs_fired(me.e("it"), output)) == 2
    assert s.errors() == {}


def van_session(guest_crashed=True):
    """a1_intro_world_2: the crashed van. Putting Russell's headset on triggers a relay that opens the way out; the
    drone flies the headset in, so each game first sees it somewhere else."""
    sc = Scenario(map="a1_intro_world_2")
    sc.add("logic_relay", key="relay", name="[PR#]relay_put_on_headphones", origin=(-1378, 2348, -66))
    sc.place_player("host", (-1368, 2320, -90)).place_player("guest", (-1360, 2310, -90))
    s = Session(sc)
    s.run(0.5)
    sets = {}
    for g, at in ((s.host, (-1373, 2320, 2)), (s.guest, (-1500, 2400, 80))):
        if g is s.host or guest_crashed:
            sets[g.name] = g.spawn("prop_russell_headset", name="[PR#]russell_headset", origin=at)
    s.run(3.0)
    for g in (s.host, s.guest):
        g.record_output(g.e("relay"), "OnTrigger")
    return s, sets


@pytest.mark.parametrize("first", ["host", "guest"])
def test_headset_on_opens_the_van_for_both(first):
    s, _ = van_session()
    me, other = (s.host, s.guest) if first == "host" else (s.guest, s.host)
    me.fire_output(me.e("relay"), "OnTrigger")
    s.run(1.0)
    assert len(other.outputs_fired(other.e("relay"), "OnTrigger")) == 1
    assert s.errors() == {}


def test_headset_on_waits_for_a_player_whose_van_has_not_crashed_yet():
    s, _ = van_session(guest_crashed=False)
    s.host.fire_output(s.host.e("relay"), "OnTrigger")
    s.run(1.0)
    assert s.guest.outputs_fired(s.guest.e("relay"), "OnTrigger") == []
    s.guest.fire_output(s.guest.e("relay"), "OnTrigger")       # later, with their own
    s.run(1.0)
    assert len(s.guest.outputs_fired(s.guest.e("relay"), "OnTrigger")) == 1
    assert s.errors() == {}


def test_grabbing_the_headset_leaves_the_other_players_alone():
    sc = Scenario(map="a1_intro_world_2")
    sc.add("prop_russell_headset", key="set", name="[PR#]russell_headset", origin=(-1373, 2320, -60))
    sc.place_player("host", (-1368, 2320, -90)).place_player("guest", (-1360, 2310, -90))
    s = Session(sc)
    s.run(0.5)
    s.guest.record_output(s.guest.e("set"), "OnPlayerUse")
    before = s.guest.origin(s.guest.e("set"))
    s.host.fire_output(s.host.e("set"), "OnPlayerUse", s.host.player)
    s.host.fire_event("physgun_pickup", entindex=s.host.e("set").GetEntityIndex(s.host.e("set")))
    for i in range(10):
        s.host.set_origin(s.host.e("set"), (-1373 + 4 * i, 2320, -50))
        s.run(0.1)
    s.run(1.0)
    assert s.guest.outputs_fired(s.guest.e("set"), "OnPlayerUse") == []
    assert s.guest.origin(s.guest.e("set")) == before
    assert s.errors() == {}


def test_ordinary_objects_taking_damage_stay_our_own():
    s = one_thing_session("a1_intro_world_2", "prop_physics", "car_windscreen")
    s.host.fire_output(s.host.e("it"), "OnTakeDamage")
    s.run(1.0)
    assert s.guest.outputs_fired(s.guest.e("it"), "OnTakeDamage") == []


def test_a_gate_fully_open_for_one_is_not_locked_shut_for_the_other():
    """a1_intro_world_2's tunnel exit gates lock themselves once fully open."""
    s = one_thing_session("a1_intro_world_2", "prop_door_rotating_physics", "tunnel_exit_gate_left")
    s.host.teleport_player((0, 40, 0))
    s.run(0.2)
    s.host.fire_output(s.host.e("it"), "OnFullyOpen")
    s.run(1.0)
    assert s.guest.outputs_fired(s.guest.e("it"), "OnFullyOpen") == []
    assert s.errors() == {}


@pytest.mark.parametrize("map,cls,name,output,kept", [
    ("a2_drainage", "prop_physics", "3338_2522_padlock", "OnTakeDamage",
     [("func_brush", "3338_clip_brush_for_wheel_backtrack", "Disable")]),
    ("a3_hotel_interior_rooftop", "prop_animinteractable", "room1_lights_circuitbreaker_switch", "OnCompletionB",
     [("logic_relay", "blackcrabarea_entrancedoor_lock_relay", "Disable")]),
    ("a3_c17_processing_plant", "info_hlvr_holo_hacking_plug", "254_16189_locker_hack_plug", "OnPuzzleSuccess",
     [("func_brush", "scanner_return_clip_door", "Disable")]),
    ("a4_c17_water_tower", "hlvr_vault_tractor_beam_console", "tractor_beam_console", "OnConsoleStarted",
     [("func_brush", "platoform_door_clip", "Disable"), ("prop_dynamic", "platform_door", "DisableCollision")]),
])
def test_the_way_in_stays_open_for_whoever_is_not_in_yet(map, cls, name, output, kept):
    sc = Scenario(map=map)
    sc.add(cls, key="it", name="[PR#]" + name, origin=(0, 0, 40))
    for i, (c, n, _) in enumerate(kept):
        sc.add(c, key="k%d" % i, name="[PR#]" + n, origin=(200, 0, 40))
    sc.place_player("host", (30, 0, 0)).place_player("guest", (600, 0, 0))
    s = Session(sc)
    s.run(0.5)
    s.guest.record_output(s.guest.e("it"), output)
    s.host.fire_output(s.host.e("it"), output)
    s.run(1.0)
    assert len(s.guest.outputs_fired(s.guest.e("it"), output)) == 1      # (it still counts for them)
    for i, (_, _, inp) in enumerate(kept):
        assert len(fired_inputs(s.guest, s.guest.e("k%d" % i), inp)) == 1
        assert fired_inputs(s.host, s.host.e("k%d" % i), inp) == []      # whoever did it: as always
    assert s.errors() == {}


# Wheels that turn several times (HK.WINDERS): the players saw the hanging corpse stretch while the other one worked
# the winch, because the wheel's animation (0 to 1, again for every turn) was taken for how far it had come.
WINDERS = [
    ("a2_headcrabs_tunnel", "12712_shotgun_wheel", "12712_hanging_zombie_move_linear", -24, 256, 8),
    ("a2_pistol", "4464_135_interactive_wheel", "4464_139_verticaldoor_movelinear", 384, 90, 4),
    ("a2_drainage", "interactive_wheel", "3338_2787_verticaldoor_movelinear", 32, 90, 3),
    ("a3_distillery", "verticaldoor_wheel", "@verticaldoor", 322, 110, 25),
]


def winch_session(map, wheel, mover, low, way, start):
    sc = Scenario(map=map)
    sc.add("prop_animinteractable", key="wheel", name=wheel, origin=(40, 0, 40))
    sc.add("func_movelinear", key="mover", name=mover, origin=(100, 0, low + way * start))
    sc.place_player("host", (0, 0, 0)).place_player("guest", (20, 20, 0))
    s = Session(sc)
    s.run(0.5)
    return s


def wind(s, g, low, way, turns, a, b, steps=20):
    """g turns its wheel from a to b (0 to 1 of the whole way): the game moves what it winds, and its animation
    starts over with every turn."""
    for i in range(1, steps + 1):
        up = a + (b - a) * i / steps
        g.e("wheel").SetCycle(g.e("wheel"), (up * turns) % 1.0)
        g.e("mover").SetAbsOrigin(g.e("mover"), g.lua.globals().Vector(100, 0, low + way * up))
        s.run(0.05)


@pytest.mark.parametrize("doer", ["host", "guest"])
@pytest.mark.parametrize("map,wheel,mover,low,way,turns", WINDERS)
def test_what_a_wheel_winds_goes_to_the_same_place_for_both(map, wheel, mover, low, way, turns, doer):
    s = winch_session(map, wheel, mover, low, way, 1.0)
    me, other = (s.host, s.guest) if doer == "host" else (s.guest, s.host)
    me.fire_output(me.e("wheel"), "OnInteractStart")
    wind(s, me, low, way, turns, 1.0, 0.3)
    s.run(0.5)
    at = [float(v) for v in fired_inputs(other, other.e("mover"), "SetPosition")]
    assert at and abs(at[-1] - 0.3) < 0.01
    assert all(b <= a + 0.001 for a, b in zip(at, at[1:]))          # all the way down, never yanked back up
    assert abs(float(fired_inputs(other, other.e("wheel"), "SetCompletionValue")[-1]) - 0.3 * turns) < 0.05
    assert s.errors() == {}


def test_a_winch_held_still_holds_the_others_too():
    m = WINDERS[0]
    s = winch_session(*m[:5], 1.0)
    s.host.fire_output(s.host.e("wheel"), "OnInteractStart")
    wind(s, s.host, *m[3:], 1.0, 0.5)
    s.run(4.0)
    g = s.guest
    g.e("mover").SetAbsOrigin(g.e("mover"), g.lua.globals().Vector(100, 0, -24))     # (ours sprang back)
    n = len(fired_inputs(g, g.e("mover"), "SetPosition"))
    s.run(0.5)
    at = fired_inputs(g, g.e("mover"), "SetPosition")
    assert len(at) > n and abs(float(at[-1]) - 0.5) < 0.01
    assert s.errors() == {}


def test_a_door_the_level_shuts_after_the_crank_stays_open_for_the_other():
    m = WINDERS[1]
    s = winch_session(*m[:5], 0.0)
    h, g = s.host, s.guest
    h.fire_output(h.e("wheel"), "OnInteractStart")
    wind(s, h, *m[3:], 0.0, 1.0)
    h.fire_output(h.e("wheel"), "OnInteractStop")
    s.run(2.0)
    h.e("mover").SetAbsOrigin(h.e("mover"), h.lua.globals().Vector(100, 0, 384))     # (within the 20 s it's ours)
    s.run(2.0)
    assert float(fired_inputs(g, g.e("mover"), "SetPosition")[-1]) > 0.99
    assert s.errors() == {}


@pytest.mark.parametrize("wheel,stays", [(0, []), (1, ["4.0000"])])
def test_only_a_door_wound_open_stays_there(wheel, stays):
    """The winch must still go back down once the bar is pulled out; a roller door's crank must not."""
    m = WINDERS[wheel]
    s = winch_session(*m[:5], 0.0)
    h, g = s.host, s.guest
    h.fire_output(h.e("wheel"), "OnInteractStart")
    wind(s, h, *m[3:], 0.0, 1.0)
    s.run(0.5)
    h.fire_output(h.e("wheel"), "OnCompletionA")
    s.run(0.5)
    assert fired_inputs(g, g.e("wheel"), "SetReturnToCompletionAmount") == stays
    assert s.errors() == {}


def late_wheel_session(m):
    """The roller doors' wheels come from templates, after the mod has hooked the level."""
    sc = Scenario(map=m[0])
    sc.add("func_movelinear", key="mover", name=m[2], origin=(100, 0, m[3]))
    sc.place_player("host", (0, 0, 0)).place_player("guest", (20, 20, 0))
    s = Session(sc)
    s.run(3.0)
    wheels = {g.name: g.spawn("prop_animinteractable", name="[PR#]" + m[1], origin=(40, 0, 40)) for g in (s.host, s.guest)}
    return s, wheels


@pytest.mark.parametrize("doer", ["host", "guest"])
def test_a_wheel_the_level_spawns_later_is_followed_too(doer):
    """Session of 2026-12-15, a2_hideout: the guest wound the roller door up; the host's stayed shut."""
    m = WINDERS[1]
    s, wheels = late_wheel_session(m)
    s.run(1.5)
    me, other = (s.host, s.guest) if doer == "host" else (s.guest, s.host)
    me.fire_output(wheels[me.name], "OnInteractStart")
    for i in range(1, 11):
        me.e("mover").SetAbsOrigin(me.e("mover"), me.lua.globals().Vector(100, 0, m[3] + m[4] * i / 20))
        s.run(0.05)
    s.run(0.5)
    at = [float(v) for v in fired_inputs(other, other.e("mover"), "SetPosition")]
    assert at and abs(at[-1] - 0.5) < 0.01
    assert s.errors() == {}


def test_a_door_wound_open_unseen_opens_for_the_other():
    """Taken hold of before it was hooked: only its completion comes over, and ours still has to open."""
    m = WINDERS[1]
    s, wheels = late_wheel_session(m)
    s.run(6.0)
    s.guest.fire_output(wheels["guest"], "OnCompletionA")
    s.run(0.5)
    assert float(fired_inputs(s.host, s.host.e("mover"), "SetPosition")[-1]) == 1.0
    assert fired_inputs(s.host, wheels["host"], "SetReturnToCompletionAmount") == ["4.0000"]
    assert s.errors() == {}


def test_a_winch_finished_unseen_is_left_alone():
    m = WINDERS[0]
    s = winch_session(*m[:5], 0.0)
    s.guest.fire_output(s.guest.e("wheel"), "OnCompletionA")
    s.run(0.5)
    assert fired_inputs(s.host, s.host.e("mover"), "SetPosition") == []         # (it springs back: nothing to keep)
    assert s.errors() == {}


@pytest.mark.parametrize("map,cls,name,output", [
    ("a2_drainage", "prop_physics", "3338_2522_padlock", "OnTakeDamage"),
    ("a2_headcrabs_tunnel", "item_hlvr_prop_flashlight", "flashlight", "OnAttachedToHand"),
    ("a2_headcrabs_tunnel", "logic_relay", "9658_118_powerunit_relay_battery_inserted", "OnTrigger"),
    ("a2_train_yard", "prop_physics_override", "combine_console_handle", "OnPhysGunPickup"),
])
def test_single_things_count_in_a_world_loaded_from_a_save(map, cls, name, output):
    """Session of 2026-12-15: a save carries the hooks (amp_lo and the connection), but the function they call was only
    there in the game that had made them: "unknown ... script function AMP_Loose_OnTakeDamage"."""
    s = Session(Scenario(map=map).place_player("host", (0, 0, 0)).place_player("guest", (20, 20, 0)))
    s.run(0.2)
    things = {}
    for g in (s.host, s.guest):
        e = things[g.name] = g.spawn(cls, name="[PR#]" + name, origin=(60, 0, 40))
        e.Attribute_SetIntValue(e, "amp_lo", 1)
        e.RedirectOutput(e, output, "AMP_Loose_" + output, e)
        g.record_output(e, output)
    s.run(0.5)
    s.guest.fire_output(things["guest"], output)
    s.run(0.5)
    assert len(s.host.outputs_fired(things["host"], output)) == 1
    assert s.errors() == {}


# ---- batteries put in a power unit (HK.SOCKET_RELAY) -------------------------------------------------------
SOCKETS = [
    ("a2_headcrabs_tunnel", "9658_118"), ("a3_c17_processing_plant", "254_2183_1621"), ("a3_distillery", "11578_2131"),
    ("a3_distillery", "11578_2132"), ("a3_distillery", "11578_2133"), ("a3_hotel_interior_rooftop", "2_5851"),
    ("a3_hotel_interior_rooftop", "2_5859"), ("a3_hotel_interior_rooftop", "2_5861"),
    ("a3_hotel_lobby_basement", "12_3451"), ("a3_hotel_lobby_basement", "417_149"),
    ("a3_hotel_underground_pit", "2_518"), ("a4_c17_tanker_yard", "19_6993"), ("a4_c17_zoo", "295_469"),
]


def socket_session(map, unit):
    sc = Scenario(map=map)
    sc.add("logic_relay", key="relay", name="[PR#]%s_powerunit_relay_battery_inserted" % unit, origin=(60, 0, 40))
    sc.add("trigger_lerp_object", key="slot", name="[PR#]%s_powerunit_trigger_battery" % unit, origin=(60, 0, 42))
    sc.add("item_hlvr_prop_battery", key="battery", name="the_battery", origin=(30, 0, 40))
    sc.place_player("host", (0, 0, 0)).place_player("guest", (20, 20, 0))
    s = Session(sc)
    s.run(0.5)
    for g in (s.host, s.guest):
        g.record_output(g.e("relay"), "OnTrigger")
    return s


@pytest.mark.parametrize("map,unit", SOCKETS)
def test_a_battery_in_its_socket_counts_for_both(map, unit):
    """Session of 2026-12-15: the host put the battery in and their door opened; the guest had to do it again."""
    s = socket_session(map, unit)
    h, g = s.host, s.guest
    h.fire_output(h.e("relay"), "OnTrigger", activator=h.e("battery"))
    s.run(1.0)
    fired = g.outputs_fired(g.e("relay"), "OnTrigger")
    assert len(fired) == 1 and fired[0][1] is None       # (the relay kills !activator: never our player)
    assert len(fired_inputs(g, g.e("slot"), "Disable")) == 1
    assert len(h.outputs_fired(h.e("relay"), "OnTrigger")) == 1
    assert not g.valid(g.e("battery"))                   # (used up: none to spare for another socket)
    assert s.errors() == {}


def test_a_battery_the_level_destroys_stays_for_the_other():
    """a2_quarantine_entrance destroys its battery where it mustn't go, and makes a new one."""
    s = socket_session("a2_headcrabs_tunnel", "9658_118")
    s.run(2.0)
    s.host.e("battery").Kill(s.host.e("battery"))
    s.run(1.0)
    assert s.guest.valid(s.guest.e("battery"))
    assert s.errors() == {}


# ---- tripmines: disarmed or set off by one player, for both (HK.mine*) -----------------------------------
MINE = "item_hlvr_weapon_tripmine"
MINE_BOOM = "particles/entity/env_explosion/explosion_tripmine.vpcf"


def mine_session(name="", map="a3_hotel_street", **kw):
    """Two mines 24 apart, as in the processing plant; the host stands at them, the guest further off."""
    sc = Scenario(map=map)
    sc.add(MINE, key="mine", name=name, origin=(40, 0, 40)).add(MINE, key="mine2", name=name, origin=(40, 0, 64))
    sc.place_player("host", (0, 0, 0)).place_player("guest", (600, 0, 0))
    s = Session(sc, **kw)
    s.run(0.5)
    for g in (s.host, s.guest):
        for k in ("mine", "mine2"):
            g.record_output(g.e(k), "OnExplode")
    return s


def alive(g, key):
    return bool(g.lua.globals().IsValidEntity(g.e(key)))


def disarmed(g, key):
    return fired_inputs(g, g.e(key), "DeactivateMine") != [] and fired_inputs(g, g.e(key), "PreventTripping") != []


@pytest.mark.parametrize("doer", ["host", "guest"])
def test_a_mine_disarmed_by_one_is_disarmed_for_both(doer):
    s = mine_session()
    me, other = (s.host, s.guest) if doer == "host" else (s.guest, s.host)
    for out in ("OnPuzzleSuccess", "OnHackSuccess", "OnHackSuccessAnimationComplete"):
        me.fire_output(me.e("mine"), out)
    s.run(1.0)
    assert disarmed(other, "mine") and alive(other, "mine")
    assert not disarmed(other, "mine2")
    assert not disarmed(me, "mine")                          # (nothing comes back)
    assert s.errors() == {}


@pytest.mark.parametrize("doer", ["host", "guest"])
@pytest.mark.parametrize("first", [False, True])
def test_a_mine_set_off_by_one_is_gone_for_both(doer, first):
    s = mine_session()
    me, other = (s.host, s.guest) if doer == "host" else (s.guest, s.host)
    if first:                                                # (disarmed before: theirs to throw or plant again)
        me.fire_output(me.e("mine"), "OnHackSuccess")
        s.run(1.0)
    me.fire_output(me.e("mine"), "OnExplode")
    s.run(1.0)
    assert len(other.outputs_fired(other.e("mine"), "OnExplode")) == 1       # the level's door, its soldiers
    assert not alive(other, "mine") and alive(other, "mine2")
    assert list(other.F.particles.values()).count(MINE_BOOM) == 1
    assert len(me.outputs_fired(me.e("mine"), "OnExplode")) == 1
    assert s.errors() == {}


def test_both_mines_going_off_at_once_takes_no_other_mine():
    """Ours is gone already when theirs is reported: the one next to it must stay."""
    s = mine_session(name="tripwire_room_tripmine")
    ref = s.host.ref_of(s.host.e("mine"))
    s.guest.e("mine").Kill(s.guest.e("mine"))
    s.run(0.5)
    s.inject(1, 2, "io %s OnExplode" % ref)
    s.run(1.0)
    assert alive(s.guest, "mine2") and s.guest.outputs_fired(s.guest.e("mine2"), "OnExplode") == []
    assert s.errors() == {}


def take(s, g, key, to=None):
    """g takes a mine off the wall, and carries it somewhere."""
    mine, hand = g.e(key), list(g.player._hmd._hands.values())[0]
    hand.SetAbsOrigin(hand, mine.GetOrigin(mine))
    g.fire_event("item_pickup", userid=1 if g is s.host else 2, item=MINE, item_name="", wasparentedto=0)
    for i in range(1, 21 if to else 0):
        at = g.lua.globals().Vector(40 + (to[0] - 40) * i / 20, to[1] * i / 20, 40)
        mine._vel = g.lua.globals().Vector(-150, 0, 0)
        mine.SetAbsOrigin(mine, at)
        hand.SetAbsOrigin(hand, at)
        s.run(0.05)


@pytest.mark.parametrize("doer", ["host", "guest"])
@pytest.mark.parametrize("told", [True, False])
def test_taking_and_using_a_disarmed_mine_leaves_the_others_on_the_wall(doer, told):
    s = mine_session()
    me, other = (s.host, s.guest) if doer == "host" else (s.guest, s.host)
    me.fire_output(me.e("mine"), "OnHackSuccess")
    s.run(1.0)
    me.teleport_player((0, 0, 0))
    take(s, me, "mine", to=(-160, 0))
    if not told:                                             # (the pickup event never came)
        me.e("mine").Attribute_SetIntValue(me.e("mine"), "amp_had", 0)
        me.e("mine").Attribute_SetIntValue(me.e("mine"), "amp_held", 0)
    s.run(1.0)
    at = other.e("mine").GetOrigin(other.e("mine"))
    assert (at.x, at.y, at.z) == (40, 0, 40)
    me.fire_output(me.e("mine"), "OnExplode")
    s.run(1.0)
    assert alive(other, "mine")
    assert list(other.F.particles.values()).count(MINE_BOOM) == 1            # seen where it went off
    assert len(other.outputs_fired(other.e("mine"), "OnExplode")) == 1       # what the level hangs on it
    assert len(me.outputs_fired(me.e("mine"), "OnExplode")) == 1
    other.teleport_player((0, 0, 0))                         # then theirs, used as well
    take(s, other, "mine")
    n = list(me.F.particles.values()).count(MINE_BOOM)
    s.run(1.0)
    other.fire_output(other.e("mine"), "OnExplode")
    s.run(1.0)
    assert list(me.F.particles.values()).count(MINE_BOOM) == n + 1
    assert s.errors() == {}


def test_an_armed_mine_on_a_moving_door_is_still_shared():
    """a4_c17_zoo: two mines sit on a door that goes up. Moved isn't taken."""
    s = mine_session(map="a4_c17_zoo")
    for g in (s.host, s.guest):
        g.e("mine").SetAbsOrigin(g.e("mine"), g.lua.globals().Vector(40, 0, 140))
    s.run(0.5)
    s.host.fire_output(s.host.e("mine"), "OnHackSuccess")
    s.run(1.0)
    assert disarmed(s.guest, "mine")
    s.host.fire_output(s.host.e("mine2"), "OnExplode")
    s.run(1.0)
    assert not alive(s.guest, "mine2")
    assert s.errors() == {}


def test_the_hotel_streets_soldiers_come_once():
    s = mine_session()
    relay = "167_18945_bridge_squad_relay_spawn"
    r = s.guest.spawn("logic_relay", name="[PR#]" + relay, origin=(100, 0, 0))
    s.host.fire_output(s.host.e("mine"), "OnHackSuccess")
    s.run(1.0)
    take(s, s.host, "mine", to=(-160, 0))
    s.host.fire_output(s.host.e("mine"), "OnExplode")
    s.run(1.0)
    assert fired_inputs(s.guest, r, "Disable") == [""]
    assert s.errors() == {}


def test_a_disarmed_mine_is_disarmed_again_after_a_load():
    s = mine_session()
    s.host.fire_output(s.host.e("mine"), "OnHackSuccess")
    s.run(1.0)
    g = s.guest
    n = len(fired_inputs(g, g.e("mine"), "DeactivateMine"))
    g.A.World.Start()
    s.run(0.5)
    assert len(fired_inputs(g, g.e("mine"), "DeactivateMine")) == n + 1
    assert fired_inputs(g, g.e("mine2"), "DeactivateMine") == []
    assert s.errors() == {}


def test_a_wheel_whose_door_is_missing_sends_nothing_rather_than_a_wrong_height():
    m = WINDERS[0]
    s = winch_session(*m[:5], 1.0)
    h, g = s.host, s.guest
    h.e("mover").Kill(h.e("mover"))
    s.run(0.2)
    h.fire_output(h.e("wheel"), "OnInteractStart")
    for v in (0.2, 0.6, 0.9, 0.1):
        h.e("wheel").SetCycle(h.e("wheel"), v)
        s.run(0.3)
    assert fired_inputs(g, g.e("mover"), "SetPosition") == []
    s.inject(2, 1, "ai %s 8.0000 5.0000" % g.ref_of(g.e("wheel")))
    s.run(0.5)
    assert float(fired_inputs(g, g.e("mover"), "SetPosition")[-1]) == 1.0
    assert s.errors() == {}


def test_a_mine_we_took_ourselves_stays_ours():
    s = mine_session()
    g = s.guest
    s.host.fire_output(s.host.e("mine"), "OnHackSuccess")
    s.run(1.0)
    g.e("mine").Attribute_SetIntValue(g.e("mine"), "amp_had", 1)
    s.host.fire_output(s.host.e("mine"), "OnExplode")
    s.run(1.0)
    assert alive(g, "mine") and len(g.outputs_fired(g.e("mine"), "OnExplode")) == 1
    assert s.errors() == {}


def test_the_trap_rooms_mines_kill_only_whoever_set_them_off():
    s = mine_session(name="[PR#]270_trip_mine_item_1", map="a3_c17_processing_plant")
    s.host.fire_output(s.host.e("mine"), "OnExplode")
    s.run(1.0)
    assert not alive(s.guest, "mine")
    assert s.guest.outputs_fired(s.guest.e("mine"), "OnExplode") == []
    assert s.errors() == {}


def test_the_socket_on_a_mine_says_which_was_hacked():
    s = mine_session()
    h = s.host
    plug = h.spawn("info_hlvr_holo_hacking_plug", name="31_tripmine_hacking_plug", origin=(40, 0, 60))
    h.A.World.OnLocalOutput("OnHackSuccess", plug, None)
    s.run(1.0)
    assert disarmed(s.guest, "mine2") and not disarmed(s.guest, "mine")
    assert s.errors() == {}


@pytest.mark.parametrize("told", [False, True])
def test_the_games_event_is_enough_when_no_output_comes(told):
    s = mine_session()
    h = s.host
    hand = list(h.player._hmd._hands.values())[0]
    hand.SetAbsOrigin(hand, h.lua.globals().Vector(38, 0, 66))
    if told:
        h.fire_output(h.e("mine"), "OnHackSuccess")
    h.fire_event("tripmine_hacked", userid=1)
    s.run(2.0)
    assert disarmed(s.guest, "mine") is told
    assert disarmed(s.guest, "mine2") is not told
    assert s.errors() == {}


def test_a_mine_they_disarmed_works_again_once_in_our_hand():
    s = mine_session()
    g = s.guest
    s.host.fire_output(s.host.e("mine"), "OnHackSuccess")
    s.run(1.0)
    assert fired_inputs(g, g.e("mine"), "AllowTripping") == []
    g.teleport_player((20, 0, 0))
    hand = list(g.player._hmd._hands.values())[0]
    hand.SetAbsOrigin(hand, g.e("mine").GetOrigin(g.e("mine")))
    g.fire_event("item_pickup", userid=2, item=MINE, item_name="", wasparentedto=0)
    s.run(0.5)
    assert len(fired_inputs(g, g.e("mine"), "AllowTripping")) == 1
    assert s.errors() == {}


# ---- objects flying about (session of 2026-12-15) ----------------------------------------------------
def beside_the_guest():
    """The crate rests beside the guest, out of the host's reach."""
    s = world_session()
    s.host.teleport_player((200, 0, 0))
    s.guest.teleport_player((480, 0, 0))
    s.run(2.0)
    return s


def test_an_object_beside_the_guest_shoved_only_in_the_hosts_game_goes_back():
    """The host's copy of the guest's avatar shoved a crate beside the guest, and the host streamed that to them."""
    s = beside_the_guest()
    h_crate, g_crate = s.host.e("crate"), s.guest.e("crate")
    h0, g0 = s.host.origin(h_crate), s.guest.origin(g_crate)
    push_prop(s, s.host, h_crate, dx=40)
    s.run(3.0)
    assert s.sent(src=1, kind="p") == [] and s.sent(src=1, kind="pr") == []
    assert s.guest.origin(g_crate) == g0
    assert s.host.origin(h_crate) == pytest.approx(h0)
    assert s.errors() == {}


def test_something_that_keeps_shoving_it_does_not_make_it_pop_back_for_ever():
    s = beside_the_guest()
    h_crate = s.host.e("crate")
    for _ in range(5):
        push_prop(s, s.host, h_crate, dx=40)
        s.run(4.0)
    assert s.host.origin(h_crate)[0] > 550
    assert s.errors() == {}


def test_the_host_still_moves_what_is_within_reach_or_in_hand():
    s = beside_the_guest()
    s.host.teleport_player((460, -30, 0))
    s.run(0.5)
    push_prop(s, s.host, s.host.e("crate"), dx=40)
    s.run(1.5)
    assert s.sent(src=1, kind="pr")
    assert s.guest.origin(s.guest.e("crate"))[0] == pytest.approx(560, abs=3)


def test_what_the_guest_put_down_is_audited_where_they_left_it():
    """The host's copy came to lie a little differently, and the audit then moved the guest's crate to match it."""
    s = world_session()
    s.run(1.0)
    push_prop(s, s.guest, s.guest.e("crate"), dx=80)
    s.run(1.5)
    assert s.sent(src=2, kind="pr")
    h_crate = s.host.e("crate")
    s.run(2.0)
    at = s.guest.origin(s.guest.e("crate"))
    s.host.set_origin(h_crate, (at[0] + 5, at[1] + 3, at[2] - 5))      # (tipped over, less than a move)
    s.host.lua.eval("function(e) e:SetAngles(0, 40, 0) end")(h_crate)
    s.run(12.0)
    audits = [m.payload.split() for m in s.sent(src=1, kind="pa")]
    assert audits and all(abs(float(a[2]) - at[0]) < 0.2 and abs(float(a[4]) - at[2]) < 0.2 for a in audits)
    assert s.guest.origin(s.guest.e("crate")) == pytest.approx(at, abs=0.2)
    assert s.host.origin(h_crate) == pytest.approx(at, abs=0.2)
    assert s.errors() == {}


def flying(game, pos, model="models/rubble.vmdl"):
    e = game.spawn(PROP, origin=pos, model=model)
    game.set_velocity(e, (200, 0, 100))
    return e


def test_rubble_first_seen_in_the_air_is_each_games_own():
    s = world_session()
    s.run(3.0)
    hs = [flying(s.host, (520 + 8 * i, 0, 40)) for i in range(3)]
    gs = [flying(s.guest, (524 + 8 * i, 5, 44)) for i in range(3)]
    s.run(1.0)
    before = [s.guest.origin(g) for g in gs]
    for h in hs:
        push_prop(s, s.host, h, dx=90, vel=(200, 0, 100))
    s.run(1.0)
    assert s.sent(kind="p") == []
    assert [s.guest.origin(g) for g in gs] == before


def test_a_single_thing_that_appears_in_the_air_is_still_shared():
    s = world_session()
    s.run(3.0)
    h, g = flying(s.host, (150, 0, 40)), flying(s.guest, (154, 5, 44))
    s.run(1.0)
    push_prop(s, s.host, h, dx=60, vel=(200, 0, 100))
    s.run(1.0)
    assert s.sent(src=1, kind="pr")
    assert s.guest.origin(g)[0] == pytest.approx(210, abs=3)


def test_an_object_that_fell_out_of_the_level_is_not_streamed_for_ever():
    s = world_session()
    s.run(1.0)
    crate = s.host.e("crate")
    x, y, z = s.host.origin(crate)
    s.host.set_velocity(crate, (0, 0, -900))
    for i in range(300):
        s.host.set_origin(crate, (x, y, z - 30 * i))
        s.step()
    sent = len(s.sent(src=1, kind="p"))
    assert 0 < sent < 60
    s.run(3.0)
    assert len(s.sent(src=1, kind="p")) == sent
    assert s.errors() == {}
