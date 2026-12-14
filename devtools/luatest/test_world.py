"""Scenario tests: two fake VR games running the real AlyxMP Lua.

Tests named test_* pass against CURRENT behavior. Tests marked xfail are KNOWN BUGS (finding IDs from
docs/VR_IMPROVEMENT_PLAN.md) written for the CORRECT behavior: when a fix lands they XPASS, and the marker
should then be removed.
"""
import re

import pytest

from harness import Scenario, Session

CLIP = "item_hlvr_clip_energygun"          # a consumable (prefix item_hlvr_clip)
VIAL = "item_healthvial"                   # a consumable: what a wrist pocket would hold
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
    sc = Scenario()
    sc.add(CLIP, key="clip", name="", origin=(500, 0, 0), model="models/props/clip.vmdl")
    sc.add(VIAL, key="vial", origin=(510, 20, 0), model="models/props/vial.vmdl")
    sc.add(PROP, key="crate", origin=(520, -30, 20), model="models/props/crate.vmdl")
    sc.add(PROP, key="barrel", name="the_barrel", origin=(540, 40, 20), model="models/props/barrel.vmdl")
    sc.add("trigger_once", key="trig", name="door_trigger", origin=(480, 0, 0))
    sc.place_player("guest", (480, 0, 0))
    return Session(sc, **kw)


# ---- 1. harness smoke -----------------------------------------------------------------------------
def test_both_games_load_and_say_hello():
    s = world_session()
    for g in s.games.values():
        assert g.errors() == []
        assert g.is_ready()
        hello = [l for l in g.amp_lines("hello")]
        assert hello and hello[0].split()[1] == "4"            # A.PROTO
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
def test_guest_pickup_of_ammo_clip_removes_hosts_copy():
    s = world_session()
    s.run(1.0)                                    # scanItems notes items within 220 of the guest
    assert s.host.valid(s.host.e("clip"))
    s.guest.e("clip").Kill(s.guest.e("clip"))     # the guest's game took it (inventory / backpack)
    run_until(s, lambda: not s.host.valid(s.host.e("clip")))
    assert not s.host.valid(s.host.e("clip"))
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
    s.guest.fire_event("item_pickup", userid=2, item=VIAL, item_name="", wasparentedto=0)
    s.inject(2, 1, "pg " + s.guest.ref_of(v))
    s.run(0.3)
    s.guest.drain()
    dbg = [l for l in s.guest.lines if l.startswith("[AMPDBG]")]
    assert any("event item_pickup" in l for l in dbg)
    assert any(" in 1 pg " in l and "HELD" in l for l in dbg)
    assert not [l for l in s.host.lines if l.startswith("[AMPDBG]")]    # off by default
    assert s.errors() == {}


# ---- 6. C1 (fixed): pocket / hand items survive a remote pickup --------------------------------------
@pytest.mark.parametrize("how", ["pocket_event", "pocket_event_parented", "hand_event"])
def test_C1_pocketed_or_held_item_survives_remote_pickup(how):
    s = world_session()
    s.run(0.5)
    g_vial = s.guest.e("vial")
    ref = s.guest.ref_of(g_vial)
    if how.startswith("pocket_event"):
        s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=VIAL, item_name="")
    else:
        s.guest.fire_event("item_pickup", userid=2, item=VIAL, item_name="", wasparentedto=0)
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
    s.guest.fire_event("item_pickup", userid=2, item=VIAL, item_name="", wasparentedto=0)
    s.guest.fire_event("item_released", userid=2, item=VIAL, item_name="")
    s.inject(2, 1, "pg " + s.guest.ref_of(v))
    s.run(0.3)
    assert not s.guest.valid(v)


def test_item_stays_protected_from_pocket_back_to_hand():
    """Pocketed, then taken out into the hand: still protected; let go: shared again."""
    s = world_session()
    s.run(0.5)
    v = s.guest.e("vial")
    ref = s.guest.ref_of(v)
    s.guest.fire_event("item_pickup", userid=2, item=VIAL, item_name="", wasparentedto=0)
    s.guest.fire_event("item_released", userid=2, item=VIAL, item_name="")
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=VIAL, item_name="")
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 2
    s.guest.fire_event("player_removed_item_from_itemholder", userid=2, item=VIAL)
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
    near = s.guest.spawn(VIAL, origin=(494, 12, 40), model="models/props/vial.vmdl")   # right at the hand
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.fire_event("physgun_pickup", userid=2, entindex=v.GetEntityIndex(v))
    s.guest.fire_event("item_pickup", userid=2, item=VIAL, item_name="", wasparentedto=0)
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 1
    assert near.Attribute_GetIntValue(near, "amp_held", 0) == 0


def test_pocketed_item_is_the_one_just_let_go_of():
    s = world_session()
    near = s.guest.spawn(VIAL, origin=(494, 12, 40), model="models/props/vial.vmdl")
    s.run(0.5)
    v = s.guest.e("vial")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=v.GetEntityIndex(v), item=VIAL)
    s.guest.fire_event("item_released", userid=2, item=VIAL, item_name="")
    s.guest.fire_event("player_stored_item_in_itemholder", userid=2, item=VIAL, item_name="")
    assert v.Attribute_GetIntValue(v, "amp_held", 0) == 2
    assert near.Attribute_GetIntValue(near, "amp_held", 0) == 0


BATTERY = "item_hlvr_prop_battery"         # a quest item: everyone gets their own copy


def test_glove_pulled_item_is_reported_even_though_the_scan_never_saw_it_near_us():
    sc = Scenario().add(CLIP, key="far_clip", origin=(480, 700, 0), model="models/props/clip.vmdl")
    sc.place_player("guest", (480, 0, 0))
    s = Session(sc)
    s.run(0.5)
    c = s.guest.e("far_clip")
    s.guest.fire_event("grabbity_glove_catch", userid=2, entindex=c.GetEntityIndex(c), item=CLIP)
    s.guest.teleport_player((480, -700, 0))       # wherever we are when it goes into the backpack
    c.Kill(c)
    run_until(s, lambda: not s.host.valid(s.host.e("far_clip")))
    assert not s.host.valid(s.host.e("far_clip"))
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
    s.guest.fire_event("item_pickup", userid=2, item=VIAL, item_name="", wasparentedto=0)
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
