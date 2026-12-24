import math

import pytest

from loadplanner.bounds import container_count_lb, cost_lb
from loadplanner.data import generate_packing_list, items_from_frame
from loadplanner.models import CONTAINER_TYPES, ItemSpec, expand_items
from loadplanner.planner import PlanParams, initial_order, plan_load
from loadplanner.validate import validate_plan


@pytest.fixture(scope="module")
def small_items():
    return items_from_frame(generate_packing_list(seed=11, scale=0.35))


@pytest.fixture(scope="module")
def small_plan(small_items):
    return plan_load(small_items, PlanParams(iterations=4))


def test_plan_is_valid(small_plan):
    rep = validate_plan(small_plan)
    assert rep.ok, rep.errors[:5]


def test_every_box_accounted_once(small_items, small_plan):
    ids = [p.box.box_id for c in small_plan.containers for p in c.placements]
    ids += [b.box_id for b, _ in small_plan.unplaced]
    assert sorted(ids) == sorted(b.box_id for b in expand_items(small_items))
    assert len(ids) == len(set(ids))


def test_all_placed_on_demo_mix(small_plan):
    assert small_plan.unplaced == []


def test_not_below_lower_bounds(small_plan):
    assert len(small_plan.containers) >= small_plan.lb_containers >= 1
    assert small_plan.cost >= small_plan.lb_cost - 1e-9
    assert 0 < small_plan.overall_utilization <= 1


def test_steps_are_sequential(small_plan):
    for c in small_plan.containers:
        assert [p.step for p in c.placements] == list(range(1, len(c.placements) + 1))


def test_deterministic(small_items):
    a = plan_load(small_items, PlanParams(iterations=3, seed=5))
    b = plan_load(small_items, PlanParams(iterations=3, seed=5))
    sig = lambda p: [(c.ctype.code, [(q.box.box_id, q.x, q.y, q.z, q.l, q.w, q.h) for q in c.placements])
                     for c in p.containers]
    assert sig(a) == sig(b)


def test_local_search_never_worse(small_items):
    p = plan_load(small_items, PlanParams(iterations=6))
    first = p.history[0]
    assert p.cost <= first["cost"]
    assert len(p.history) == 7


def test_restrict_container_types(small_items):
    p = plan_load(small_items, PlanParams(container_types=("20GP",), iterations=0))
    assert {c.ctype.code for c in p.containers} == {"20GP"}
    assert validate_plan(p).ok


def test_item_too_large_reported():
    items = [ItemSpec("POLE", "", 1300, 10, 10, 5, 1, rotation="any"), ItemSpec("OK", "", 50, 50, 50, 5, 2)]
    p = plan_load(items, PlanParams(iterations=0))
    assert [b.sku for b, _ in p.unplaced] == ["POLE"]
    assert "too large" in p.unplaced[0][1]
    assert p.n_boxes_placed == 2


def test_long_item_fits_only_in_40ft():
    p = plan_load([ItemSpec("BEAM", "", 900, 50, 50, 50, 1, rotation="none")], PlanParams(iterations=0))
    assert [c.ctype.code for c in p.containers] in (["40GP"], ["40HC"])


def test_item_too_heavy_reported():
    p = plan_load([ItemSpec("ANVIL", "", 50, 50, 50, 30000, 1)], PlanParams(iterations=0))
    assert p.containers == [] and "heavier" in p.unplaced[0][1]


def test_tall_item_needs_high_cube():
    p = plan_load([ItemSpec("TALL", "", 100, 100, 260, 50, 1, rotation="none")], PlanParams(iterations=0))
    assert [c.ctype.code for c in p.containers] == ["40HC"]


def test_small_load_picks_cheapest_container():
    p = plan_load([ItemSpec("S", "", 50, 50, 50, 10, 4)], PlanParams(iterations=0))
    assert [c.ctype.code for c in p.containers] == ["20GP"]


def test_weight_drives_container_count():
    # 40 dense crates of 1,300 kg = 52 t: payload, not volume, forces 2 containers
    p = plan_load([ItemSpec("ORE", "", 100, 100, 50, 1300, 40)], PlanParams(iterations=0))
    assert p.lb_containers == 2
    assert all(c.weight <= c.ctype.max_payload for c in p.containers)
    assert validate_plan(p).ok and p.unplaced == []


def test_empty_packing_list():
    p = plan_load([], PlanParams(iterations=0))
    assert p.containers == [] and p.unplaced == [] and p.lb_containers == 0


def test_unknown_container_type():
    with pytest.raises(KeyError):
        plan_load([ItemSpec("S", "", 50, 50, 50, 10, 1)], PlanParams(container_types=("53HC",)))


def test_initial_order_groups_stops_and_fragile_last():
    items = [ItemSpec("A", "", 10, 10, 10, 1, 2, stop=1), ItemSpec("F", "", 10, 10, 10, 1, 1, stop=2, fragile=True),
             ItemSpec("B", "", 20, 20, 20, 1, 1, stop=2)]
    order = [b.sku for b in initial_order(expand_items(items))]
    assert order == ["B", "F", "A", "A"]


def test_container_count_lb_volume_and_weight():
    t = [CONTAINER_TYPES["20GP"]]
    vol_box = expand_items([ItemSpec("V", "", 589, 235, 239, 1, 3)])
    assert container_count_lb(vol_box, t) == 3
    heavy = expand_items([ItemSpec("H", "", 10, 10, 10, 20000, 3)])
    assert container_count_lb(heavy, t) == math.ceil(60000 / 28200)


def test_cost_lb_prefers_cheap_mix():
    types = list(CONTAINER_TYPES.values())
    small = expand_items([ItemSpec("S", "", 100, 100, 100, 10, 1)])
    cost, mix = cost_lb(small, types)
    assert cost == 1800 and mix["20GP"] == 1
