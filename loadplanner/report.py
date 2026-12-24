"""Tabular outputs: loading plan, container summary, unplaced list, Excel workbook."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .planner import Plan
from .validate import validate_plan


def loading_plan_frame(plan: Plan) -> pd.DataFrame:
    rows = []
    for c in plan.containers:
        for p in c.placements:
            rows.append({
                "container": c.index, "container_type": c.ctype.code, "step": p.step,
                "box_id": p.box.box_id, "sku": p.box.sku, "stop": p.box.stop,
                "x_cm": p.x, "y_cm": p.y, "z_cm": p.z,
                "len_cm": p.l, "wid_cm": p.w, "hgt_cm": p.h,
                "rotated": p.rotated, "weight_kg": p.box.weight, "fragile": p.box.fragile,
            })
    cols = ["container", "container_type", "step", "box_id", "sku", "stop", "x_cm", "y_cm", "z_cm",
            "len_cm", "wid_cm", "hgt_cm", "rotated", "weight_kg", "fragile"]
    return pd.DataFrame(rows, columns=cols)


def container_frame(plan: Plan) -> pd.DataFrame:
    rows = []
    for c in plan.containers:
        ox, oy = c.cog_offset_pct()
        rows.append({
            "container": c.index, "type": c.ctype.code, "boxes": len(c.placements),
            "volume_util_pct": round(100 * c.utilization, 1),
            "weight_kg": round(c.weight, 1), "weight_util_pct": round(100 * c.weight_utilization, 1),
            "cog_offset_length_pct": round(ox, 1), "cog_offset_width_pct": round(oy, 1),
            "cost": c.ctype.cost,
        })
    return pd.DataFrame(rows)


def summary(plan: Plan) -> dict:
    v = validate_plan(plan)
    return {
        "containers_used": len(plan.containers),
        "container_mix": {t: sum(1 for c in plan.containers if c.ctype.code == t)
                          for t in sorted({c.ctype.code for c in plan.containers})},
        "boxes_placed": plan.n_boxes_placed,
        "boxes_unplaced": len(plan.unplaced),
        "overall_volume_util_pct": round(100 * plan.overall_utilization, 1),
        "lower_bound_containers": plan.lb_containers,
        "container_gap_pct": round(100 * plan.container_gap, 1),
        "plan_cost": plan.cost,
        "lower_bound_cost": plan.lb_cost,
        "lower_bound_mix": plan.lb_mix,
        "cost_gap_pct": round(100 * plan.cost_gap, 1),
        "runtime_s": round(plan.runtime_s, 2),
        "local_search_iterations": len(plan.history) - 1,
        "valid": v.ok,
        "violations": v.errors[:20],
    }


def unplaced_frame(plan: Plan) -> pd.DataFrame:
    return pd.DataFrame([{"box_id": b.box_id, "sku": b.sku, "reason": r} for b, r in plan.unplaced],
                        columns=["box_id", "sku", "reason"])


def write_outputs(plan: Plan, out_dir: str | Path) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    lp = loading_plan_frame(plan)
    paths = {"loading_plan_csv": out / "loading_plan.csv", "excel": out / "loading_plan.xlsx"}
    lp.to_csv(paths["loading_plan_csv"], index=False)
    s = summary(plan)
    with pd.ExcelWriter(paths["excel"], engine="openpyxl") as xw:
        pd.DataFrame([(k, str(v)) for k, v in s.items()], columns=["metric", "value"]).to_excel(
            xw, sheet_name="Summary", index=False)
        container_frame(plan).to_excel(xw, sheet_name="Containers", index=False)
        lp.to_excel(xw, sheet_name="LoadingPlan", index=False)
        unplaced_frame(plan).to_excel(xw, sheet_name="Unplaced", index=False)
        pd.DataFrame(plan.history).to_excel(xw, sheet_name="LocalSearch", index=False)
    return paths
