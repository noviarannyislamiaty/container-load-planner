"""Packing-list IO and a synthetic demo generator (fictional client, fictional SKUs)."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from .models import ItemSpec

COLUMNS = ["sku", "description", "length_cm", "width_cm", "height_cm", "weight_kg", "qty",
           "rotation", "fragile", "max_stack_load_kg", "stop"]

# Catalogue of the fictional "Oakhollow Exports" furniture line (boxed dimensions).
_CATALOGUE = [
    # sku, description, l, w, h, kg, rotation, fragile, max stack load kg
    ("OH-SOFA3", "3-seat sofa", 215, 95, 85, 68, "yaw", False, 120),
    ("OH-SOFA2", "2-seat sofa", 165, 92, 85, 52, "yaw", False, 120),
    ("OH-ARMCH", "Armchair", 92, 88, 86, 31, "yaw", False, 80),
    ("OH-DTAB6", "Dining table 6p (flat)", 185, 98, 18, 58, "any", False, 300),
    ("OH-DCHR2", "Dining chairs x2", 62, 55, 98, 21, "yaw", False, 90),
    ("OH-WARD2", "Wardrobe 2-door (flat)", 205, 62, 22, 74, "any", False, 350),
    ("OH-BED160", "Bed frame 160 (flat)", 210, 45, 25, 61, "any", False, 300),
    ("OH-MATT160", "Mattress 160 rolled", 165, 42, 42, 32, "any", False, 60),
    ("OH-SIDEB", "Sideboard", 162, 48, 82, 66, "yaw", False, 150),
    ("OH-COFT", "Coffee table", 122, 68, 45, 27, "yaw", False, 100),
    ("OH-BOOK5", "Bookcase 5-shelf (flat)", 190, 40, 16, 39, "any", False, 250),
    ("OH-DESK", "Writing desk (flat)", 132, 70, 14, 33, "any", False, 250),
    ("OH-NTAB", "Night table", 52, 42, 58, 14, "yaw", False, 70),
    ("OH-MIRR", "Floor mirror", 182, 78, 12, 24, "none", True, 0),
    ("OH-LAMP", "Ceramic floor lamp", 48, 48, 165, 9, "none", True, 0),
    ("OH-GLCAB", "Glass display cabinet", 92, 45, 186, 57, "none", True, 0),
    ("OH-RUG", "Rug roll 200x300", 205, 32, 32, 21, "any", False, 80),
    ("OH-STOOL", "Bar stools x2", 50, 45, 80, 12, "any", False, 60),
]


def generate_packing_list(seed: int = 2026, n_stops: int = 3, scale: float = 1.0) -> pd.DataFrame:
    """Random order mix over the catalogue, spread across delivery stops."""
    rng = np.random.default_rng(seed)
    rows = []
    for stop in range(1, n_stops + 1):
        picks = rng.choice(len(_CATALOGUE), size=min(9, len(_CATALOGUE)), replace=False)
        for k in sorted(picks):
            sku, desc, l, w, h, kg, rot, frag, msl = _CATALOGUE[k]
            qty = max(1, int(round(rng.integers(2, 13) * scale)))
            if frag:
                qty = max(1, qty // 3)
            rows.append([f"{sku}-S{stop}", desc, l, w, h, kg, qty, rot, frag,
                         msl if not frag else 0, stop])
    return pd.DataFrame(rows, columns=COLUMNS)


def _bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() in {"1", "true", "yes", "y"}
    return bool(v)


def items_from_frame(df: pd.DataFrame) -> list[ItemSpec]:
    missing = [c for c in ["sku", "length_cm", "width_cm", "height_cm", "weight_kg", "qty"] if c not in df.columns]
    if missing:
        raise ValueError(f"packing list is missing columns: {missing}")
    items = []
    for r in df.to_dict("records"):
        msl = r.get("max_stack_load_kg", math.inf)
        msl = math.inf if msl is None or (isinstance(msl, float) and math.isnan(msl)) or msl == "" else float(msl)
        items.append(ItemSpec(
            sku=str(r["sku"]),
            description=str(r.get("description", "") or ""),
            length=int(r["length_cm"]), width=int(r["width_cm"]), height=int(r["height_cm"]),
            weight=float(r["weight_kg"]), qty=int(r["qty"]),
            rotation=str(r.get("rotation", "yaw") or "yaw").strip().lower(),
            fragile=_bool(r.get("fragile", False)),
            max_stack_load=msl,
            stop=int(r.get("stop", 1) or 1),
        ))
    return items


def load_packing_list(path: str | Path) -> list[ItemSpec]:
    return items_from_frame(pd.read_csv(path))
