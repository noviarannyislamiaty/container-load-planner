"""Optional FastAPI service: POST a packing list, get a plan back."""
from __future__ import annotations

import math

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .models import ItemSpec
from .planner import PlanParams, plan_load
from .report import loading_plan_frame, summary


class ItemIn(BaseModel):
    sku: str
    description: str = ""
    length_cm: int = Field(gt=0)
    width_cm: int = Field(gt=0)
    height_cm: int = Field(gt=0)
    weight_kg: float = Field(ge=0)
    qty: int = Field(ge=0)
    rotation: str = "yaw"
    fragile: bool = False
    max_stack_load_kg: float | None = None
    stop: int = Field(default=1, ge=1)


class PlanRequest(BaseModel):
    items: list[ItemIn]
    container_types: list[str] = ["20GP", "40GP", "40HC"]
    min_support: float = Field(default=0.8, gt=0, le=1)
    iterations: int = Field(default=10, ge=0, le=200)


app = FastAPI(title="Container Load Planner", version="1.0.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/plan")
def make_plan(req: PlanRequest):
    try:
        items = [ItemSpec(sku=i.sku, description=i.description, length=i.length_cm, width=i.width_cm,
                          height=i.height_cm, weight=i.weight_kg, qty=i.qty, rotation=i.rotation,
                          fragile=i.fragile,
                          max_stack_load=math.inf if i.max_stack_load_kg is None else i.max_stack_load_kg,
                          stop=i.stop) for i in req.items]
        params = PlanParams(container_types=tuple(req.container_types), min_support=req.min_support,
                            iterations=req.iterations)
        plan = plan_load(items, params)
    except (ValueError, KeyError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {
        "summary": summary(plan),
        "placements": loading_plan_frame(plan).to_dict("records"),
        "unplaced": [{"box_id": b.box_id, "reason": r} for b, r in plan.unplaced],
    }
