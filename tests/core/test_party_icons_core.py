"""party_members with an optional @icon per member (invented names)."""
import pytest
from hm_core import parse_party, parse_party_members


def test_icon_suffix_is_parsed_and_defaults_follow_the_kind():
    got = parse_party("Ada=adult, Ben=adult@adult-small, Cleo=booster@child, Dov=seat, Eli=booster@toddler")
    assert got == [("Ada", "adult", "adult-tall"), ("Ben", "adult", "adult-small"), ("Cleo", "booster", "child"),
                   ("Dov", "seat", "toddler"), ("Eli", "booster", "toddler")]


def test_the_suffix_does_not_change_names_kinds_or_profile_counting():
    assert parse_party_members("Ada=adult@adult-small, Cleo=booster@toddler") == [("Ada", "adult"), ("Cleo", "booster")]
    assert parse_party_members("Ada=adult, Cleo=booster") == [("Ada", "adult"), ("Cleo", "booster")]
    assert parse_party_members(None) == [] and parse_party(" ") == []


@pytest.mark.parametrize("raw", ["Ada=adult@giant", "Ada=adult@", "Ada=adult@Adult-Tall"])
def test_unknown_icon_is_rejected(raw):
    with pytest.raises(ValueError, match="invalid_party_icon"):
        parse_party(raw)


def test_other_errors_still_come_first():
    with pytest.raises(ValueError, match="invalid_party_kind"):
        parse_party("Ada=grown@child")
