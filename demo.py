"""Standalone teaching example. All observations and units are synthetic."""
import csv
import math
import random
from pathlib import Path
from typing import NamedTuple

OUT = Path(__file__).resolve().parent / "demo-output"
INDICATORS = {"Beta_glic": "β-glucosidase", "Arilsulf": "Arylsulfatase", "GMea": "Geometric mean"}
CUTS = (70, 80, 90)


class Orchard(NamedTuple):
    farm: str
    orchard: str
    Beta_glic: float
    Arilsulf: float
    GMea: float
    Prod_rel_pct: float


def simulate(seed=42):
    rng = random.Random(seed)
    rows = []
    for farm in range(1, 9):
        soil, context = rng.gauss(0, .45), rng.gauss(0, 5)
        for orchard in range(1, 16):
            latent = soil + rng.gauss(0, 1)
            beta = round(100 * math.exp(.34 * latent + rng.gauss(0, .21)), 3)
            aryl = round(55 * math.exp(.25 * latent + rng.gauss(0, .32)), 3)
            # Directly simulate a percentage, with no normalization across farms.
            signal = 1.1 + .85 * latent + (context + rng.gauss(0, 6)) / 12
            pct = round(100 / (1 + math.exp(-signal)), 3)
            rows.append(Orchard(f"F{farm:02}", f"F{farm:02}-O{orchard:02}", beta, aryl,
                                math.sqrt(beta * aryl), pct))
    return rows


def evaluate(pairs):
    """Pairs of observed and predicted binary classes."""
    positives = sum(y for y, pred in pairs)
    negatives = len(pairs) - positives
    if not positives or not negatives:
        raise ValueError("Both yield classes are required")
    tp = sum(y and pred for y, pred in pairs)
    tn = sum(not y and not pred for y, pred in pairs)
    # Combine integer counts before division so exact ties round identically.
    balanced = (tp * negatives + tn * positives) / (2 * positives * negatives)
    return balanced, (tp + tn) / len(pairs)


def fit(rows, field, cut):
    if len(rows) < 10:
        raise ValueError("Need at least ten training observations")
    values = sorted({getattr(r, field) for r in rows})
    if len(values) < 2:
        raise ValueError("Constant indicator")
    candidates = []
    for a, b in zip(values, values[1:]):
        t = (a + b) / 2
        scores = evaluate([(r.Prod_rel_pct >= cut, getattr(r, field) >= t) for r in rows])
        candidates.append((scores, t))
    # Stable max retains the first (lowest) threshold if both metrics tie.
    return max(candidates, key=lambda item: item[0])


def analyze(rows):
    if len({r.orchard for r in rows}) != len(rows):
        raise ValueError("Duplicate orchard")
    for r in rows:
        if (not 0 <= r.Prod_rel_pct <= 100 or
                any(not math.isfinite(x) or x <= 0 for x in r[2:5]) or
                not math.isclose(r.GMea, math.sqrt(r.Beta_glic * r.Arilsulf))):
            raise ValueError("Invalid synthetic observation")
    summary, predictions = [], []
    farms = sorted({r.farm for r in rows})
    for field in INDICATORS:
        for cut in CUTS:
            (apparent, _), threshold = fit(rows, field, cut)
            pairs = []
            for farm in farms:
                train = [r for r in rows if r.farm != farm]
                _, t = fit(train, field, cut)
                for row in rows:
                    if row.farm == farm:
                        y, pred = row.Prod_rel_pct >= cut, getattr(row, field) >= t
                        pairs.append((y, pred))
                        predictions.append((field, cut, farm, row.orchard, t, int(y), int(pred)))
            summary.append((field, cut, threshold, apparent, evaluate(pairs)[0]))
    return summary, predictions


def draw(rows, summary, path):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(11, 4.8))
    axes = fig.subplots(1, 3, sharey=True)
    fig.subplots_adjust(left=.08, right=.98, bottom=.24, top=.73, wspace=.12)
    fig.text(.08, .89, "Enzyme activity and relative yield", size=18, weight="bold")
    fig.text(.08, .815, "SYNTHETIC ORCHARDS    /    8 farms × 15 orchards    /    Dashed lines show full-sample splits at 80% yield", size=10)
    for ax, (field, name) in zip(axes, INDICATORS.items()):
        _, _, t, apparent, held = next(s for s in summary if s[:2] == (field, 80))
        ax.scatter([getattr(r, field) for r in rows], [r.Prod_rel_pct for r in rows],
                   s=17, c=".15", alpha=.56, linewidths=0)
        ax.axvline(t, color=".1", ls="--", lw=1)
        ax.axhline(80, color=".1", ls="--", lw=1)
        ax.set_title(name, loc="left", fontsize=11, weight="bold")
        ax.set_ylim(0, 103)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_xlabel(f"Apparent {apparent:.2f}    /    Held-out {held:.2f}", fontsize=10)
    axes[0].set_ylabel("Relative yield (%)")
    fig.text(.08, .045, "Horizontal axis: activity (arbitrary units)     •     Scores: balanced accuracy, with held-out predictions pooled across farms", size=10)
    fig.savefig(path, dpi=150)


def main():
    rows = simulate()
    summary, predictions = analyze(rows)
    OUT.mkdir(exist_ok=True)
    for name, header, data in [
        ("synthetic_orchards", Orchard._fields, rows),
        ("thresholds", ("indicator", "cut_pct", "full_threshold", "apparent_ba", "held_out_ba"), summary),
        ("predictions", ("indicator", "cut_pct", "held_out_farm", "orchard", "train_threshold", "actual", "predicted"), predictions),
    ]:
        with (OUT / f"{name}.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(data)
    draw(rows, summary, OUT / "synthetic.png")
    print(f"Synthetic demo saved in {OUT}")


if __name__ == "__main__":
    main()
