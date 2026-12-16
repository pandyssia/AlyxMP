# What can block a player, and who opens it

What `devtools/scan_blockers.py` found across the campaign, gone through on 2026-12-15 by reading the map data. The
script starts from everything that can stand in a player's way (solid brushes, doors, climb-through spots, movers,
locked levers and buttons), traces back what opens and shuts it, and compares that with what the mod shares.

`python -I devtools\scan_blockers.py "<HL:Alyx>\game\hlvr\maps"` (a minute or two) prints only what isn't handled in
world.lua and isn't listed here: **a clean run prints nothing but counts**. Run it after a game update or a change to
what's shared. It reads the names in the first column of the tables below (`*` matches anything), under the map's
heading. A name listed here is hidden whatever its cause, so look at `--reviewed` after changing what's shared.

Everything here comes from the wiring, not from playing: "fine" means nothing in the level's logic leaves a player
stuck.

## Fixed

**Opened for one player only** (`HK.LOOSE`): now counts for both, once, from any distance.

| Map | What | Without it |
|---|---|---|
| a1_intro_world_2, a2_drainage, a2_headcrabs_tunnel, a2_pistol, a2_quarantine_entrance (2), a3_c17_processing_plant, a3_hotel_interior_rooftop, a4_c17_water_tower | padlocks whose door is unlocked by `OnTakeDamage` (9 doors) | The padlock broke in both games (`bk`), the door was unlocked in the shooter's only: the other had a locked door and no padlock. In a1_intro_world_2 it also starts the scene that ends the level |
| a1_intro_world_2 | `relay_put_on_headphones`: Russell's headset goes on in the crashed van, which opens it | The van opened for that player only, while *grabbing* the headset was shared: the other's drone was told its headset was gone (`bHeadsetGrabbed`), though they still needed it. The user remembers being stuck here. Now grabbing it isn't shared, and one headset on lets both out; a player whose van hasn't crashed yet does it themselves |
| a2_pistol | `9074_rebar`, `9075_rebar` shot off the train doors | Pulling them out was shared (the constraint's `OnBreak`), shooting only from nearby |
| a2_train_yard | `combine_console_handle` pulled out | The control room's forcefield, which putting the tank in puts up for both, came down for one |
| a3_station_street | `control_door_1/2_lock_trigger` (keycards) | Depended on the copy of the card touching the copy of the lock |
| a3_hotel_underground_pit | `seq_hcr_escape_to_arena` (the first reviver flees) | Its door unlocked, and the arena was readied, only where the scene ran |
| a4_c17_water_tower | `2679_6664/6665_phys_grate_01` shot loose | Loose for the shooter only (and brushes aren't synced) |

**Shut in front of a player who isn't in yet** (`HK.KEEP_OPEN`): replayed for the other player, but the way in stays open.

| Map | What sets it off | What it shut |
|---|---|---|
| a2_drainage | shooting `3338_2522_padlock` | a clip across the way back from the valve |
| a3_c17_processing_plant | hacking the locker in the shed | a clip in the shed's doorway, removed by a scene that starts inside |
| a3_hotel_interior_rooftop | the breaker in the headcrab pit | the entrance, locked 5 seconds later |
| a4_c17_water_tower | starting the console at the top | the platform's door and its clip |

`OnFullyOpen` of a door is no longer replayed: all it does of importance is lock a1_intro_world_2's tunnel gates
open, which locked a gate that was still shut.

Padlocks wired through `OnBreak` (a2_drainage's second, the distillery's, a4_c17_zoo's, the shed's...) already worked.

The rest, by map, is fine as it is, for the reason given.

## Everywhere

| Name | Why it's fine |
|---|---|
| `*interactive_wheel*`, `*winch_buttons*` | Lock once worked all the way, which is shared with the result |
| `*lift_button_up`, `*lift_button_down` | A hoist's control box: usable while it's in your hand, in each game |
| `*barricade_door_hook` | Unlocks itself when grabbed; finishing it is shared |

## a1_intro_world

| Name | Why it's fine |
|---|---|
| `563_vent_*` | `HK.PANELS` |
| `205_2653_door*`, `273_3358_door*`, `door`, `door2`, `elevator_clip_brush`, `call_button`, `teleport_clip` | The intro's lifts are fakes that teleport whoever stands in them |

## a1_intro_world_2

| Name | Why it's fine |
|---|---|
| `garage_car_clip_brush` | Follows the car rolling, in each game |
| `tunnel_gate_*`, `brush_scanner_gate` | Russell's drone opens them, in each game |
| `van_rear_tracktrain`, `mover_sparks` | Scenery |
| `safe_house_door_exit` | Hands in the glove machine: each player's own (taking them out again doesn't open anything) |
| `trigger_window_helper`, `brush_block_window`, `clip_block_exit` | The van: opens for both once either has the headset on (above) |

## a2_drainage

| Name | Why it's fine |
|---|---|
| `electric_door_puzzle` | The bar's hinge breaking is shared, and the bar follows; watch this one in play |

## a2_headcrabs_tunnel

| Name | Why it's fine |
|---|---|
| `12712_shotgun_wheel`, `12712_*_fake_brick_wall` | The winch bar follows as an object; the wall belongs to the zombie's scene |
| `darkness_exit_tp_clip` | Taking the flashlight, shared (`HK.LOOSE`); each player has their own flashlight |
| `8999_*_cfence_barrier_brush` | Power routed by the toner puzzle, the same in both games. Whoever is at the puzzle can open what they shut |

## a2_pistol

| Name | Why it's fine |
|---|---|
| `907*_slide_train_door_*` | Lock once fully open |

## a2_quarantine_entrance

| Name | Why it's fine |
|---|---|
| `traversal_window` | On while the crate is under it: the crate follows |

## a2_train_yard

| Name | Why it's fine |
|---|---|
| `exit_platform_*`, `exit_bridge_rotating` | Eli's rescue: each player's own scene, opens the way |
| `slide_train_door_*`, `track_switch_lever` | Lock once done |
| `train_track_clip_brush` | Keeps players off the track while the train comes; same in both games |
| `combine_forcefield_brush` | Comes down for both with the console's handle (above) |
| `track_forcefield_clip`, `5325_4712_cfence_*` | Opened by the gate's own logic once it has power |

## a3_c17_processing_plant

| Name | Why it's fine |
|---|---|
| `vent_door_trigger_traversal` | `HK.PANELS` |
| `1517_3301_lift_tracktrain_mover` | `HK.LIFTS` |
| `shed_door` | Needs the padlock broken (shared); the headcrab's part runs by itself |
| `scanner_return_door_clear_blocker`, `1517_197_supp_intro_blocker_*` | For the drone and the soldiers, in each game |
| `pallet_move_linear` | A lever both can work |

## a3_distillery

| Name | Why it's fine |
|---|---|
| `tc_door_control`, `trigger_compactor_player_block`, `compactor_noteleport`, `func_brush_compactor_door` | The trash compactor: whoever is at the control can open it again. Watch for a player left inside |
| `locker_bottle` | Scenery |
| `verticaldoor_wheel`, `cellar_ladder`, `larry_ladder`, `*antlion_plug_crank_*`, `plug_console_starter_lever` | Lock once done; the plug's cranks reset together |
| `func_brush_elevator_toner_teleport_clip` | Until Jeff reaches the lift, in each game |

## a3_hotel_interior_rooftop

| Name | Why it's fine |
|---|---|
| `zombieparty_windowtrigger` | `HK.PANELS` |
| `clowndoor` | Comes off its hinges by itself |
| `blackcrabarea_boardbreak_*` | The headcrabs' scene, in each game |
| `controlroom_table_blockbrush`, `controlroom_guncrate` | Scenery around the SMG |
| `blackheadcrabarea_controlroom_door`, `blackcrabarea_entrancedoor` | Closed but not locked for the other player (above) |

## a3_hotel_lobby_basement

| Name | Why it's fine |
|---|---|
| `hcr_door_exit_clip` | The battery in its socket: `HK.SOCKET_RELAY` |

## a3_hotel_street

| Name | Why it's fine |
|---|---|
| `167_18945_trip_door_*` | Set off by one player's tripmine, for both (`HK.mineHeard`) |
| `elev_button_elevator`, `elev_anim_door`, `elev_clip_while_moving` | `HK.LIFTS` |
| `@pod_shell` | Locks once open |

## a3_hotel_underground_pit

| Name | Why it's fine |
|---|---|
| `2_203_elev_*` | `HK.LIFTS`, powered by the battery (`HK.SOCKET_RELAY`) |

## a3_station_street

| Name | Why it's fine |
|---|---|
| `2860_window_traversal_modifier` | `HK.PANELS` |
| `2_8127_elev_door_clip` | `HK.LIFTS` |

## a4_c17_parking_garage

| Name | Why it's fine |
|---|---|
| `ufo_beam_path_clip*` | Rises 32 seconds after the strider dies; the sides go down when you step into the beam. Watch for a player far behind |
| `elev_door_*`, `elev_player_clip_front` | `HK.LIFTS` |
| `toner_sliding_ladder`, `door_reset` | Lock once done |
| `post_strider_bash_collision` | The rubble after the strider's hit, swapped for the wall it broke |

## a4_c17_tanker_yard

| Name | Why it's fine |
|---|---|
| `brick_wall_invalid_teleport`, `fb_grenade_tube`, `3_8731_950_487_fake_brick_wall` | A soldier's scripted grenade breaks the wall, in each game |
| `hatch_breakable` | Breaking is shared |
| `drawbridge_brush`, `bridge_crank` | The bridge coming down |
| `antlion_tanker_spitter_03_bullseye_move` | An antlion's target |
| `gate_clip` | The button that opens the gate again is shared |

## a4_c17_water_tower

| Name | Why it's fine |
|---|---|
| `playerclip_chasm_nearside` | The hanging boards (`hanging_wood_blocker_2`, a brush: not synced): each player pushes their own aside |

## a4_c17_zoo

| Name | Why it's fine |
|---|---|
| `powered_door_lock_bar`, `door_reset` | The battery (`HK.SOCKET_RELAY`); the switch is shared |
| `589_vertical_door` | Power routed by the toner puzzle, the same in both games |

## a5_ending

| Name | Why it's fine |
|---|---|
| `trigger_teleport_advisor_void`, `gman_door` | Each player plays their own ending |

## a5_vault

| Name | Why it's fine |
|---|---|
| `clowndoor` | Comes off its hinges by itself |
| `longcorridor_enddoor`, `surpriseattack_particlewave_train` | Several causes, most of them shared or run by each game |
