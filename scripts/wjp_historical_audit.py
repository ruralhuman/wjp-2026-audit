#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import openpyxl
import pandas as pd

WORKBOOK = Path("archive/wjp-2026/2026_wjp_rule_of_law_index_HISTORICAL_DATA_FILE.xlsx")
OUT_DIR = Path("outputs")


def find_header_row(rows: List[Tuple[object, ...]], max_scan: int = 15) -> Optional[int]:
    for idx, r in enumerate(rows[:max_scan]):
        cells = [str(x).strip().lower() for x in r if x is not None]
        if any("country" in c for c in cells) and any(
            k in " ".join(cells) for k in ("score", "year", "rank", "factor", "overall")
        ):
            return idx
    return None


def clean_headers(raw_header: Tuple[object, ...]) -> List[str]:
    seen: Dict[str, int] = {}
    out: List[str] = []
    for i, h in enumerate(raw_header):
        base = re.sub(r"\s+", " ", str(h or "")).strip()
        if not base:
            base = f"col_{i}"
        cnt = seen.get(base, 0) + 1
        seen[base] = cnt
        out.append(base if cnt == 1 else f"{base}__{cnt}")
    return out


def audit_historical_sheet(wb: openpyxl.Workbook) -> Tuple[pd.DataFrame, pd.DataFrame]:
    ws = wb["Historical Data"]
    rows = list(ws.iter_rows(values_only=True))
    hdr_idx = find_header_row(rows)
    if hdr_idx is None:
        raise RuntimeError("Could not detect header row in Historical Data")

    headers = clean_headers(rows[hdr_idx])
    data_rows = [r for r in rows[hdr_idx + 1 :] if any(x is not None for x in r)]
    df = pd.DataFrame(data_rows, columns=headers)

    country_col = next((c for c in df.columns if c.lower() == "country" or "country" in c.lower()), None)
    year_col = next((c for c in df.columns if c.lower() == "year"), None)
    if not country_col or not year_col:
        raise RuntimeError(f"Missing Country/Year columns in Historical Data: {list(df.columns[:10])}")

    meta_cols = {
        c for c in df.columns
        if c.lower() in {"country", "year", "country_year", "country code", "region", "income group", "sub-region"}
    }
    score_cols = [c for c in df.columns if c not in meta_cols]

    numeric_df = df.copy()
    for c in score_cols:
        numeric_df[c] = pd.to_numeric(numeric_df[c], errors="coerce")

    # Peer percentiles & medians by Year
    peer_rows: List[Dict[str, object]] = []
    india_df = numeric_df[numeric_df[country_col].astype(str).str.strip() == "India"].copy()
    numeric_df[year_col] = numeric_df[year_col].astype(str).str.strip()
    india_df[year_col] = india_df[year_col].astype(str).str.strip()
    india_df = india_df.sort_values(year_col)

    for _, irow in india_df.iterrows():
        yr = irow[year_col]
        yr_slice = numeric_df[numeric_df[year_col] == yr]
        n_countries = int(yr_slice[country_col].nunique())
        for c in score_cols:
            val = irow[c]
            series = yr_slice[c].dropna()
            pct = float((series < val).mean() * 100.0) if (pd.notna(val) and len(series) > 0) else np.nan
            peer_rows.append({
                "year": yr,
                "metric": c,
                "india_score": val,
                "peer_median": float(series.median()) if len(series) else np.nan,
                "peer_mean": float(series.mean()) if len(series) else np.nan,
                "india_minus_median": float(val - series.median()) if (pd.notna(val) and len(series) > 0) else np.nan,
                "india_percentile": pct,
                "n_valid_peers": int(len(series)),
                "n_countries_year": n_countries,
            })

    # Long table with consecutive deltas
    long_df = pd.DataFrame(peer_rows)
    long_df = long_df.sort_values(["metric", "year"]).reset_index(drop=True)
    long_df["prev_year"] = long_df.groupby("metric")["year"].shift(1)
    long_df["prev_india_score"] = long_df.groupby("metric")["india_score"].shift(1)
    long_df["india_delta_prev"] = long_df["india_score"] - long_df["prev_india_score"]
    long_df["prev_peer_median"] = long_df.groupby("metric")["peer_median"].shift(1)
    long_df["peer_median_delta_prev"] = long_df["peer_median"] - long_df["prev_peer_median"]
    long_df["did_vs_median_prev"] = long_df["india_delta_prev"] - long_df["peer_median_delta_prev"]

    # Missingness summary across all countries/years
    miss = []
    for c in score_cols:
        s = numeric_df[c]
        miss.append({
            "metric": c,
            "total_rows": len(s),
            "non_null_rows": int(s.notna().sum()),
            "missing_rows": int(s.isna().sum()),
            "missing_pct": round(float(s.isna().mean() * 100.0), 2),
            "india_non_null_years": int(india_df[c].notna().sum()),
            "india_first_val": india_df[c].dropna().iloc[0] if india_df[c].notna().any() else np.nan,
            "india_last_val": india_df[c].dropna().iloc[-1] if india_df[c].notna().any() else np.nan,
        })
    miss_df = pd.DataFrame(miss)
    return long_df, miss_df


def audit_scores_sheets(wb: openpyxl.Workbook) -> List[Dict[str, object]]:
    summary: List[Dict[str, object]] = []
    for name in wb.sheetnames:
        if name in ("Introduction", "Historical Data"):
            continue
        ws = wb[name]
        rows = list(ws.iter_rows(values_only=True))
        hdr_idx = find_header_row(rows)
        if hdr_idx is None:
            summary.append({"sheet": name, "status": "no_header"})
            continue
        headers = clean_headers(rows[hdr_idx])
        c_idx = next((i for i, h in enumerate(headers) if "country" in h.lower()), None)
        data = [r for r in rows[hdr_idx + 1 :] if any(x is not None for x in r)]
        india_rows = [r for r in data if c_idx is not None and str(r[c_idx] or "").strip() == "India"]
        summary.append({
            "sheet": name,
            "hdr_row": hdr_idx + 1,
            "cols": len(headers),
            "total_rows": len(data),
            "india_rows": len(india_rows),
            "sample_headers": headers[:6],
        })
    return summary


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(WORKBOOK, read_only=True)

    long_df, miss_df = audit_historical_sheet(wb)
    sheets_summary = audit_scores_sheets(wb)

    long_path = OUT_DIR / "india_wjp_2026_historical_long.csv"
    miss_path = OUT_DIR / "wjp_2026_historical_missingness.csv"
    sheets_path = OUT_DIR / "wjp_2026_scores_sheets_summary.json"

    long_df.to_csv(long_path, index=False)
    miss_df.to_csv(miss_path, index=False)
    sheets_path.write_text(json.dumps(sheets_summary, indent=2, ensure_ascii=False), encoding="utf-8")

    # Compact console digest: Overall + Factors in latest year
    overall = long_df[long_df["metric"] == "WJP Rule of Law Index: Overall Score"].sort_values("year")
    print("=== INDIA OVERALL SCORE (HISTORICAL DATA) ===")
    if not overall.empty:
        print(overall[["year", "india_score", "peer_median", "india_percentile", "india_delta_prev", "did_vs_median_prev"]].to_string(index=False))

    latest_yr = long_df["year"].dropna().astype(str).max()
    factors = long_df[
        (long_df["year"].astype(str) == latest_yr)
        & (long_df["metric"].str.startswith("Factor "))
    ].sort_values("india_minus_median")
    print(f"\n=== INDIA FACTORS IN {latest_yr} (SORTED BY VS MEDIAN) ===")
    if not factors.empty:
        print(factors[["metric", "india_score", "peer_median", "india_minus_median", "india_percentile"]].to_string(index=False))

    print("\n=== SCORES SHEETS INDIA COUNTS ===")
    for s in sheets_summary:
        print(f"  {s.get('sheet')}: india_rows={s.get('india_rows', 'n/a')}, cols={s.get('cols', 'n/a')}")

    # Append output hashes
    out_files = sorted(p.name for p in OUT_DIR.iterdir() if p.is_file() and p.name != "SHA256SUMS.txt" and not p.name.startswith("."))
    lines = []
    import hashlib
    for fn in out_files:
        h = hashlib.sha256((OUT_DIR / fn).read_bytes()).hexdigest()
        lines.append(f"{h}  {fn}")
    (OUT_DIR / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWrote {long_path}, {miss_path}, {sheets_path}, and outputs/SHA256SUMS.txt")


if __name__ == "__main__":
    main()
