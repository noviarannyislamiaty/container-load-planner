# 3D Container Load Planner (Bin Packing)

A Python tool that turns a packing list into a container loading plan: how many
containers, which type (20ft / 40ft / 40ft high cube), and the exact 3D position,
orientation and loading step of every carton. It respects the rules a warehouse
crew actually cares about: no overlap, cartons inside the walls, enough base
support, payload, "this side up", fragile items, stacking limits and the order of
delivery stops.

> Client and data are fictional. **Oakhollow Exports (fictional)** ships boxed
> furniture to retailers. All SKUs, dimensions and weights are generated in code.

## Client problem

Oakhollow's planners used a spreadsheet and experience to decide container bookings.
Two things went wrong regularly:

1. Over-booking: a second 40ft container was booked "to be safe", or a 40HC where a
   cheaper mix would have done.
2. Multi-drop trips: cartons for the first retailer ended up behind cartons for the
   last one, so the truck crew had to unload and reload at every stop.

They wanted a planner that reads the packing list they already export, proposes the
container mix, shows the crew a step-by-step loading sequence with pictures, and says
honestly how far the plan is from the best possible one.

## Solution

| Rule | How it is enforced |
|---|---|
| No overlap, inside container | vectorised box-box test (numpy) on every candidate |
| Orientation | per SKU: `none` (fixed), `yaw` (turn on the floor, keep height), `any` (6 orientations) |
| Base support | at least 80 % of the footprint on the floor or on top faces at exactly that height (configurable) |
| Fragile / non-stackable | nothing may rest on the carton |
| Max stack load | weight is propagated down the stack in proportion to contact area; every carton's limit is checked |
| Payload | per container type |
| LIFO by delivery stop | a carton for an earlier stop is never behind (towards the front wall, overlapping in the y-z view) or underneath a carton for a later stop |
| Loading order | every carton is loaded after the cartons it rests on |

**Algorithm**

1. *Ordering*: last delivery stop first, then stackable before fragile, then big
   before small (several sort keys are tried).
2. *Extreme-point packer*: a carton is tried at every extreme point (corners created
   by already placed cartons, plus their projections onto walls and lower faces) in
   every allowed orientation; candidates are ranked deepest, lowest, left-most and the
   first one that passes all rules wins.
3. *Container choice*: for each new container every allowed type is trial-packed. If
   one type takes all the remaining cartons the cheapest such type is used, otherwise
   the type with the most packed volume per cost unit.
4. *Local search*: alternative sort keys, then random swaps of cartons inside the same
   stop group; a repack is kept only if it improves (unplaced, cost, containers,
   fill of the leading containers). Seeded, so results are reproducible.
5. *Lower bounds*: container count `max(ceil(volume / largest volume), ceil(weight / largest payload))`
   and a cost bound from the cheapest container mix whose volume and payload cover the
   cargo (enumerated exactly). Gaps are reported against both.

## Architecture

```mermaid
flowchart LR
    CSV[packing_list.csv] --> D[data.py<br/>parse + validate]
    D --> P[planner.py<br/>type choice + local search]
    P --> K[packer.py<br/>extreme-point packer]
    P --> B[bounds.py<br/>volume / weight / cost LB]
    P --> V[validate.py<br/>independent checker]
    P --> R[report.py<br/>CSV + Excel + summary]
    P --> G[render.py<br/>3D + top view PNG]
    P --> A[api.py<br/>FastAPI POST /plan]
```

`validate.py` does not reuse the packer's code: it re-checks every rule with plain
pairwise loops, and the tests use it as the oracle.

## How to run

```bash
pip install -r requirements.txt
python -m loadplanner demo                     # generate data, plan, write outputs/
python -m loadplanner generate --out data/packing_list.csv
python -m loadplanner plan data/packing_list.csv --out outputs --types 20GP,40GP,40HC --iterations 30
python -m loadplanner plan data/packing_list.csv --no-lifo --min-support 0.7
uvicorn loadplanner.api:app --reload             # POST /plan with JSON items
python -m pytest -q
```

Packing list columns: `sku, description, length_cm, width_cm, height_cm, weight_kg, qty,
rotation (none|yaw|any), fragile, max_stack_load_kg (blank = unlimited), stop`.

Outputs in `outputs/`: `loading_plan.csv`, `loading_plan.xlsx` (Summary, Containers,
LoadingPlan, Unplaced, LocalSearch sheets), `summary.json`, `container_<n>_3d.png`,
`container_<n>_top.png`, `utilization_summary.png`.

## Measured results (demo data, `python -m loadplanner demo`)

Packing list: 27 SKU lines, 189 cartons, 84.8 m³, 7,739 kg, 3 delivery stops
(61 / 55 / 73 cartons), 6 fragile cartons, mixed rotation rules.

| Container | Type | Cartons | Volume used | Weight | CoG offset (length / width) |
|---|---|---|---|---|---|
| 1 | 40ft standard | 136 | 75.1 % | 5,406 kg | +3.8 % / +1.3 % |
| 2 | 40ft standard | 53 | 50.4 % | 2,333 kg | -12.2 % / +0.5 % |

* All 189 cartons placed; independent validator: **0 violations**.
* Containers used **2** vs lower bound **2** (0 % gap).
* Cost 5,800 vs cost lower bound 4,700 (1x 40ft + 1x 20ft by volume): **23.4 % gap**.
  The bound ignores geometry, LIFO and support, so part of this gap is not reachable;
  at the 74-75 % density the packer achieves, 84.8 m³ does not fit in a 40ft + 20ft pair.
* Overall volume utilisation 62.7 % (the second container is a half-full tail).
* Effect of the rules (constructive pass only, same data): with LIFO 2x 40GP,
  cost 5,800; without LIFO the greedy picked 40HC + 40GP, cost 6,000; 40HC only, cost 6,200.
  The local search moved container 1 from 73.7 % to 75.1 % fill (2 of 30 moves accepted).
* Runtime: 1.5 s for the constructive pass; 27-47 s for the full demo with 30
  local-search repacks (shared 4-core cloud VM, Python 3.13, timing varies with load).

![3D view of container 1](outputs/container_1_3d.png)
![Top view of container 1](outputs/container_1_top.png)

## What is tested / what is not

91 pytest tests (`python -m pytest -q`, about 8 s):

* **Validator on hand-built layouts**: overlap vs touching faces, bounds, floating and
  partly supported cartons, resting on fragile, stack load propagated two levels and
  split by contact area, payload, forbidden orientation, LIFO behind/under/side-by-side,
  loading-before-support, duplicates.
* **Packer**: perfect fill of 8 cubes (100 %), leftovers, rotation needed to fit, yaw keeps
  height, fragile column, stack-limit column, payload, min-support overhang, LIFO depth order,
  oversize carton; 20 random instances (60 cartons, mixed rules) all checked by the validator.
* **Planner**: every carton placed or reported exactly once, plan valid, never below
  container/cost lower bounds, determinism with a fixed seed, local search never worse,
  restricted types, too-large / too-heavy cartons reported, 40ft-only and 40HC-only
  cartons, payload-driven container count, empty input, unknown type.
* **IO / outputs**: generator determinism, CSV round-trip, missing columns, text booleans,
  Excel sheets, PNG renders, CLI `plan`/`generate`, FastAPI `/health` and `/plan`, 422 on bad input.

Not tested or not modelled:

* Real-world physics beyond the rules above: axle-load distribution, lashing/dunnage,
  dynamic stability in transit, crushing of carton walls (only a kg limit per carton).
* The CoG offset is reported, not optimised or constrained.
* No proof of optimality; the cost lower bound is loose because it ignores geometry.
* LIFO uses a strict geometric rule (no partial-unload re-handling).
* Cartons are rectangular; no cylinders, pallets as units or mixed-pallet building.
* Runtime was measured on one data set only; very large lists (thousands of cartons)
  were not benchmarked.
