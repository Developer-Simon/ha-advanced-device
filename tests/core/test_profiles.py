import pytest
from core.model import Status
from core.profiles import PROFILES, get_profile

EXPECTED = {
    "generic",
    "washing_machine",
    "dryer",
    "dishwasher",
    "pc",
    "tv",
    "printer",
    "coffee_machine",
}


def test_profile_keys():
    assert set(PROFILES) == EXPECTED


@pytest.mark.parametrize("key", sorted(EXPECTED))
def test_profile_consistent(key):
    p = PROFILES[key]
    assert p.key == key
    assert 0 <= p.power.standby_w <= p.power.running_w
    assert set(p.icons) == set(Status)
    assert all(i.startswith("mdi:") for i in p.icons.values())
    if p.protection:
        assert p.power.standby_w > 0


def test_unknown_falls_back():
    assert get_profile("nope").key == "generic"
