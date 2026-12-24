"""Core data structures. All lengths are integer centimetres, weights in kg.

Coordinate frame of a container: x runs from the front wall (x=0) to the door
(x=length), y across the width, z up from the floor. Boxes for the last delivery
stop are loaded deepest (small x); boxes for the first stop end up near the door.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import permutations
import math

ROTATION_MODES = ("none", "yaw", "any")


@dataclass(frozen=True)
class ItemSpec:
    """One line of a packing list (a SKU with a quantity)."""

    sku: str
    description: str
    length: int
    width: int
    height: int
    weight: float
    qty: int
    rotation: str = "yaw"  # none | yaw (turn on the floor) | any (all 6 orientations)
    fragile: bool = False  # nothing may be stacked on top
    max_stack_load: float = math.inf  # kg that may rest on top of one box
    stop: int = 1  # delivery stop order, 1 = unloaded first

    def __post_init__(self) -> None:
        if min(self.length, self.width, self.height) <= 0:
            raise ValueError(f"{self.sku}: dimensions must be positive")
        if self.weight < 0:
            raise ValueError(f"{self.sku}: weight must be >= 0")
        if self.qty < 0:
            raise ValueError(f"{self.sku}: qty must be >= 0")
        if self.rotation not in ROTATION_MODES:
            raise ValueError(f"{self.sku}: rotation must be one of {ROTATION_MODES}")
        if self.max_stack_load < 0:
            raise ValueError(f"{self.sku}: max_stack_load must be >= 0")
        if self.stop < 1:
            raise ValueError(f"{self.sku}: stop must be >= 1")


@dataclass(frozen=True)
class Box:
    """A single physical carton."""

    box_id: str
    sku: str
    length: int
    width: int
    height: int
    weight: float
    rotation: str = "yaw"
    fragile: bool = False
    max_stack_load: float = math.inf
    stop: int = 1

    @property
    def volume(self) -> int:
        return self.length * self.width * self.height

    @property
    def stack_limit(self) -> float:
        """Load in kg the box accepts on its top face (0 for fragile)."""
        return 0.0 if self.fragile else self.max_stack_load

    def orientations(self) -> list[tuple[int, int, int]]:
        l, w, h = self.length, self.width, self.height
        if self.rotation == "none":
            cands = [(l, w, h)]
        elif self.rotation == "yaw":
            cands = [(l, w, h), (w, l, h)]
        else:
            cands = list(permutations((l, w, h)))
        out: list[tuple[int, int, int]] = []
        for c in cands:
            if c not in out:
                out.append(c)
        return out


def expand_items(items: list[ItemSpec]) -> list[Box]:
    boxes: list[Box] = []
    for it in items:
        for k in range(it.qty):
            boxes.append(
                Box(
                    box_id=f"{it.sku}#{k + 1:03d}",
                    sku=it.sku,
                    length=it.length,
                    width=it.width,
                    height=it.height,
                    weight=it.weight,
                    rotation=it.rotation,
                    fragile=it.fragile,
                    max_stack_load=it.max_stack_load,
                    stop=it.stop,
                )
            )
    return boxes


@dataclass(frozen=True)
class ContainerType:
    code: str
    name: str
    length: int
    width: int
    height: int
    max_payload: float
    cost: float  # planning rate per container (fictional currency units)

    @property
    def volume(self) -> int:
        return self.length * self.width * self.height

    @property
    def dims(self) -> tuple[int, int, int]:
        return (self.length, self.width, self.height)


# Typical ISO dry-container inner dimensions; costs are illustrative planning rates.
CONTAINER_TYPES: dict[str, ContainerType] = {
    "20GP": ContainerType("20GP", "20ft standard", 589, 235, 239, 28200, 1800),
    "40GP": ContainerType("40GP", "40ft standard", 1203, 235, 239, 26700, 2900),
    "40HC": ContainerType("40HC", "40ft high cube", 1203, 235, 269, 26500, 3100),
}


@dataclass
class Placement:
    box: Box
    x: int
    y: int
    z: int
    l: int
    w: int
    h: int
    step: int = 0  # loading step inside its container (1-based)

    @property
    def x1(self) -> int:
        return self.x + self.l

    @property
    def y1(self) -> int:
        return self.y + self.w

    @property
    def z1(self) -> int:
        return self.z + self.h

    @property
    def rotated(self) -> bool:
        return (self.l, self.w, self.h) != (self.box.length, self.box.width, self.box.height)


@dataclass
class LoadedContainer:
    index: int
    ctype: ContainerType
    placements: list[Placement] = field(default_factory=list)

    @property
    def weight(self) -> float:
        return float(sum(p.box.weight for p in self.placements))

    @property
    def volume_used(self) -> int:
        return sum(p.box.volume for p in self.placements)

    @property
    def utilization(self) -> float:
        return self.volume_used / self.ctype.volume

    @property
    def weight_utilization(self) -> float:
        return self.weight / self.ctype.max_payload

    def center_of_gravity(self) -> tuple[float, float, float]:
        w = self.weight
        if w <= 0:
            return (self.ctype.length / 2, self.ctype.width / 2, 0.0)
        cx = sum(p.box.weight * (p.x + p.l / 2) for p in self.placements) / w
        cy = sum(p.box.weight * (p.y + p.w / 2) for p in self.placements) / w
        cz = sum(p.box.weight * (p.z + p.h / 2) for p in self.placements) / w
        return (cx, cy, cz)

    def cog_offset_pct(self) -> tuple[float, float]:
        """CoG offset from the floor centre, as % of length and % of width."""
        cx, cy, _ = self.center_of_gravity()
        return (
            100.0 * (cx - self.ctype.length / 2) / self.ctype.length,
            100.0 * (cy - self.ctype.width / 2) / self.ctype.width,
        )
