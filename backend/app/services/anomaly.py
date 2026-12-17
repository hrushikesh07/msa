"""Statistical review signals. These are NOT validation failures."""
import numpy as np
import pandas as pd


def _nums(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.strip(), errors="coerce")


def detect_anomalies(ref_df: pd.DataFrame, in_df: pd.DataFrame, pairs: list[tuple[str, str]]) -> list[dict]:
    out: list[dict] = []

    def add(type_, field, score, reason, baseline, evidence):
        out.append({"id": f"a{len(out) + 1}", "type": type_, "field": field, "score": round(float(min(score, 1)), 2),
                    "reason": reason, "baseline": baseline, "evidence": evidence, "reviewStatus": "open",
                    "note": "Review signal only; not a validation failure."})

    for rf, inf in pairs:
        if rf not in ref_df or inf not in in_df:
            continue
        r, i = ref_df[rf].astype(str).str.strip(), in_df[inf].astype(str).str.strip()
        rn, inn = (r == "").mean() * 100, (i == "").mean() * 100
        if abs(inn - rn) >= 10:
            add("NULL_RATE_SHIFT", inf, abs(inn - rn) / 100, f"Empty-value rate is {inn:.1f}% vs {rn:.1f}% in reference.",
                {"referenceNullPct": round(rn, 1)}, {"inputNullPct": round(inn, 1)})
        rnum, inum = _nums(r).dropna(), _nums(i).dropna()
        if len(rnum) >= 8 and len(inum) >= 8 and len(rnum) > 0.8 * (r != "").sum():
            q1, q3 = rnum.quantile([.25, .75])
            iqr = q3 - q1
            med_r, med_i = float(rnum.median()), float(inum.median())
            if iqr > 0:
                lo, hi = q1 - 3 * iqr, q3 + 3 * iqr
                bad = inum[(inum < lo) | (inum > hi)]
                if len(bad):
                    add("NUMERIC_OUTLIER", inf, min(1, len(bad) / max(len(inum), 1) * 5 + .4),
                        f"{len(bad)} value(s) lie far outside the reference range.",
                        {"referenceQ1": float(q1), "referenceQ3": float(q3), "allowedRange": [float(lo), float(hi)]},
                        {"examples": [float(x) for x in bad.head(5)]})
            if med_r and abs(med_i - med_r) / abs(med_r) > 0.5:
                add("DISTRIBUTION_SHIFT", inf, min(1, abs(med_i - med_r) / abs(med_r) / 2),
                    f"Median is {med_i:g} vs {med_r:g} in reference.", {"referenceMedian": med_r}, {"inputMedian": med_i})
        else:
            rv = set(r[r != ""])
            if 0 < len(rv) <= 50 and len(rv) <= 0.2 * max(len(r), 1):
                new = sorted(set(i[i != ""]) - rv)
                if new:
                    add("RARE_CATEGORY", inf, min(1, .4 + .1 * len(new)),
                        f"{len(new)} value(s) never seen in reference.", {"knownValueCount": len(rv)},
                        {"examples": new[:5]})
    return out
