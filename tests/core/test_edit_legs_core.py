from hm_core import edit_legs, reset_legs

LEG = lambda cat, a, b, s, e, **kw: {"mode": "X", "category": cat, "start": f"2026-12-05T{s}:00+01:00", "end": f"2026-12-05T{e}:00+01:00",
                                     "duration_s": 0, "distance_m": 100.0, "from_place": {"name": a, "lat": 1, "lon": 1},
                                     "to_place": {"name": b, "lat": 2, "lon": 2}, "line": kw.get("line"), "geometry": []}


def option():
    legs = [LEG("walk", "Home", "A", "10:00", "10:05"), LEG("s_bahn", "A", "B", "10:05", "10:30", line="S1"),
            LEG("long_distance", "B", "Essen", "10:35", "12:00", line="ICE 1"), LEG("walk", "Essen", "Dest", "12:00", "12:10")]
    return {"legs": legs, "start": legs[0]["start"], "end": legs[-1]["end"], "duration_s": 0, "transfers": 1, "summary": "orig",
            "violations": [{"rule_id": "v", "severity": "violation", "leg_index": 1, "message": "m"}],
            "warnings": [{"rule_id": "w", "severity": "warning", "leg_index": 3, "message": "m"}]}


def test_replace_end_range_and_rule_indices_follow_their_leg():
    o = option()
    edit_legs(o, 2, 3, "replace", "car", "Pickup", 25)
    assert len(o["legs"]) == 3 and o["legs"][2]["label"] == "Pickup"
    assert [r["leg_index"] for r in o["violations"]] == [1] and o["warnings"] == []  # leg 3 was replaced
    assert o["transfers"] == 0  # one rail leg left


def test_remove_start_shifts_rule_indices_and_reset_restores_everything():
    o = option()
    edit_legs(o, 0, 1, "remove")
    assert [l["to_place"]["name"] for l in o["legs"]] == ["Essen", "Dest"] and o["start"] == "2026-12-05T10:35:00+01:00"
    assert o["violations"] == [] and o["warnings"][0]["leg_index"] == 1
    reset_legs(o)
    assert len(o["legs"]) == 4 and o["summary"] == "orig" and o["violations"][0]["leg_index"] == 1 and "edited" not in o


def test_estimate_drive_is_straight_line_times_1_3_with_city_and_motorway_speeds():
    from hm_core import estimate_drive
    near = estimate_drive({"lat": 53.55, "lon": 10.0}, {"lat": 53.56, "lon": 10.0})  # about 1.1 km
    assert round(near["duration_s"]) == round(near["distance_m"] / 11.0) and near["geometry"] == [[53.55, 10.0], [53.56, 10.0]]
    far = estimate_drive({"lat": 53.55, "lon": 10.0}, {"lat": 51.45, "lon": 7.0})  # Hamburg to Essen, about 280 km
    assert far["distance_m"] > 300000
    assert round(far["duration_s"]) == round(20000 / 11.0 + (far["distance_m"] - 20000) / 25.0)


def test_a_route_gives_the_car_leg_its_duration_distance_and_geometry_but_explicit_minutes_win():
    o = option()
    route = {"duration_s": 1500, "distance_m": 21000.0, "geometry": [[2, 2], [1.5, 1.5], [1, 1]]}
    edit_legs(o, 3, 3, "replace", "car", "Pick up", None, route)
    leg = o["legs"][3]
    assert (leg["duration_s"], leg["distance_m"], leg["geometry"]) == (1500, 21000.0, route["geometry"]) and leg["label"] == "Pick up"
    o = option()
    edit_legs(o, 3, 3, "replace", "car", "Pick up", 10, route)
    assert o["legs"][3]["duration_s"] == 600 and o["legs"][3]["geometry"] == []
