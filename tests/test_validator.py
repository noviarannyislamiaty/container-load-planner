"""The checker is the oracle for every packing test, so it is tested on hand-built layouts."""
from loadplanner.validate import check_container, validate_plan
from loadplanner.planner import Plan, PlanParams
from tests.helpers import SMALL, box, cont, pl


def errs(placements, **kw):
    return check_container(cont(placements), **kw).errors


def test_valid_single_box():
    assert errs([pl(box(), 0, 0, 0)]) == []


def test_overlap_detected():
    e = errs([pl(box("a"), 0, 0, 0), pl(box("b"), 5, 5, 0)])
    assert any("overlaps" in x for x in e)


def test_touching_faces_are_not_overlap():
    assert errs([pl(box("a"), 0, 0, 0), pl(box("b"), 10, 0, 0), pl(box("c"), 0, 0, 10)]) == []


def test_out_of_bounds():
    assert any("out of bounds" in x for x in errs([pl(box(), 95, 0, 0)]))


def test_floating_box_unsupported():
    assert any("supported" in x for x in errs([pl(box(), 0, 0, 20)]))


def test_partial_support_threshold():
    base = box("base", 10, 10, 10)
    top_half = box("top", 20, 10, 10)  # 50% on the base
    assert any("50%" in x for x in errs([pl(base, 0, 0, 0), pl(top_half, 0, 0, 10)]))
    assert errs([pl(base, 0, 0, 0), pl(top_half, 0, 0, 10)], min_support=0.5) == []


def test_resting_on_fragile_flagged():
    e = errs([pl(box("f", fragile=True), 0, 0, 0), pl(box("t"), 0, 0, 10)])
    assert any("fragile" in x for x in e)


def test_stack_load_propagates_down():
    # bottom limit 15 kg; middle 10 kg + top 10 kg = 20 kg on bottom
    b = box("bottom", kg=5, msl=15)
    m = box("mid", kg=10)
    t = box("top", kg=10)
    e = errs([pl(b, 0, 0, 0), pl(m, 0, 0, 10), pl(t, 0, 0, 20)])
    assert any("bottom carries 20.0" in x for x in e)
    assert not any(x.startswith("mid") or "mid carries" in x for x in e)


def test_stack_load_split_by_contact_area():
    # top 20x10 resting half on each of two boxes with 6 kg limits -> 5 kg each: OK
    l1, l2 = box("l1", msl=6), box("l2", msl=6)
    t = box("t", 20, 10, 10, kg=10)
    assert errs([pl(l1, 0, 0, 0), pl(l2, 10, 0, 0), pl(t, 0, 0, 10)]) == []
    t2 = box("t2", 20, 10, 10, kg=14)
    assert len([x for x in errs([pl(l1, 0, 0, 0), pl(l2, 10, 0, 0), pl(t2, 0, 0, 10)]) if "carries" in x]) == 2


def test_payload_exceeded():
    assert any("payload" in x for x in errs([pl(box(kg=2000), 0, 0, 0)]))


def test_orientation_not_allowed():
    b = box(l=30, w=20, h=10, rot="yaw")
    assert any("orientation" in x for x in errs([pl(b, 0, 0, 0, 10, 20, 30)]))
    assert errs([pl(b, 0, 0, 0, 20, 30, 10)]) == []


def test_lifo_behind_flagged():
    early = box("early", stop=1)
    late = box("late", stop=2)
    # early stop is deeper (x=0) with the late-stop box between it and the door
    assert any("LIFO" in x for x in errs([pl(early, 0, 0, 0), pl(late, 50, 0, 0)]))


def test_lifo_under_flagged():
    early, late = box("early", stop=1), box("late", stop=2)
    assert any("LIFO" in x for x in errs([pl(early, 0, 0, 0), pl(late, 0, 0, 10)]))


def test_lifo_correct_order_ok_and_switchable():
    early, late = box("early", stop=1), box("late", stop=2)
    assert errs([pl(late, 0, 0, 0), pl(early, 50, 0, 0)]) == []
    assert errs([pl(early, 0, 0, 0), pl(late, 50, 0, 0)], lifo=False) == []


def test_lifo_side_by_side_ok():
    early, late = box("early", stop=1), box("late", stop=2)
    assert errs([pl(early, 0, 0, 0), pl(late, 50, 50, 0)]) == []


def test_loading_order_before_support_flagged():
    a, b = box("a"), box("b")
    e = errs([pl(a, 0, 0, 0, step=2), pl(b, 0, 0, 10, step=1)])
    assert any("loaded before" in x for x in e)


def test_duplicate_placement_in_plan():
    b = box("dup")
    c1, c2 = cont([pl(b, 0, 0, 0)]), cont([pl(b, 0, 0, 0)])
    plan = Plan([c1, c2], [], PlanParams())
    assert any("placed twice" in x for x in validate_plan(plan).errors)
