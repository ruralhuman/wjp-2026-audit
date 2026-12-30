#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

WORKBOOK = Path("archive/wjp-2026/2026_wjp_rule_of_law_index_HISTORICAL_DATA_FILE.xlsx")
OUT_DIR = Path("outputs")

G20_COUNTRIES = {
    "Argentina", "Australia", "Brazil", "Canada", "China", "France", "Germany",
    "India", "Indonesia", "Italy", "Japan", "Mexico", "Russia",
    "South Africa", "South Korea", "Türkiye", "Turkey", "United Kingdom",
    "United States", "Republic of Korea", "Russian Federation",
}

SUBFACTOR_RE = re.compile(r"^\s*(\d+\.\d+)\b")


def extract_subfactor_code(label: str) -> str | None:
    m = SUBFACTOR_RE.match(label or "")
    return m.group(1) if m else None


def normalize_text(val: object) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()


def is_footnote_row(label: str) -> bool:
    s = label.strip().lower()
    return s.startswith("*") or s.startswith("http") or s.startswith("please note")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(WORKBOOK, data_only=True)

    # 1. Load Historical Data sheet
    ws_hist = wb["Historical Data"]
    hrows = list(ws_hist.iter_rows(values_only=True))
    hdr_idx = next(
        i for i, r in enumerate(hrows[:10])
        if r and any(normalize_text(x).lower() == "country" for x in r)
    )
    h_headers = [normalize_text(x) for x in hrows[hdr_idx]]
    h_data = [r for r in hrows[hdr_idx + 1:] if any(x is not None for x in r)]
    hdf = pd.DataFrame(h_data, columns=h_headers)
    hdf["Country"] = hdf["Country"].astype(str).str.strip()
    hdf["Year"] = hdf["Year"].astype(str).str.strip()

    # Map sub-factor code -> Historical Data column name
    hist_sf_map = {}
    for c in h_headers:
        code = extract_subfactor_code(c)
        if code:
            hist_sf_map[code] = c

    # 2. Extract annual Scores sheets (filtering out footnotes) & reconcile 44 sub-factors
    score_sheets = [n for n in wb.sheetnames if n.endswith("Scores")]
    clean_summary = []
    recon_rows = []
    name_mismatches = []
    income_map_2026 = {}

    hist_india = hdf[hdf["Country"] == "India"].set_index("Year")

    for sname in score_sheets:
        m = re.search(r"(\d{4}(?:-\d{4})?)\s+Scores$", sname)
        yr_label = m.group(1) if m else sname
        ws = wb[sname]
        rows = list(ws.iter_rows(values_only=True))
        c_row_idx = next(
            (i for i, r in enumerate(rows[:10]) if r and normalize_text(r[0]).lower() == "country"),
            None,
        )
        if c_row_idx is None:
            clean_summary.append({"sheet": sname, "year": yr_label, "status": "no_country_row"})
            continue

        countries = [normalize_text(x) for x in rows[c_row_idx]]
        if "India" not in countries:
            clean_summary.append({"sheet": sname, "year": yr_label, "status": "india_not_found"})
            continue
        india_col = countries.index("India")

        # Grab 2026 Income Group* mapping for peer cohort slice
        if yr_label == "2026":
            inc_idx = next(
                (i for i, r in enumerate(rows[:10]) if r and "income group" in normalize_text(r[0]).lower()),
                None,
            )
            if inc_idx is not None:
                for col_i in range(1, len(countries)):
                    cname = countries[col_i]
                    if cname:
                        income_map_2026[cname] = normalize_text(rows[inc_idx][col_i])

        meta_labels = {"country", "country code", "region", "income group", "income group*", "sub-region", ""}
        n_numeric = 0
        n_null_real = 0
        n_footnotes_skipped = 0

        for r in rows[c_row_idx + 1:]:
            if not r:
                continue
            metric = normalize_text(r[0])
            if not metric or metric.lower() in meta_labels:
                continue
            if is_footnote_row(metric):
                n_footnotes_skipped += 1
                continue

            val = r[india_col] if india_col < len(r) else None
            num = pd.to_numeric(val, errors="coerce")
            if pd.isna(num):
                n_null_real += 1
            else:
                n_numeric += 1

            code = extract_subfactor_code(metric)
            if code and code in hist_sf_map:
                h_col = hist_sf_map[code]
                h_val = pd.to_numeric(hist_india.loc[yr_label, h_col], errors="coerce") if yr_label in hist_india.index else np.nan
                diff = (float(num) - float(h_val)) if (pd.notna(num) and pd.notna(h_val)) else np.nan
                recon_rows.append({
                    "year": yr_label,
                    "subfactor": code,
                    "sheet_label": metric,
                    "hist_label": h_col,
                    "india_sheet_score": None if pd.isna(num) else float(num),
                    "india_hist_score": None if pd.isna(h_val) else float(h_val),
                    "diff_sheet_minus_hist": diff,
                    "label_mismatch": metric.lower() != h_col.lower(),
                })
                if metric.lower() != h_col.lower():
                    name_mismatches.append({
                        "year": yr_label,
                        "subfactor": code,
                        "sheet_label": metric,
                        "hist_label": h_col,
                    })

        clean_summary.append({
            "sheet": sname,
            "year": yr_label,
            "countries_count": sum(1 for c in countries[1:] if c),
            "india_metrics_numeric": n_numeric,
            "india_non_numeric_or_null": n_null_real,
            "footnotes_filtered": n_footnotes_skipped,
        })

    recon_df = pd.DataFrame(recon_rows)
    recon_df.to_csv(OUT_DIR / "wjp_2026_subfactor_reconciliation.csv", index=False)
    (OUT_DIR / "wjp_2026_scores_sheets_summary.json").write_text(
        json.dumps(clean_summary, indent=2), encoding="utf-8"
    )
    (OUT_DIR / "wjp_2026_subfactor_label_mismatches.json").write_text(
        json.dumps(name_mismatches, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    max_diff = recon_df["diff_sheet_minus_hist"].abs().max()
    n_nonzero = int((recon_df["diff_sheet_minus_hist"].abs() > 1e-12).sum())
    print("=== CHECK 1: CLEAN SHEET HEALTH (FOOTNOTES FILTERED) ===")
    for s in clean_summary:
        print(f"  {s['year']:9s}: numeric={s['india_metrics_numeric']}, non_num={s['india_non_numeric_or_null']}, footnotes_skipped={s['footnotes_filtered']}")

    print("\n=== CHECK 2: 44 SUB-FACTOR RECONCILIATION (2012-2013..2026) ===")
    print(f"  Sub-factor-year pairs checked: {len(recon_df)}")
    print(f"  Unique sub-factors matched:    {recon_df['subfactor'].nunique()}")
    print(f"  Max abs diff (sheet - hist):   {max_diff}")
    print(f"  Pairs with |diff| > 1e-12:     {n_nonzero}")
    print(f"  Label mismatches across eds:   {len(name_mismatches)}")
    if name_mismatches:
        seen_pairs = sorted({(m["subfactor"], m["sheet_label"], m["hist_label"]) for m in name_mismatches})
        print("  Distinct label differences (first 10):")
        for sf, sl, hl in seen_pairs[:10]:
            print(f"    [{sf}] sheet='{sl}'  vs  hist='{hl}'")

    # 3. Peer & Cohort Slice (India vs. G20 vs. 2026 Income Group) + 2014-2025 Overlap
    score_cols = ["WJP Rule of Law Index: Overall Score"] + [c for c in h_headers if c.startswith("Factor ")]
    for c in score_cols:
        hdf[c] = pd.to_numeric(hdf[c], errors="coerce")

    hdf["income_group_2026"] = hdf["Country"].map(income_map_2026).fillna("Unknown")
    hdf["is_g20"] = hdf["Country"].isin(G20_COUNTRIES)
    india_income = income_map_2026.get("India", "Lower-Middle")

    peer_rows = []
    for yr in sorted(hdf["Year"].unique()):
        ys = hdf[hdf["Year"] == yr]
        ind = ys[ys["Country"] == "India"]
        if ind.empty:
            continue
        g20 = ys[ys["is_g20"] & (ys["Country"] != "India")]
        inc = ys[(ys["income_group_2026"] == india_income) & (ys["Country"] != "India")]
        for c in score_cols:
            iv = float(ind[c].iloc[0]) if pd.notna(ind[c].iloc[0]) else np.nan
            peer_rows.append({
                "year": yr,
                "metric": c,
                "india_score": iv,
                "global_median": float(ys[c].median()),
                "g20_ex_india_median": float(g20[c].median()) if len(g20) else np.nan,
                "income_peer_group": india_income,
                "income_ex_india_median": float(inc[c].median()) if len(inc) else np.nan,
                "india_minus_g20": iv - float(g20[c].median()) if (pd.notna(iv) and len(g20)) else np.nan,
                "india_minus_income": iv - float(inc[c].median()) if (pd.notna(iv) and len(inc)) else np.nan,
            })

    peer_df = pd.DataFrame(peer_rows)
    peer_df.to_csv(OUT_DIR / "india_wjp_2026_peer_cohort_full.csv", index=False)

    overlap_years = {str(y) for y in range(2014, 2026)} | {"2017-2018"}
    overlap_df = peer_df[peer_df["year"].isin(overlap_years)].copy()
    overlap_df.to_csv(OUT_DIR / "india_wjp_2026_peer_cohort_2014_2025_overlap.csv", index=False)

    print(f"\n=== CHECK 3: PEER & COHORT SLICE (INDIA INCOME GROUP 2026: {india_income}) ===")
    ov = peer_df[peer_df["metric"] == "WJP Rule of Law Index: Overall Score"].sort_values("year")
    print(ov[["year", "india_score", "global_median", "g20_ex_india_median", "income_ex_india_median"]].to_string(index=False))

    # Update SHA256SUMS.txt
    out_files = sorted(p.name for p in OUT_DIR.iterdir() if p.is_file() and p.name != "SHA256SUMS.txt")
    (OUT_DIR / "SHA256SUMS.txt").write_text(
        "\n".join(f"{hashlib.sha256((OUT_DIR / fn).read_bytes()).hexdigest()}  {fn}" for fn in out_files) + "\n",
        encoding="utf-8",
    )
    print("\nUpdated outputs/SHA256SUMS.txt")


if __name__ == "__main__":
    main()
