import re

import pandas as pd

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")

# Last token (head noun) of a column name weighs more than earlier tokens.
SEMANTIC_HINTS = {
    "identifier": {"id", "no", "num", "number", "ref", "reference", "code", "key"},
    "quantity": {"qty", "quantity", "amount", "count", "units", "weight", "total", "volume"},
    "date": {"date", "dt", "time", "timestamp", "day"},
    "name": {"name", "customer", "client", "partner", "company", "supplier", "buyer"},
    "location": {"origin", "destination", "city", "country", "port", "location", "from", "to", "site", "dest"},
}

# token -> canonical concept, used for name similarity across systems
SYNONYMS = {
    "qty": "quantity", "quantity": "quantity", "units": "quantity", "count": "quantity", "amount": "quantity",
    "no": "id", "num": "id", "number": "id", "id": "id", "ref": "id", "reference": "id", "code": "id",
    "customer": "customer", "client": "customer", "buyer": "customer", "account": "customer",
    "origin": "origin", "from": "origin", "source": "origin", "pickup": "origin",
    "destination": "destination", "dest": "destination", "to": "destination", "drop": "destination",
    "date": "date", "dt": "date", "dispatch": "date", "shipped": "shipped",
    "name": "name",
}


def tokens(name: str) -> list[str]:
    parts = re.split(r"[^A-Za-z0-9]+", _CAMEL.sub(" ", name))
    return [p.lower() for p in parts if p]


def canonical(name: str) -> set[str]:
    return {SYNONYMS.get(t, t) for t in tokens(name)}


def _num(v: str):
    return float(v.replace(",", "").replace(" ", ""))


def infer_type(values: list[str]) -> str:
    if not values:
        return "empty"
    try:
        nums = [_num(v) for v in values]
        if all(re.fullmatch(r"-?\d+", v) and not (len(v.lstrip("-")) > 1 and v.lstrip("-").startswith("0")) for v in values):
            return "integer"
        if any(re.fullmatch(r"0\d+", v) for v in values):
            return "string"  # zero-padded identifiers
        _ = nums
        return "decimal"
    except ValueError:
        pass
    if {v.lower() for v in values} <= {"true", "false", "yes", "no", "y", "n"}:
        return "boolean"
    if all(re.search(r"\d", v) and re.search(r"[-/. :]", v) for v in values):
        parsed = pd.to_datetime(pd.Series(values), errors="coerce", format="mixed", dayfirst=False)
        if parsed.notna().mean() >= 0.9:
            return "date"
    return "string"


def guess_semantic(name: str, inferred: str) -> str:
    toks = tokens(name)
    scores: dict[str, int] = {}
    for i, t in enumerate(toks):
        weight = 2 if i == len(toks) - 1 else 1
        for sem, words in SEMANTIC_HINTS.items():
            if t in words:
                scores[sem] = scores.get(sem, 0) + weight
    if inferred == "date":
        scores["date"] = scores.get("date", 0) + 3
    if inferred in ("integer", "decimal"):
        scores["quantity"] = scores.get("quantity", 0) + 1
    if not scores:
        return "text" if inferred == "string" else inferred
    return max(scores.items(), key=lambda kv: (kv[1], kv[0] == "identifier"))[0]


def profile_dataframe(df: pd.DataFrame) -> dict:
    n = len(df)
    cols = []
    for c in df.columns:
        s = df[c].astype(str)
        nonnull = [v.strip() for v in s if v.strip() != ""]
        inferred = infer_type(nonnull[:2000])
        stats = None
        if inferred in ("integer", "decimal") and nonnull:
            nums = pd.Series([_num(v) for v in nonnull])
            stats = {"min": float(nums.min()), "max": float(nums.max()), "mean": round(float(nums.mean()), 4)}
        distinct = pd.Series(nonnull).nunique() if nonnull else 0
        uniq = list(dict.fromkeys(nonnull))
        cols.append({
            "name": c,
            "inferredType": inferred,
            "nullPct": round(100 * (n - len(nonnull)) / n, 2) if n else 0.0,
            "distinctCount": int(distinct),
            "isUnique": bool(n and distinct == len(nonnull) == n),
            "samples": uniq[:5],
            "valueSample": uniq[:50],  # used server-side for value-overlap scoring
            "stats": stats,
            "semantic": guess_semantic(c, inferred),
        })
    return {"rowCount": n, "columns": cols}
