"""Matplotlib renders: one 3D view and one top view per container, plus a summary chart."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402

from .models import LoadedContainer  # noqa: E402

# categorical slots 1-3 (validated all-pairs set); fragile boxes get a hatch/edge
STOP_COLORS = ["#257de0", "#f47230", "#00b894"]
OTHER = "#9c9c9c"
TEXT = "#191919"
MUTED = "#666666"


def stop_color(stop: int) -> str:
    return STOP_COLORS[stop - 1] if 1 <= stop <= len(STOP_COLORS) else OTHER


def _faces(x, y, z, l, w, h):
    X, Y, Z = x + l, y + w, z + h
    return [
        [(x, y, z), (X, y, z), (X, Y, z), (x, Y, z)],
        [(x, y, Z), (X, y, Z), (X, Y, Z), (x, Y, Z)],
        [(x, y, z), (X, y, z), (X, y, Z), (x, y, Z)],
        [(x, Y, z), (X, Y, z), (X, Y, Z), (x, Y, Z)],
        [(x, y, z), (x, Y, z), (x, Y, Z), (x, y, Z)],
        [(X, y, z), (X, Y, z), (X, Y, Z), (X, y, Z)],
    ]


def _legend(stops, fragile_any):
    handles = [Patch(facecolor=stop_color(s), edgecolor="white", label=f"Stop {s}") for s in stops]
    if fragile_any:
        handles.append(Patch(facecolor="white", edgecolor=TEXT, hatch="///", label="Fragile (no stacking)"))
    return handles


def render_3d(c: LoadedContainer, path: str | Path) -> Path:
    t = c.ctype
    fig = plt.figure(figsize=(12, 5.0), dpi=130)
    ax = fig.add_subplot(111, projection="3d")
    for p in c.placements:
        poly = Poly3DCollection(_faces(p.x, p.y, p.z, p.l, p.w, p.h),
                                facecolor=stop_color(p.box.stop), edgecolor="white", linewidths=0.5,
                                alpha=0.55 if p.box.fragile else 0.9)
        ax.add_collection3d(poly)
    ax.add_collection3d(Poly3DCollection(_faces(0, 0, 0, t.length, t.width, t.height),
                                         facecolor=(0, 0, 0, 0), edgecolor=MUTED, linewidths=0.6))
    ax.set_xlim(0, t.length)
    ax.set_ylim(0, t.width)
    ax.set_zlim(0, t.height)
    ax.set_box_aspect((t.length, t.width, t.height), zoom=1.1)
    ax.view_init(elev=22, azim=-58)
    ax.set_xlabel("length (cm) - door at right", color=MUTED, labelpad=10)
    ax.set_ylabel("width", color=MUTED)
    ax.set_zlabel("height", color=MUTED)
    ax.tick_params(colors=MUTED, labelsize=7)
    ox, oy = c.cog_offset_pct()
    ax.set_title(f"Container {c.index} ({t.name}): {len(c.placements)} boxes, "
                 f"{100 * c.utilization:.1f}% volume, {c.weight:,.0f} kg, "
                 f"CoG offset {ox:+.1f}% L / {oy:+.1f}% W", color=TEXT, fontsize=10)
    stops = sorted({p.box.stop for p in c.placements})
    ax.legend(handles=_legend(stops, any(p.box.fragile for p in c.placements)),
              loc="upper left", frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return Path(path)


def render_top(c: LoadedContainer, path: str | Path) -> Path:
    t = c.ctype
    fig, ax = plt.subplots(figsize=(11, 3.0), dpi=130)
    for p in sorted(c.placements, key=lambda q: q.z1):  # higher boxes drawn last (visible from above)
        ax.add_patch(Rectangle((p.x, p.y), p.l, p.w, facecolor=stop_color(p.box.stop), edgecolor="white",
                               linewidth=1.0, hatch="///" if p.box.fragile else None))
    ax.add_patch(Rectangle((0, 0), t.length, t.width, fill=False, edgecolor=MUTED, linewidth=0.8))
    cx, cy, _ = c.center_of_gravity()
    ax.plot([cx], [cy], marker="X", markersize=10, color=TEXT, markeredgecolor="white")
    ax.annotate("centre of gravity", (cx, cy), xytext=(8, 8), textcoords="offset points", color=TEXT, fontsize=8)
    ax.axvline(t.length / 2, color=MUTED, linewidth=0.6, linestyle=":")
    ax.set_xlim(-5, t.length + 5)
    ax.set_ylim(-5, t.width + 5)
    ax.set_aspect("equal")
    ax.set_xlabel("length (cm); door at right", color=MUTED)
    ax.tick_params(colors=MUTED, labelsize=7)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(f"Container {c.index} top view (topmost box visible)", color=TEXT, fontsize=10, loc="left")
    stops = sorted({p.box.stop for p in c.placements})
    ax.legend(handles=_legend(stops, any(p.box.fragile for p in c.placements)),
              loc="upper left", bbox_to_anchor=(1.0, 1.0), frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return Path(path)


def render_summary(plan, path: str | Path) -> Path:
    """Volume utilisation per container (single series, direct labels)."""
    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=130)
    labels = [f"#{c.index} {c.ctype.code}" for c in plan.containers]
    vals = [100 * c.utilization for c in plan.containers]
    bars = ax.barh(labels, vals, color=STOP_COLORS[0], height=0.5)
    for b, v in zip(bars, vals):
        ax.text(v + 1, b.get_y() + b.get_height() / 2, f"{v:.1f}%", va="center", color=TEXT, fontsize=9)
    ax.set_xlim(0, 100)
    ax.invert_yaxis()
    ax.set_xlabel("volume utilisation (%)", color=MUTED)
    ax.tick_params(colors=MUTED)
    ax.grid(axis="x", color="#e5e5e5", linewidth=0.6)
    ax.set_axisbelow(True)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.set_title(f"{plan.n_boxes_placed} boxes in {len(plan.containers)} containers "
                 f"(lower bound {plan.lb_containers}); overall {100 * plan.overall_utilization:.1f}%",
                 color=TEXT, fontsize=10, loc="left")
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return Path(path)


def render_all(plan, out_dir: str | Path) -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for c in plan.containers:
        paths.append(render_3d(c, out / f"container_{c.index}_3d.png"))
        paths.append(render_top(c, out / f"container_{c.index}_top.png"))
    paths.append(render_summary(plan, out / "utilization_summary.png"))
    return paths
