"""Party rules parsing (invented names)."""
import pytest

from hm_core import parse_party_rules

NAMES = ["Ada", "Ben", "Cleo", "Dov"]


def test_rules_parse_zone_and_type_keys_with_plus_separated_names():
    assert parse_party_rules("zone.school=Cleo, type:swimming_pool=cleo+Dov , zone.depot=Ben+Ben", NAMES) == [
        ("zone.school", ["Cleo"]), ("type:swimming_pool", ["Cleo", "Dov"]), ("zone.depot", ["Ben"])]
    assert parse_party_rules("", NAMES) == [] and parse_party_rules(None, NAMES) == []


@pytest.mark.parametrize("raw,code", [
    ("zone.school", "invalid_rule_format"), ("zone.school=", "invalid_rule_format"), ("zone.school=+", "invalid_rule_format"),
    ("school=Cleo", "invalid_rule_key"), ("zone.=Cleo", "invalid_rule_key"), ("type:=Cleo", "invalid_rule_key"), ("zone.a b=Cleo", "invalid_rule_key"),
    ("zone.school=Eve", "unknown_rule_member"), ("zone.school=Cleo+Eve", "unknown_rule_member"),
    ("zone.school=Cleo, zone.school=Dov", "duplicate_rule_key"),
])
def test_bad_rules_raise_an_error_code(raw, code):
    with pytest.raises(ValueError, match=code):
        parse_party_rules(raw, NAMES)


def test_unknown_place_types_are_allowed():
    assert parse_party_rules("type:some_new_google_type=Ada", NAMES) == [("type:some_new_google_type", ["Ada"])]
