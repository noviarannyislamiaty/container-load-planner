"""Multi-container planning: container-type choice, greedy fill and local search."""
from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

from .bounds import container_count_lb, cost_lb
from .models import CONTAINER_TYPES, Box, ContainerType, ItemSpec, LoadedContainer, expand_items
from .packer import fits_somewhere, pack_container


@dataclass
class PlanParams:
    container_types: tuple[str, ...] = ("20GP", "40GP", "40HC")
    min_support: float = 0.8
    enforce_lifo: bool = True
    iterations: int = 30  # local-search repacks after the constructive solution
    seed: int = 7
    time_limit_s: float = 60.0


@dataclass
class Plan:
    containers: list[LoadedContainer]
    unplaced: list[tuple[Box, str]]
    params: PlanParams
    lb_containers: int = 0
    lb_cost: float = 0.0
    lb_mix: dict[str, int] = field(default_factory=dict)
    runtime_s: float = 0.0
    history: list[dict] = field(default_factory=list)

    @property
    def cost(self) -> float:
        return sum(c.ctype.cost for c in self.containers)

    @property
    def n_boxes_placed(self) -> int:
        return sum(len(c.placements) for c in self.containers)

    @property
    def overall_utilization(self) -> float:
        cap = sum(c.ctype.volume for c in self.containers)
        return sum(c.volume_used for c in self.containers) / cap if cap else 0.0

    @property
    def container_gap(self) -> float:
        return (len(self.containers) - self.lb_containers) / self.lb_containers if self.lb_containers else 0.0

    @property
    def cost_gap(self) -> float:
        return (self.cost - self.lb_cost) / self.lb_cost if self.lb_cost else 0.0

    def objective(self) -> tuple:
        # fewer unplaced, cheaper, fewer containers, then fuller leading containers
        return (len(self.unplaced), self.cost, len(self.containers),
                -sum(c.utilization ** 2 for c in self.containers))


# ---------------------------------------------------------------- ordering
SORT_KEYS = {
    "volume": lambda b: (-b.volume, -b.length * b.width, b.box_id),
    "base_area": lambda b: (-max(b.length * b.width, b.length * b.height, b.width * b.height), -b.volume, b.box_id),
    "height": lambda b: (-b.height, -b.volume, b.box_id),
    "longest_side": lambda b: (-max(b.length, b.width, b.height), -b.volume, b.box_id),
    "weight": lambda b: (-b.weight, -b.volume, b.box_id),
}


def initial_order(boxes: list[Box], key: str = "volume") -> list[Box]:
    """Last delivery stop first (deepest), heavy-and-big first inside a stop,
    stackable boxes before fragile ones so fragile cartons end up on top."""
    k = SORT_KEYS[key]
    return sorted(boxes, key=lambda b: (-b.stop, b.fragile, k(b)))


# ---------------------------------------------------------------- construction
def _build(order: list[Box], types: list[ContainerType], p: PlanParams) -> tuple[list[LoadedContainer], list[Box]]:
    remaining = list(order)
    containers: list[LoadedContainer] = []
    while remaining:
        trials = []
        for t in types:
            placed, left = pack_container(t, remaining, p.min_support, p.enforce_lifo)
            if placed:
                trials.append((t, placed, left))
        if not trials:
            break
        finishing = [tr for tr in trials if not tr[2]]
        if finishing:
            t, placed, left = min(finishing, key=lambda tr: (tr[0].cost, tr[0].volume))
        else:
            t, placed, left = max(
                trials, key=lambda tr: (sum(pl.box.volume for pl in tr[1]) / tr[0].cost, -tr[0].cost))
        containers.append(LoadedContainer(len(containers) + 1, t, placed))
        remaining = left
    return containers, remaining


def _perturb(order: list[Box], rng: random.Random) -> list[Box]:
    new = list(order)
    n = len(new)
    if n < 2:
        return new
    for _ in range(rng.randint(1, 4)):
        i = rng.randrange(n)
        # swap with a box of the same stop within a short window
        cand = [j for j in range(max(0, i - 12), min(n, i + 13))
                if j != i and new[j].stop == new[i].stop and new[j].fragile == new[i].fragile]
        if cand:
            j = rng.choice(cand)
            new[i], new[j] = new[j], new[i]
    return new


def plan_load(items: list[ItemSpec] | list[Box], params: PlanParams | None = None) -> Plan:
    p = params or PlanParams()
    t0 = time.perf_counter()
    boxes = expand_items(items) if items and isinstance(items[0], ItemSpec) else list(items)
    types = [CONTAINER_TYPES[c] if isinstance(c, str) else c for c in p.container_types]
    if not types:
        raise ValueError("at least one container type is required")

    unplaced: list[tuple[Box, str]] = []
    ok: list[Box] = []
    for b in boxes:
        if not any(b.weight <= t.max_payload for t in types):
            unplaced.append((b, "heavier than any container payload"))
        elif not any(fits_somewhere(b, t) for t in types):
            unplaced.append((b, "too large for every container in an allowed orientation"))
        else:
            ok.append(b)

    def evaluate(order):
        conts, left = _build(order, types, p)
        pl = Plan(conts, unplaced + [(b, "could not be placed under support/stacking/LIFO rules") for b in left], p)
        return pl

    best_order = initial_order(ok, "volume")
    best = evaluate(best_order)
    history = [{"iteration": 0, "move": "sort:volume", "cost": best.cost,
                "containers": len(best.containers), "accepted": True}]
    rng = random.Random(p.seed)
    moves = [f"sort:{k}" for k in SORT_KEYS if k != "volume"]
    it = 0
    while it < p.iterations and time.perf_counter() - t0 < p.time_limit_s and ok:
        it += 1
        if moves:
            mv = moves.pop(0)
            cand_order = initial_order(ok, mv.split(":")[1])
        else:
            mv = "swap"
            cand_order = _perturb(best_order, rng)
        cand = evaluate(cand_order)
        acc = cand.objective() < best.objective()
        if acc:
            best, best_order = cand, cand_order
        history.append({"iteration": it, "move": mv, "cost": cand.cost,
                        "containers": len(cand.containers), "accepted": acc})

    best.lb_containers = container_count_lb(ok, types)
    best.lb_cost, best.lb_mix = cost_lb(ok, types)
    best.history = history
    best.runtime_s = time.perf_counter() - t0
    return best
