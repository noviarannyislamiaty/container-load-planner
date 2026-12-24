import json
import math

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from loadplanner.api import app
from loadplanner.cli import main
from loadplanner.data import COLUMNS, generate_packing_list, items_from_frame, load_packing_list
from loadplanner.models import ItemSpec
from loadplanner.planner import PlanParams, plan_load
from loadplanner.render import render_all
from loadplanner.report import container_frame, loading_plan_frame, summary, write_outputs


@pytest.fixture(scope="module")
def plan():
    items = [ItemSpec("A", "", 120, 80, 60, 40, 6, stop=2), ItemSpec("B", "", 60, 40, 40, 10, 8, stop=1),
             ItemSpec("G", "", 50, 50, 100, 8, 2, rotation="none", fragile=True, stop=1)]
    return plan_load(items, PlanParams(iterations=2))


def test_generator_is_deterministic_and_complete():
    a, b = generate_packing_list(seed=3), generate_packing_list(seed=3)
    pd.testing.assert_frame_equal(a, b)
    assert list(a.columns) == COLUMNS
    assert set(a["stop"]) == {1, 2, 3}
    assert (a.loc[a["fragile"], "max_stack_load_kg"] == 0).all()


def test_csv_roundtrip(tmp_path):
    df = generate_packing_list(seed=4)
    path = tmp_path / "pl.csv"
    df.to_csv(path, index=False)
    items = load_packing_list(path)
    assert sum(i.qty for i in items) == df["qty"].sum()
    assert {i.rotation for i in items} <= {"none", "yaw", "any"}


def test_missing_column_rejected():
    with pytest.raises(ValueError, match="missing"):
        items_from_frame(pd.DataFrame([{"sku": "A", "length_cm": 1}]))


def test_blank_stack_load_and_text_booleans():
    df = pd.DataFrame([{"sku": "A", "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_kg": 1,
                        "qty": 1, "fragile": "yes", "max_stack_load_kg": float("nan")}])
    it = items_from_frame(df)[0]
    assert it.fragile is True and math.isinf(it.max_stack_load) and it.rotation == "yaw" and it.stop == 1


def test_loading_plan_frame(plan):
    lp = loading_plan_frame(plan)
    assert len(lp) == plan.n_boxes_placed
    assert lp["box_id"].is_unique
    assert {"container", "step", "x_cm", "rotated", "stop"} <= set(lp.columns)


def test_summary_and_container_frame(plan):
    s = summary(plan)
    assert s["valid"] is True and s["boxes_unplaced"] == 0
    assert s["containers_used"] == len(container_frame(plan))
    assert s["container_gap_pct"] >= 0


def test_write_outputs_and_renders(plan, tmp_path):
    paths = write_outputs(plan, tmp_path)
    xl = pd.ExcelFile(paths["excel"])
    assert set(xl.sheet_names) == {"Summary", "Containers", "LoadingPlan", "Unplaced", "LocalSearch"}
    pngs = render_all(plan, tmp_path)
    assert len(pngs) == 2 * len(plan.containers) + 1
    assert all(p.stat().st_size > 5000 for p in pngs)


def test_cli_plan(tmp_path, monkeypatch):
    csv = tmp_path / "in.csv"
    generate_packing_list(seed=9, scale=0.25).to_csv(csv, index=False)
    out = tmp_path / "out"
    rc = main(["plan", str(csv), "--out", str(out), "--iterations", "0", "--no-render"])
    assert rc == 0
    s = json.loads((out / "summary.json").read_text())
    assert s["valid"] and (out / "loading_plan.csv").exists()


def test_cli_generate(tmp_path):
    out = tmp_path / "g.csv"
    assert main(["generate", "--out", str(out), "--seed", "1"]) == 0
    assert len(pd.read_csv(out)) > 0


def test_api_health_and_plan():
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    body = {"items": [{"sku": "A", "length_cm": 100, "width_cm": 50, "height_cm": 50, "weight_kg": 20, "qty": 5},
                      {"sku": "X", "length_cm": 2000, "width_cm": 50, "height_cm": 50, "weight_kg": 20, "qty": 1}],
            "iterations": 0}
    r = client.post("/plan", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["summary"]["boxes_placed"] == 5
    assert [u["box_id"] for u in data["unplaced"]] == ["X#001"]


def test_api_rejects_bad_rotation():
    client = TestClient(app)
    body = {"items": [{"sku": "A", "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_kg": 1, "qty": 1,
                       "rotation": "spin"}]}
    assert client.post("/plan", json=body).status_code == 422
