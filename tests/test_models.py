import math

import pytest

from loadplanner.models import CONTAINER_TYPES, ItemSpec, expand_items
from tests.helpers import SMALL, box, cont, pl


def test_orientations_none_is_single():
    assert box(l=30, w=20, h=10, rot="none").orientations() == [(30, 20, 10)]


def test_orientations_yaw_keeps_height():
    o = box(l=30, w=20, h=10, rot="yaw").orientations()
    assert sorted(o) == [(20, 30, 10), (30, 20, 10)]
    assert all(h == 10 for _, _, h in o)


def test_orientations_any_six_and_dedup():
    assert len(box(l=30, w=20, h=10, rot="any").orientations()) == 6
    assert box(l=10, w=10, h=10, rot="any").orientations() == [(10, 10, 10)]


@pytest.mark.parametrize("kwargs", [
    dict(length=0), dict(weight=-1), dict(qty=-1), dict(rotation="spin"), dict(stop=0), dict(max_stack_load=-5),
])
def test_itemspec_rejects_bad_values(kwargs):
    base = dict(sku="A", description="", length=10, width=10, height=10, weight=1, qty=1)
    base.update(kwargs)
    with pytest.raises(ValueError):
        ItemSpec(**base)


def test_expand_items_count_and_ids():
    items = [ItemSpec("A", "", 10, 10, 10, 1, 3), ItemSpec("B", "", 10, 10, 10, 1, 0)]
    boxes = expand_items(items)
    assert [b.box_id for b in boxes] == ["A#001", "A#002", "A#003"]


def test_fragile_stack_limit_zero():
    assert box(fragile=True, msl=500).stack_limit == 0
    assert math.isinf(box().stack_limit)


def test_container_catalogue_sane():
    for t in CONTAINER_TYPES.values():
        assert t.volume == t.length * t.width * t.height
    assert CONTAINER_TYPES["40HC"].height > CONTAINER_TYPES["40GP"].height


def test_center_of_gravity_and_offset():
    a, b = box("a", 10, 10, 10, kg=1), box("b", 10, 10, 10, kg=3)
    c = cont([pl(a, 0, 0, 0), pl(b, 90, 0, 0)], SMALL)
    cx, cy, cz = c.center_of_gravity()
    assert cx == pytest.approx((5 * 1 + 95 * 3) / 4)
    assert cz == pytest.approx(5)
    ox, oy = c.cog_offset_pct()
    assert ox == pytest.approx(100 * (cx - 50) / 100)
    assert oy == pytest.approx(-45)
