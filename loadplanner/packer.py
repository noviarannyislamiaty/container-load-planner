"""Single-container extreme-point packer.

Boxes are offered one at a time. For each box every (extreme point x orientation)
candidate is scored "deepest, lowest, left-most" (x, then z, then y) and the best
candidate that passes every rule is used:

* inside the container, no overlap with placed boxes (vectorised with numpy)
* base support: at least ``min_support`` of the footprint rests on the floor or on
  top faces of boxes at exactly that height
* nothing rests on a fragile box; load on every box (propagated down the stack in
  proportion to contact area) stays within its ``max_stack_load``
* container payload
* LIFO by delivery stop: a box for an earlier stop is never behind (towards the
  front wall, overlapping in the y-z projection) or underneath a box for a later stop
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .models import Box, ContainerType, Placement


@dataclass
class _Rec:
    box: Box
    supporters: list[tuple[int, float]]  # (index, share of this box's downward load)


class ContainerPacker:
    def __init__(self, ctype: ContainerType, min_support: float = 0.8, enforce_lifo: bool = True):
        self.ctype = ctype
        self.min_support = min_support
        self.enforce_lifo = enforce_lifo
        self.dims = np.array(ctype.dims, dtype=np.int64)
        self.p0 = np.zeros((0, 3), dtype=np.int64)
        self.p1 = np.zeros((0, 3), dtype=np.int64)
        self.stops = np.zeros(0, dtype=np.int64)
        self.limits: list[float] = []
        self.load_on: list[float] = []
        self.recs: list[_Rec] = []
        self.placements: list[Placement] = []
        self.weight = 0.0
        self.eps: set[tuple[int, int, int]] = {(0, 0, 0)}

    # ------------------------------------------------------------------ helpers
    def _project(self, pt: tuple[int, int, int], axis: int) -> tuple[int, int, int]:
        """Slide a point along -axis until it hits a box face or the wall."""
        if len(self.p0) == 0:
            q = list(pt)
            q[axis] = 0
            return tuple(q)
        others = [a for a in range(3) if a != axis]
        p = np.array(pt)
        m = np.ones(len(self.p0), dtype=bool)
        for a in others:
            m &= (self.p0[:, a] <= p[a]) & (self.p1[:, a] > p[a])
        m &= self.p1[:, axis] <= p[axis]
        q = list(pt)
        q[axis] = int(self.p1[m, axis].max()) if m.any() else 0
        return tuple(q)

    def _support(self, c0: np.ndarray, d: np.ndarray):
        """Return (ok, supporters) for a candidate position."""
        if c0[2] == 0:
            return True, []
        if len(self.p0) == 0:
            return False, []
        on = self.p1[:, 2] == c0[2]
        ox = np.minimum(self.p1[:, 0], c0[0] + d[0]) - np.maximum(self.p0[:, 0], c0[0])
        oy = np.minimum(self.p1[:, 1], c0[1] + d[1]) - np.maximum(self.p0[:, 1], c0[1])
        area = np.where(on & (ox > 0) & (oy > 0), ox * oy, 0)
        total = int(area.sum())
        if total < self.min_support * d[0] * d[1]:
            return False, []
        idx = np.nonzero(area)[0]
        return True, [(int(i), float(area[i]) / total) for i in idx]

    def _under_existing(self, c0: np.ndarray, c1: np.ndarray) -> bool:
        """True if a placed box would rest on the candidate (it cannot be slid in underneath)."""
        if len(self.p0) == 0:
            return False
        return bool(np.any((self.p0[:, 2] == c1[2]) & (self.p0[:, 0] < c1[0]) & (self.p1[:, 0] > c0[0])
                           & (self.p0[:, 1] < c1[1]) & (self.p1[:, 1] > c0[1])))

    def _lifo_ok(self, c0: np.ndarray, c1: np.ndarray, stop: int) -> bool:
        if not self.enforce_lifo or len(self.p0) == 0:
            return True
        p0, p1 = self.p0, self.p1
        yz = (p0[:, 1] < c1[1]) & (p1[:, 1] > c0[1]) & (p0[:, 2] < c1[2]) & (p1[:, 2] > c0[2])
        xy = (p0[:, 0] < c1[0]) & (p1[:, 0] > c0[0]) & (p0[:, 1] < c1[1]) & (p1[:, 1] > c0[1])
        later = self.stops > stop  # placed boxes unloaded after the new one
        earlier = self.stops < stop
        # new box (earlier stop) must not sit behind or under a later-stop box
        if np.any(later & ((yz & (c1[0] <= p0[:, 0])) | (xy & (c1[2] <= p0[:, 2])))):
            return False
        # new box (later stop) must not sit in front of or on top of an earlier-stop box
        if np.any(earlier & ((yz & (p1[:, 0] <= c0[0])) | (xy & (p1[:, 2] <= c0[2])))):
            return False
        return True

    def _added_loads(self, weight: float, supporters: list[tuple[int, float]]) -> dict[int, float]:
        added: dict[int, float] = {}
        stack = [(j, weight * f) for j, f in supporters]
        while stack:
            j, load = stack.pop()
            added[j] = added.get(j, 0.0) + load
            for k, f in self.recs[j].supporters:
                stack.append((k, load * f))
        return added

    # --------------------------------------------------------------------- API
    def try_place(self, box: Box) -> Placement | None:
        if self.weight + box.weight > self.ctype.max_payload + 1e-9:
            return None
        if not self.eps:
            return None
        eps = np.array(sorted(self.eps), dtype=np.int64).reshape(-1, 3)
        orients = np.array(box.orientations(), dtype=np.int64)
        C = np.repeat(eps, len(orients), axis=0)
        D = np.tile(orients, (len(eps), 1))
        E = C + D
        ok = (E <= self.dims).all(axis=1)
        if not ok.any():
            return None
        C, D, E = C[ok], D[ok], E[ok]
        if len(self.p0):
            ov = ((C[:, None, :] < self.p1[None]) & (E[:, None, :] > self.p0[None])).all(axis=2).any(axis=1)
            C, D, E = C[~ov], D[~ov], E[~ov]
        if len(C) == 0:
            return None
        order = np.lexsort((C[:, 1], C[:, 2], C[:, 0]))
        for i in order:
            c0, d, c1 = C[i], D[i], E[i]
            if self._under_existing(c0, c1):
                continue
            sup_ok, sups = self._support(c0, d)
            if not sup_ok:
                continue
            if any(self.limits[j] <= 0 for j, _ in sups):
                continue
            if not self._lifo_ok(c0, c1, box.stop):
                continue
            added = self._added_loads(box.weight, sups)
            if any(self.load_on[j] + a > self.limits[j] + 1e-6 for j, a in added.items()):
                continue
            return self._commit(box, c0, d, sups, added)
        return None

    def _commit(self, box, c0, d, sups, added) -> Placement:
        for j, a in added.items():
            self.load_on[j] += a
        pl = Placement(box, int(c0[0]), int(c0[1]), int(c0[2]), int(d[0]), int(d[1]), int(d[2]),
                       step=len(self.placements) + 1)
        self.placements.append(pl)
        self.recs.append(_Rec(box, sups))
        self.limits.append(box.stack_limit)
        self.load_on.append(0.0)
        self.weight += box.weight
        self.p0 = np.vstack([self.p0, c0[None]])
        self.p1 = np.vstack([self.p1, (c0 + d)[None]])
        self.stops = np.append(self.stops, box.stop)
        x, y, z = pl.x, pl.y, pl.z
        base = [(x + pl.l, y, z), (x, y + pl.w, z), (x, y, z + pl.h)]
        new = set(base)
        for pt in base:
            for ax in range(3):
                if pt[ax] > 0:
                    new.add(self._project(pt, ax))
        self.eps |= new
        dims = tuple(self.ctype.dims)
        self.eps = {
            p for p in self.eps
            if all(p[a] < dims[a] for a in range(3))
            and not (x <= p[0] < pl.x1 and y <= p[1] < pl.y1 and z <= p[2] < pl.z1)
        }
        return pl


def pack_container(ctype: ContainerType, boxes: list[Box], min_support: float = 0.8,
                   enforce_lifo: bool = True) -> tuple[list[Placement], list[Box]]:
    """Pack boxes (in the given order) into one container; return placed and leftover."""
    pk = ContainerPacker(ctype, min_support, enforce_lifo)
    left: list[Box] = []
    for b in boxes:
        if pk.try_place(b) is None:
            left.append(b)
    return pk.placements, left


def fits_somewhere(box: Box, ctype: ContainerType) -> bool:
    return box.weight <= ctype.max_payload and any(
        l <= ctype.length and w <= ctype.width and h <= ctype.height for l, w, h in box.orientations()
    )
