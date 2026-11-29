import itertools

import pytest
from hm_core import PROFILES, parse_party_members, profile_for

MEMBERS = [("Ada", "adult"), ("Ben", "adult"), ("Cleo", "booster"), ("Dov", "seat")]  # invented


def test_every_combination_of_members_gives_the_expected_profile():
    seen = set()
    for r in range(len(MEMBERS) + 1):
        for combo in itertools.combinations(MEMBERS, r):
            kinds = [k for _, k in combo]
            counts = (kinds.count("adult"), kinds.count("booster"), kinds.count("seat"))
            if counts[0] == 0:
                with pytest.raises(ValueError, match="without an adult"):
                    profile_for(*counts)
                continue
            p = profile_for(*counts)
            seen.add(counts)
            assert (p.adults, p.booster_children, p.seat_children) == counts
            named = [n for n, q in PROFILES.items() if (q.adults, q.booster_children, q.seat_children) == counts]
            if named:  # the named profile is reused with its own bike settings
                assert p is PROFILES[named[0]]
            else:
                children = counts[1] + counts[2]
                assert p.bike == ("cargo_bike" if counts[2] else "bike")
                assert p.bikes_count == counts[0]
    assert len(seen) == 8  # 2 x 2 x 2 count combinations with an adult


def test_named_profiles_keep_their_bike_settings():
    assert profile_for(1, 0, 0).name == "alone" and profile_for(2, 1, 1).bike == "cargo_bike"
    assert profile_for(2, 0, 0).bikes_count == 2
    custom = profile_for(1, 0, 1)
    assert (custom.name, custom.bike, custom.bikes_count) == ("custom", "cargo_bike", 1)


def test_parse_party_members():
    assert parse_party_members(" Ada=adult , Cleo = booster,Dov=seat ") == [("Ada", "adult"), ("Cleo", "booster"), ("Dov", "seat")]
    assert parse_party_members("") == [] and parse_party_members(None) == []
    for raw, code in [("Ada=grown", "invalid_party_kind"), ("Ada", "invalid_party_format"), ("=adult", "empty_party_name"),
                      ("Ada=adult, ada=seat", "duplicate_party_name")]:
        with pytest.raises(ValueError, match=code):
            parse_party_members(raw)


def test_a_seat_child_means_the_cargo_bike():
    # User: if the seat child tags along it is the cargo bike, which cannot go on any train.
    for counts in [(1, 0, 1), (1, 1, 1)]:
        p = profile_for(*counts)
        assert (p.bike, p.bikes_count) == ("cargo_bike", 1), counts
    assert profile_for(1, 1, 0).bike == "bike"
    assert profile_for(2, 1, 1).bikes_count == 2 and profile_for(2, 0, 0).bike == "bike"
