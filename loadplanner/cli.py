"""Command line: generate | plan | demo."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .data import generate_packing_list, load_packing_list
from .planner import PlanParams, plan_load
from .render import render_all
from .report import container_frame, summary, write_outputs


def _run(items, args) -> dict:
    params = PlanParams(container_types=tuple(args.types.split(",")), min_support=args.min_support,
                        enforce_lifo=not args.no_lifo, iterations=args.iterations, seed=args.seed)
    plan = plan_load(items, params)
    out = Path(args.out)
    write_outputs(plan, out)
    if not args.no_render:
        render_all(plan, out)
    s = summary(plan)
    (out / "summary.json").write_text(json.dumps(s, indent=2, default=str))
    print(container_frame(plan).to_string(index=False))
    print(json.dumps({k: v for k, v in s.items() if k != "violations"}, indent=2, default=str))
    return s


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="loadplanner", description="3D container load planner")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate", help="write a synthetic packing list CSV")
    g.add_argument("--out", default="data/packing_list.csv")
    g.add_argument("--seed", type=int, default=2026)
    for name in ("plan", "demo"):
        sp = sub.add_parser(name)
        if name == "plan":
            sp.add_argument("csv", help="packing list CSV")
        sp.add_argument("--out", default="outputs")
        sp.add_argument("--types", default="20GP,40GP,40HC")
        sp.add_argument("--min-support", type=float, default=0.8)
        sp.add_argument("--iterations", type=int, default=30)
        sp.add_argument("--seed", type=int, default=7)
        sp.add_argument("--no-lifo", action="store_true")
        sp.add_argument("--no-render", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "generate":
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        generate_packing_list(args.seed).to_csv(args.out, index=False)
        print(f"wrote {args.out}")
        return 0
    if args.cmd == "demo":
        csv = Path("data/packing_list.csv")
        csv.parent.mkdir(parents=True, exist_ok=True)
        generate_packing_list(2026).to_csv(csv, index=False)
        print(f"packing list: {csv}")
        items = load_packing_list(csv)
    else:
        items = load_packing_list(args.csv)
    s = _run(items, args)
    return 0 if s["valid"] else 1
