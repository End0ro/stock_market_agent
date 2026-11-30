import pytest

from tools.alerts import alert_level


@pytest.mark.parametrize("day,drop,expected", [
    (-1.0, -2.0, "none"),
    (-4.99, -14.99, "none"),
    (-5.0, -2.0, "warning"),
    (-9.99, -14.99, "warning"),
    (-10.0, 0.0, "urgent"),
    (-1.0, -15.0, "urgent"),
    (-9.26, -27.86, "urgent"),
    (None, -16.0, "urgent"),
    (-6.0, None, "warning"),
    (None, None, None),
    ("x", True, None),
])
def test_alert_level(day, drop, expected):
    assert alert_level(day, drop) == expected


from tools.alerts import level_rank


def test_level_rank_orders_the_levels():
    assert level_rank("urgent") > level_rank("warning") > level_rank("none")
    assert level_rank("none") == level_rank(None) == level_rank("garbage") == 0
