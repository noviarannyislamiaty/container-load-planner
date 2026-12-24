"""Lower bounds used to judge solution quality."""
from __future__ import annotations

import itertools
import math

from .models import Box, ContainerType


def container_count_lb(boxes: list[Box], types: list[ContainerType]) -> int:
    """No plan can use fewer containers: volume and payload of the largest types."""
    if not boxes:
        return 0
    vol = sum(b.volume for b in boxes)
    wt = sum(b.weight for b in boxes)
    vmax = max(t.volume for t in types)
    wmax = max(t.max_payload for t in types)
    return max(math.ceil(vol / vmax), math.ceil(wt / wmax))


def cost_lb(boxes: list[Box], types: list[ContainerType]) -> tuple[float, dict[str, int]]:
    """Cheapest container mix whose total volume and payload cover the cargo.

    Enumerates small integer counts per type (exact for the 2-3 types used here).
    Geometry is ignored, so this is a valid lower bound on the true cost.
    """
    if not boxes:
        return 0.0, {t.code: 0 for t in types}
    vol = sum(b.volume for b in boxes)
    wt = sum(b.weight for b in boxes)
    caps = [max(math.ceil(vol / t.volume), math.ceil(wt / t.max_payload)) for t in types]
    best = (math.inf, {})
    for counts in itertools.product(*[range(c + 1) for c in caps]):
        v = sum(n * t.volume for n, t in zip(counts, types))
        w = sum(n * t.max_payload for n, t in zip(counts, types))
        if v >= vol and w >= wt:
            cost = sum(n * t.cost for n, t in zip(counts, types))
            if cost < best[0]:
                best = (cost, {t.code: n for n, t in zip(counts, types)})
    return best
