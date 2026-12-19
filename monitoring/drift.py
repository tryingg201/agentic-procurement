"""C10 drift test: Population Stability Index (PSI) and two-sample Kolmogorov-Smirnov.

python monitoring/drift.py artifacts/sim/<run_id>/sessions.jsonl
Compares the reference phase ("normal") with every other phase, per feature.
Rule of thumb: PSI < 0.1 stable, 0.1-0.2 moderate, > 0.2 significant drift (alert).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

FEATURES = ["quantity", "plan_total_minor", "tool_calls", "llm_calls", "duration_ms"]
PSI_ALERT = 0.2


def psi(reference, current, bins=10, eps=1e-4):
    ref = sorted(float(x) for x in reference if x is not None)
    cur = [float(x) for x in current if x is not None]
    if len(ref) < 2 or not cur:
        return None
    edges = sorted({ref[min(len(ref) - 1, int(i * len(ref) / bins))] for i in range(1, bins)})

    def dist(values):
        counts = [0] * (len(edges) + 1)
        for v in values:
            counts[sum(v > e for e in edges)] += 1
        return [max(c / len(values), eps) for c in counts]

    r, c = dist(ref), dist(cur)
    return sum((ci - ri) * math.log(ci / ri) for ri, ci in zip(r, c))


def ks(reference, current):
    from scipy.stats import ks_2samp
    a = [float(x) for x in reference if x is not None]
    b = [float(x) for x in current if x is not None]
    if len(a) < 2 or len(b) < 2:
        return None, None
    res = ks_2samp(a, b)
    return float(res.statistic), float(res.pvalue)


def compare(rows, reference_phase="normal"):
    ref = [r for r in rows if r["phase"] == reference_phase]
    out = {}
    for phase in sorted({r["phase"] for r in rows} - {reference_phase}):
        cur = [r for r in rows if r["phase"] == phase]
        out[phase] = {}
        for f in FEATURES:
            p = psi([r.get(f) for r in ref], [r.get(f) for r in cur])
            d, pv = ks([r.get(f) for r in ref], [r.get(f) for r in cur])
            out[phase][f] = {"psi": None if p is None else round(p, 4), "ks_stat": None if d is None else round(d, 4),
                             "ks_p": None if pv is None else float(f"{pv:.3g}"), "drift": bool(p is not None and p > PSI_ALERT)}
    return out


def main(path):
    rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    res = compare(rows)
    print(f"reference phase: normal ({sum(r['phase'] == 'normal' for r in rows)} sessions)")
    for phase, feats in res.items():
        print(f"\n== {phase} ({sum(r['phase'] == phase for r in rows)} sessions)")
        for f, v in feats.items():
            flag = "DRIFT" if v["drift"] else ""
            print(f"  {f:<18} PSI={v['psi']!s:<8} KS={v['ks_stat']!s:<7} p={v['ks_p']!s:<10} {flag}")
    out = Path(path).with_name("drift_report.json")
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"\nSaved: {out}")
    return res


if __name__ == "__main__":
    main(sys.argv[1])
