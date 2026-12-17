"""Build the README chart and the social preview from the reconciled sample.

    pip install -r requirements-charts.txt
    python scripts/make_chart.py

Writes assets/gap-breakdown-light.svg, assets/gap-breakdown-dark.svg, assets/gap-breakdown.png
and assets/social-preview.png. Numbers come from a fresh run of the sample, never typed in.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from recon.engine import collect, connect, run_checks  # noqa: E402
from recon.parse import format_minor  # noqa: E402
from recon.workflow import build_checks, load_sources  # noqa: E402

ASSETS = ROOT / "assets"
THEMES = {
    "light": {"surface": "#FBFAF7", "ink": "#1B1F24", "muted": "#5B636D", "grid": "#E4E1DA",
              "teal": "#0F766E", "rust": "#B4532A", "neutral": "#8A939C"},
    "dark": {"surface": "#1C2025", "ink": "#E9ECEF", "muted": "#A3ACB6", "grid": "#30363D",
             "teal": "#2DD4BF", "rust": "#F08A5D", "neutral": "#7D8792"},
}
plt.rcParams["svg.fonttype"] = "path"
plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["svg.hashsalt"] = "reconciliation-workbench"  # stable SVG ids between runs


def sample_numbers() -> dict:
    orders, processor, ledger = load_sources(ROOT / "data" / "sample")
    conn = connect()
    run_id = run_checks(conn, build_checks(orders, processor, ledger, period_start="2026-11-01T00:00",
                                           cutoff="2026-12-01T00:00"))
    check = collect(conn, run_id)["checks"]["processor_vs_ledger"]
    usd = next(s for s in check["currency_summary"] if s["currency"] == "USD")
    counts = check["status_counts"]
    return {"usd": usd, "keys": sum(counts.values()), "matched": counts["matched"]}


def draw(theme: str, numbers: dict, size=(7.2, 3.8), title_size=17, label_size=14):
    c = THEMES[theme]
    usd = numbers["usd"]
    rows = [
        ("Timing items\n(cleared after cutoff)", usd["timing_explained"], c["teal"]),
        ("Unexplained\n(missing or wrong)", usd["unexplained"], c["rust"]),
        ("Not attributed\n(unusable rows)", usd["not_attributed"], c["neutral"]),
    ]
    fig, ax = plt.subplots(figsize=size)
    fig.patch.set_facecolor(c["surface"])
    ax.set_facecolor(c["surface"])
    labels = [r[0] for r in rows][::-1]
    values = [r[1] / 100 for r in rows][::-1]
    colors = [r[2] for r in rows][::-1]
    ax.barh(labels, values, color=colors, height=0.56)
    top = max(values) * 1.32
    for y, (v, raw) in enumerate(zip(values, [r[1] for r in rows][::-1])):
        ax.text(v + top * 0.015, y, format_minor(raw, "USD"), va="center", ha="left", color=c["ink"],
                fontsize=label_size, fontweight="bold")
    ax.set_xlim(0, top)
    ax.set_xlabel("USD, processor net minus ledger", color=c["muted"], fontsize=label_size - 1)
    ax.tick_params(colors=c["muted"], labelsize=label_size - 1, length=0)
    for label in ax.get_yticklabels():
        label.set_color(c["ink"])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(c["grid"])
    ax.xaxis.grid(True, color=c["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    gap = format_minor(usd["net_gap"], "USD")
    fig.suptitle(f"A {gap} USD gap, and only {format_minor(usd['timing_explained'], 'USD')} of it is timing",
                 x=0.02, ha="left", fontsize=title_size, fontweight="bold", color=c["ink"])
    fig.text(0.02, 0.86, f"Fictional merchant, Nov 2026. {numbers['matched']} of {numbers['keys']} "
             "orders match.", ha="left", fontsize=label_size - 1, color=c["muted"])
    fig.tight_layout(rect=(0, 0, 1, 0.84))
    return fig


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    numbers = sample_numbers()
    for theme in ("light", "dark"):
        fig = draw(theme, numbers)
        fig.savefig(ASSETS / f"gap-breakdown-{theme}.svg", facecolor=fig.get_facecolor(),
                    metadata={"Date": None, "Creator": None})
        if theme == "light":
            fig.savefig(ASSETS / "gap-breakdown.png", dpi=200, facecolor=fig.get_facecolor(),
                        metadata={"Software": None})
        plt.close(fig)
    # Social preview: 1280 x 640 px from the same chart.
    fig = draw("light", numbers, size=(12.8, 6.4), title_size=30, label_size=22)
    fig.savefig(ASSETS / "social-preview.png", dpi=100, facecolor=fig.get_facecolor(), metadata={"Software": None})
    plt.close(fig)
    for p in sorted(ASSETS.iterdir()):
        print(f"wrote {p.relative_to(ROOT)} ({p.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
