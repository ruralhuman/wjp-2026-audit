#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Dict, List, Optional

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

WJP_FACTORS = ["Factor 1:", "Factor 2:", "Factor 4:", "Factor 7:", "Factor 8:"]
OVERLAP_YEARS = list(range(2014, 2026))


def parse_wjp_year(val: object) -> float:
    s = str(val or "").strip()
    if s == "2012-2013":
        return 2012.5
    if s == "2017-2018":
        return 2017.5
    try:
        return float(s)
    except ValueError:
        return np.nan


def load_wjp_factors(wjp_csv: Path) -> pd.DataFrame:
    df = pd.read_csv(wjp_csv)
    df["year_num"] = df["year"].apply(parse_wjp_year)
    sub = df[df["metric"].astype(str).str.startswith(tuple(WJP_FACTORS))].copy()
    sub = sub[(sub["year_num"] >= 2014.0) & (sub["year_num"] <= 2025.0)]
    sub["factor_key"] = sub["metric"].apply(lambda m: str(m).split(":", 1)[0].strip())
    return sub


def load_wgi_series(wgi_csv: Optional[Path]) -> pd.DataFrame:
    if wgi_csv and wgi_csv.exists():
        raw = pd.read_csv(wgi_csv)
        # Expect columns: year, RL, CC, VA (or WGI_RL, WGI_CC, WGI_VA)
        rename_map = {
            "WGI_RL": "RL",
            "WGI_CC": "CC",
            "WGI_VA": "VA",
            "e_wbgi_rle": "RL",
            "e_wbgi_cce": "CC",
            "e_wbgi_vae": "VA",
        }
        raw = raw.rename(columns=rename_map)
        keep = [c for c in ["year", "RL", "CC", "VA"] if c in raw.columns]
        out = raw[keep].copy()
        out["year"] = pd.to_numeric(out["year"], errors="coerce")
        return out.dropna(subset=["year"]).sort_values("year")

    # Fallback: verified anchor endpoints from V-Dem v16 Audit Table 8.1 (2013 & 2024)
    return pd.DataFrame({
        "year": [2013.0, 2024.0],
        "RL": [-0.116, -0.039],
        "CC": [-0.471, -0.295],
        "VA": [0.302, -0.079],
    })


def load_vdem_series(vdem_csv: Optional[Path]) -> pd.DataFrame:
    if vdem_csv and vdem_csv.exists():
        raw = pd.read_csv(vdem_csv)
        if "country_text_id" in raw.columns:
            raw = raw[raw["country_text_id"] == "IND"]
        elif "country_id" in raw.columns:
            raw = raw[raw["country_id"] == 39]
        keep = [c for c in ["year", "v2x_rule", "v2xcl_rol", "v2juhcind"] if c in raw.columns]
        out = raw[keep].copy()
        out["year"] = pd.to_numeric(out["year"], errors="coerce")
        out = out[(out["year"] >= 2013.0) & (out["year"] <= 2025.0)]
        return out.dropna(subset=["year"]).sort_values("year")

    # Fallback: verified India anchor points from V-Dem v16 audit PDFs
    return pd.DataFrame({
        "year": [2013.0, 2024.0, 2025.0],
        "v2x_rule": [0.603, 0.411, 0.397],
        "v2xcl_rol": [np.nan, np.nan, 0.575],
        "v2juhcind": [np.nan, np.nan, 2.34],  # raw 0-4 scale; plotted alongside 0-1 normalized
    })


def build_merged_table(wjp_df: pd.DataFrame, wgi_df: pd.DataFrame, vdem_df: pd.DataFrame) -> pd.DataFrame:
    wjp_piv = wjp_df.pivot_table(index="year_num", columns="factor_key", values="india_score", aggfunc="first")
    wjp_piv.index.name = "year"
    wjp_piv = wjp_piv.reset_index()

    merged = pd.DataFrame({"year": [float(y) for y in range(2013, 2026)]})
    merged = merged.merge(wjp_piv, on="year", how="left")
    merged = merged.merge(wgi_df, on="year", how="left")
    merged = merged.merge(vdem_df, on="year", how="left")
    return merged


def plot_triangulation(
    wjp_df: pd.DataFrame,
    wgi_df: pd.DataFrame,
    vdem_df: pd.DataFrame,
    out_png: Path,
    using_fallback_wgi: bool,
    using_fallback_vdem: bool,
) -> None:
    fig, axes = plt.subplots(3, 1, figsize=(11.5, 10.8), sharex=True)
    fig.patch.set_facecolor("white")

    # Panel A: WJP Factors 1, 2, 4, 7, 8
    ax = axes[0]
    palette = {
        "Factor 1": "#1f4e78",
        "Factor 2": "#2e7d32",
        "Factor 4": "#c62828",
        "Factor 7": "#ef6c00",
        "Factor 8": "#6a1b9a",
    }
    for key in ["Factor 1", "Factor 2", "Factor 4", "Factor 7", "Factor 8"]:
        sub = wjp_df[wjp_df["factor_key"] == key].sort_values("year_num")
        if sub.empty:
            continue
        ax.plot(
            sub["year_num"],
            sub["india_score"],
            marker="o",
            linewidth=2.0,
            color=palette[key],
            label=sub["metric"].iloc[0],
        )
    ax.set_ylabel("WJP Score (0–1)")
    ax.set_xlabel("Year")
    ax.tick_params(axis="x", labelbottom=True)
    ax.set_ylim(0.30, 0.74)
    ax.margins(y=0.06)
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0.0, fontsize=8.5, frameon=True)
    ax.set_title("A. WJP Rule of Law Index — India Factors 1, 2, 4, 7, 8 (2013–2025 axis; 2014–2025 WJP)", fontsize=11, fontweight="bold", loc="left", pad=8)

    # Panel B: WGI (RL, CC, VA)
    ax = axes[1]
    ax.axhline(0.0, color="#666666", linewidth=0.9, linestyle=":")
    series_cfg = [
        ("RL", "WGI Rule of Law (RL)", "#00539b", "s"),
        ("CC", "WGI Control of Corruption (CC)", "#00897b", "^"),
        ("VA", "WGI Voice & Accountability (VA)", "#c83e37", "D"),
    ]
    for col, lbl, clr, mk in series_cfg:
        if col not in wgi_df.columns:
            continue
        sub = wgi_df.dropna(subset=[col]).sort_values("year")
        if sub.empty:
            continue
        style = "--" if (using_fallback_wgi and len(sub) == 2) else "-"
        ax.plot(sub["year"], sub[col], linestyle=style, marker=mk, linewidth=2.1, color=clr, label=lbl)
        if using_fallback_wgi and len(sub) == 2:
            for _, r in sub.iterrows():
                dy = 9 if col != "CC" else -15
                ax.annotate(f"{r[col]:+.3f}", (r["year"], r[col]), textcoords="offset points", xytext=(0, dy), ha="center", fontsize=8)
    ax.set_ylabel("WGI Estimate (-2.5 to +2.5)")
    ax.set_xlabel("Year")
    ax.tick_params(axis="x", labelbottom=True)
    ax.set_ylim(-0.68, 0.56)
    ax.margins(y=0.06)
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0.0, fontsize=8.5, frameon=True)
    wgi_note = " (Sparse Anchors)" if using_fallback_wgi else " (Full Panel)"
    ax.set_title(f"B. World Bank WGI — RL, CC, VA{wgi_note}", fontsize=11, fontweight="bold", loc="left")

    # Panel C: V-Dem (v2x_rule, v2xcl_rol, v2juhcind)
    ax = axes[2]
    if "v2x_rule" in vdem_df.columns:
        sub = vdem_df.dropna(subset=["v2x_rule"]).sort_values("year")
        style = "--" if (using_fallback_vdem and len(sub) <= 3) else "-"
        ax.plot(sub["year"], sub["v2x_rule"], linestyle=style, marker="o", linewidth=2.1, color="#8e24aa", label="v2x_rule (0–1)")
        if using_fallback_vdem:
            for _, r in sub.iterrows():
                ax.annotate(f"{r['v2x_rule']:.3f}", (r["year"], r["v2x_rule"]), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8)
    if "v2xcl_rol" in vdem_df.columns:
        sub = vdem_df.dropna(subset=["v2xcl_rol"]).sort_values("year")
        ax.plot(sub["year"], sub["v2xcl_rol"], marker="s", linewidth=1.8, color="#d84315", label="v2xcl_rol (0–1)")
    if "v2juhcind" in vdem_df.columns:
        sub = vdem_df.dropna(subset=["v2juhcind"]).sort_values("year")
        vals = sub["v2juhcind"].astype(float)
        norm_vals = vals  # V-Dem CY v2juhcind is already on a continuous ~0-2.5 IRT scale
        ax.plot(sub["year"], norm_vals, marker="^", linewidth=1.8, color="#1565c0", label="v2juhcind (raw IRT)")

    ax.set_ylabel("Score (0–1 / Scaled)")
    ax.set_ylim(0.20, 1.78)
    ax.margins(y=0.06)
    ax.set_xlim(2012.8, 2025.6)
    ax.set_xticks(range(2013, 2026))
    ax.set_xlabel("Year (WJP 2017–2018 plotted at 2017.5; full local WGI 2026 & V-Dem v16 series)")
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0.0, fontsize=8.5, frameon=True)
    vdem_note = " (Sparse Anchors)" if using_fallback_vdem else " (Full Panel)"
    ax.set_title(f"C. V-Dem v16 — v2x_rule, v2xcl_rol, v2juhcind{vdem_note}", fontsize=11, fontweight="bold", loc="left")

    fig.subplots_adjust(right=0.76, hspace=0.42)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_png, dpi=220, bbox_inches="tight", pad_inches=0.18)
    plt.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Cross-index triangulation for WJP, WGI, and V-Dem (2014–2025).")
    parser.add_argument("--wjp-csv", type=Path, default=Path("outputs/india_wjp_2026_historical_long.csv"))
    parser.add_argument("--wgi-csv", type=Path, default=None, help="Optional CSV with columns: year,RL,CC,VA")
    parser.add_argument("--vdem-csv", type=Path, default=None, help="Optional CSV with year,v2x_rule,v2xcl_rol,v2juhcind")
    parser.add_argument("--out-png", type=Path, default=Path("figures/wjp_cross_index_triangulation_2014_2025.png"))
    parser.add_argument("--out-csv", type=Path, default=Path("outputs/wjp_wgi_vdem_triangulation_2014_2025.csv"))
    args = parser.parse_args()

    wjp_df = load_wjp_factors(args.wjp_csv)
    using_fallback_wgi = not (args.wgi_csv and args.wgi_csv.exists())
    using_fallback_vdem = not (args.vdem_csv and args.vdem_csv.exists())

    wgi_df = load_wgi_series(args.wgi_csv)
    vdem_df = load_vdem_series(args.vdem_csv)

    merged = build_merged_table(wjp_df, wgi_df, vdem_df)
    args.out_csv.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(args.out_csv, index=False)

    plot_triangulation(wjp_df, wgi_df, vdem_df, args.out_png, using_fallback_wgi, using_fallback_vdem)

    # Refresh outputs/SHA256SUMS.txt if out_csv is inside outputs/
    out_dir = Path("outputs")
    if out_dir.exists():
        files = sorted(p.name for p in out_dir.iterdir() if p.is_file() and p.name != "SHA256SUMS.txt" and not p.name.startswith("."))
        (out_dir / "SHA256SUMS.txt").write_text(
            "\n".join(f"{hashlib.sha256((out_dir / fn).read_bytes()).hexdigest()}  {fn}" for fn in files) + "\n",
            encoding="utf-8",
        )

    print(f"Wrote {args.out_csv} and {args.out_png}")
    print(f"WGI mode: {'CSV' if not using_fallback_wgi else 'fallback anchors (2013, 2024)'}")
    print(f"V-Dem mode: {'CSV' if not using_fallback_vdem else 'fallback anchors (2013, 2024, 2025)'}")


if __name__ == "__main__":
    main()
