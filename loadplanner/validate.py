"""Independent geometric and rule checker.

Written without reusing the packer's code paths (plain pairwise loops) so the
tests can use it as an oracle for any plan.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import LoadedContainer, Placement

EPS = 1e-6


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def add(self, msg: str) -> None:
        self.errors.append(msg)


def _ov(a0, a1, b0, b1) -> int:
    return max(0, min(a1, b1) - max(a0, b0))


def _xy_area(a: Placement, b: Placement) -> int:
    return _ov(a.x, a.x1, b.x, b.x1) * _ov(a.y, a.y1, b.y, b.y1)


def _yz_overlap(a: Placement, b: Placement) -> bool:
    return _ov(a.y, a.y1, b.y, b.y1) > 0 and _ov(a.z, a.z1, b.z, b.z1) > 0


def _supporters(p: Placement, ps: list[Placement]) -> list[tuple[int, int]]:
    return [(j, _xy_area(p, q)) for j, q in enumerate(ps) if q is not p and q.z1 == p.z and _xy_area(p, q) > 0]


def check_container(c: LoadedContainer, min_support: float = 0.8, lifo: bool = True) -> Report:
    r = Report()
    t = c.ctype
    ps = c.placements
    tag = f"container {c.index}"
    for p in ps:
        if p.x < 0 or p.y < 0 or p.z < 0 or p.x1 > t.length or p.y1 > t.width or p.z1 > t.height:
            r.add(f"{tag}: {p.box.box_id} out of bounds")
        if (p.l, p.w, p.h) not in p.box.orientations():
            r.add(f"{tag}: {p.box.box_id} orientation not allowed ({p.box.rotation})")
    for i in range(len(ps)):
        for j in range(i + 1, len(ps)):
            a, b = ps[i], ps[j]
            if _ov(a.x, a.x1, b.x, b.x1) and _ov(a.y, a.y1, b.y, b.y1) and _ov(a.z, a.z1, b.z, b.z1):
                r.add(f"{tag}: {a.box.box_id} overlaps {b.box.box_id}")
    if c.weight > t.max_payload + EPS:
        r.add(f"{tag}: payload exceeded ({c.weight:.0f} > {t.max_payload:.0f} kg)")

    # support, fragile and stack-load propagation (top-down)
    sup = {i: _supporters(p, ps) for i, p in enumerate(ps)}
    for i, p in enumerate(ps):
        if p.z == 0:
            continue
        area = sum(a for _, a in sup[i])
        if area < min_support * p.l * p.w - EPS:
            r.add(f"{tag}: {p.box.box_id} only {area / (p.l * p.w):.0%} supported")
        for j, _ in sup[i]:
            if ps[j].box.fragile:
                r.add(f"{tag}: {p.box.box_id} rests on fragile {ps[j].box.box_id}")
    received = [0.0] * len(ps)
    for i in sorted(range(len(ps)), key=lambda k: -ps[k].z):
        down = ps[i].box.weight + received[i]
        total = sum(a for _, a in sup[i])
        for j, a in sup[i]:
            received[j] += down * a / total
    for j, p in enumerate(ps):
        if received[j] > p.box.stack_limit + 1e-4:
            r.add(f"{tag}: {p.box.box_id} carries {received[j]:.1f} kg > limit {p.box.stack_limit}")

    # loading order: each box must come after the boxes it rests on
    steps = {id(p): p.step for p in ps}
    for i, p in enumerate(ps):
        for j, _ in sup[i]:
            if steps[id(ps[j])] >= p.step:
                r.add(f"{tag}: {p.box.box_id} loaded before its support {ps[j].box.box_id}")

    if lifo:
        for a in ps:
            for b in ps:
                if a.box.stop < b.box.stop:  # a is unloaded first; b must not block it
                    behind = a.x1 <= b.x and _yz_overlap(a, b)
                    under = a.z1 <= b.z and _xy_area(a, b) > 0
                    if behind or under:
                        r.add(f"{tag}: LIFO - stop {a.box.stop} box {a.box.box_id} blocked by "
                              f"stop {b.box.stop} box {b.box.box_id}")
    return r


def validate_plan(plan, min_support: float | None = None, lifo: bool | None = None) -> Report:
    ms = plan.params.min_support if min_support is None else min_support
    lf = plan.params.enforce_lifo if lifo is None else lifo
    r = Report()
    seen: set[str] = set()
    for c in plan.containers:
        r.errors.extend(check_container(c, ms, lf).errors)
        for p in c.placements:
            if p.box.box_id in seen:
                r.add(f"{p.box.box_id} placed twice")
            seen.add(p.box.box_id)
    for b, _ in plan.unplaced:
        if b.box_id in seen:
            r.add(f"{b.box_id} both placed and unplaced")
    return r
