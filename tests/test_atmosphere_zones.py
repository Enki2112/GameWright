"""Atmosphere polish: actor roles and room placement from the GDD, post-process volumes and audio zones per room."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from gamewright import atmosphere, blockout, gdd_lint, gdd_reader, layout2d  # noqa: E402

TEMPLATE = open(os.path.join(ROOT, "docs", "GDD_TEMPLATE.md"), encoding="utf-8").read()


def _atm(md=TEMPLATE):
    g = gdd_reader.read(md)
    plan = layout2d.plan_level(g, g.levels[0])
    return g, plan, blockout.build(plan)["atmosphere"]


def test_actor_roles_and_rooms():
    g = gdd_reader.read(TEMPLATE)
    roles = {a.name: a.role for a in g.actors}
    assert roles == {"Mara Kade": "player", "Doctor Venn": "companion", "Station Guard": "enemy", "Hound": "enemy"}
    guard = next(a for a in g.actors if a.name == "Station Guard")
    assert guard.rooms == [{"room": "lobby", "count": 2}, {"room": "server_hall", "count": 2}]
    key = next(i for i in g.items if i.id == "security_keycard")
    assert key.kind == "key" and key.rooms == [{"room": "security_office", "count": 1}]


def test_boss_role_and_player_mid_sentence():
    assert gdd_reader.actor_role("boss of the station, [[Core]]", "enemies") == "boss"
    assert gdd_reader.actor_role("patrols and hunts the player", "characters") == "npc"
    assert gdd_reader.actor_role("protagonist, a pilot", "characters") == "player"


def test_lint_flags_unplaced_and_unknown_rooms():
    md = TEMPLATE.replace("[[Generator Room]]\n", "\n", 1).replace("[[Airlock]]", "[[Vault]]")
    msgs = [(i["where"], i["message"]) for i in gdd_lint.lint(gdd_reader.read(md))]
    assert ("Actor Hound", "Not placed in any room; add '[[Room]] x N' so Wire can spawn it.") in msgs
    assert ("Item Suppressed pistol", "Placed in unknown room 'vault'.") in msgs
    assert not any(w.startswith("Actor Doctor") for w, _ in msgs)      # companions follow the player


def test_kind_and_tags_ignore_connected_room_names():
    g = gdd_reader.read(TEMPLATE)
    lobby = g.room(g.levels[0], "Lobby")
    assert lobby.kind == "room" and "start" not in lobby.tags      # it connects to the Stairwell; it is not one
    assert g.room(g.levels[0], "Stairwell").kind == "stairwell"


def test_post_volume_per_room_matches_its_mood():
    _, plan, atm = _atm()
    vols = {v["room"]: v for v in atm["post"]["volumes"]}
    assert set(vols) == {r.id for r in plan.rooms}
    for r in plan.rooms:
        v = vols[r.id]
        assert v["mood"] == atm["moods"][r.id]["mood"] and v["settings"] == atmosphere.POST[v["mood"]]
        assert v["center"][:2] == [round(r.cx, 3), round(r.cy, 3)] and v["size"][:2] == [round(r.w, 3), round(r.d, 3)]
        assert v["blend"] == atmosphere.POST_BLEND
    assert atm["post"]["global"]["mood"] == atm["ambient"]["mood"]
    assert vols["lobby"]["settings"]["exposure"] < 0 < vols["lobby"]["settings"]["grain"]     # tension: darker, grainy


def test_audio_zones_reverb_and_ambience():
    _, plan, atm = _atm()
    zones = {z["room"]: z for z in atm["audio"]}
    assert zones["roof_access"]["reverb"] == "Plain" and zones["stairwell"]["reverb"] == "StoneCorridor"
    assert zones["security_office"]["reverb"] == "Room" and zones["server_hall"]["reverb"] == "Auditorium"
    assert zones["server_hall"]["music"] == "Combat" and zones["server_hall"]["ambience"] == "amb_combat"
    corridor = [z for z in atm["audio"] if z["room"].startswith("Corridor_")]
    assert len(corridor) >= len(plan.corridors) and all(z["reverb"] == "Hallway" for z in corridor)
    assert all(z["reverb"] in ("Plain", "Room", "Stoneroom", "Auditorium", "Hangar", "Hallway", "StoneCorridor", "Arena")
               for z in atm["audio"])
