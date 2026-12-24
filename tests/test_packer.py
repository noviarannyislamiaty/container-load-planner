import random

import pytest

from loadplanner.models import ContainerType, LoadedContainer
from loadplanner.packer import ContainerPacker, fits_somewhere, pack_container
from loadplanner.validate import check_container
from tests.helpers import SMALL, box


def packed(boxes, ctype=SMALL, **kw):
    placed, left = pack_container(ctype, boxes, **kw)
    return LoadedContainer(1, ctype, placed), left


def test_first_box_at_origin():
    c, _ = packed([box()])
    p = c.placements[0]
    assert (p.x, p.y, p.z) == (0, 0, 0)


def test_perfect_fill_of_cubes():
    c, left = packed([box(f"c{i}", 50, 50, 50) for i in range(8)])
    assert left == []
    assert c.utilization == pytest.approx(1.0)
    assert check_container(c).ok


def test_ninth_cube_left_over():
    c, left = packed([box(f"c{i}", 50, 50, 50) for i in range(9)])
    assert len(c.placements) == 8 and len(left) == 1


def test_rotation_any_allows_fit():
    narrow = ContainerType("N", "narrow", 100, 20, 100, 1000, 1)
    tall = box("t", 20, 15, 90, rot="any")  # must lie down to fit in height? no: fits as is (h=90)
    flat = box("f", 20, 90, 10, rot="none")  # 90 wide cannot fit in 20-wide container
    flat_any = box("fa", 20, 90, 10, rot="any")
    c, left = packed([flat], narrow)
    assert left == [flat]
    c, left = packed([flat_any, tall], narrow)
    assert left == [] and check_container(c).ok
    assert c.placements[0].rotated


def test_yaw_never_changes_height():
    boxes = [box(f"y{i}", 40, 20, 30, rot="yaw") for i in range(6)]
    c, _ = packed(boxes)
    assert all(p.h == 30 for p in c.placements)


def test_fragile_gets_nothing_on_top():
    narrow = ContainerType("N", "one column", 10, 10, 100, 1000, 1)
    frag = box("f", fragile=True)
    others = [box(f"o{i}") for i in range(3)]
    c, left = packed([frag] + others, narrow)
    assert [p.box.box_id for p in c.placements] == ["f"]
    assert len(left) == 3


def test_max_stack_load_respected():
    column = ContainerType("N", "one column", 10, 10, 100, 1000, 1)
    weak = box("w", kg=1, msl=12)
    tops = [box(f"t{i}", kg=5) for i in range(4)]
    c, left = packed([weak] + tops, column)
    assert len(c.placements) == 3  # 5 + 5 = 10 <= 12; a third would make 15
    assert check_container(c).ok


def test_payload_limit():
    light = ContainerType("L", "light", 100, 100, 100, 10, 1)
    c, left = packed([box(f"h{i}", kg=4) for i in range(4)], light)
    assert len(c.placements) == 2 and len(left) == 2
    assert c.weight <= 10


def test_min_support_blocks_overhang():
    base = box("base", 10, 10, 10)
    plank = box("plank", 30, 10, 10, rot="none")
    column = ContainerType("N", "column", 30, 10, 100, 1000, 1)
    # base at x=0; plank cannot go on floor beside (only 20 cm left) and only 33% supported on top
    c, left = packed([base, plank], column)
    assert [b.box_id for b in left] == ["plank"]
    c2, left2 = packed([base, plank], column, min_support=0.3)
    assert left2 == [] and check_container(c2, min_support=0.3).ok


def test_lifo_layout_late_stop_deeper():
    boxes = [box(f"s{s}-{i}", 50, 50, 50, stop=s) for s in (3, 2, 1) for i in range(2)]
    c, left = packed(boxes)
    assert left == [] and check_container(c).ok
    by_stop = {s: min(p.x for p in c.placements if p.box.stop == s) for s in (1, 2, 3)}
    assert by_stop[3] <= by_stop[2] <= by_stop[1]


def test_too_large_box_rejected():
    big = box("big", 200, 10, 10, rot="any")
    assert not fits_somewhere(big, SMALL)
    assert ContainerPacker(SMALL).try_place(big) is None


@pytest.mark.parametrize("seed", range(20))
def test_random_instances_always_valid(seed):
    rng = random.Random(seed)
    boxes = []
    for i in range(60):
        boxes.append(box(f"r{i}", rng.randint(8, 40), rng.randint(8, 40), rng.randint(8, 40),
                         kg=rng.uniform(1, 30), rot=rng.choice(["none", "yaw", "any"]),
                         fragile=rng.random() < 0.1, msl=rng.choice([float("inf"), 40, 80]),
                         stop=rng.randint(1, 3)))
    boxes.sort(key=lambda b: (-b.stop, b.fragile, -b.volume))
    c, left = packed(boxes)
    rep = check_container(c)
    assert rep.ok, rep.errors[:3]
    assert len(c.placements) + len(left) == 60
