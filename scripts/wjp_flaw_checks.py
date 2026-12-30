import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats


def resolve_col(df: pd.DataFrame, name: str):
    if name in df.columns:
        return name
    cands = [c for c in df.columns if name.lower() in c.lower()]
    return cands[0] if cands else None



def perm_spearman_pvalue(x: np.ndarray, y: np.ndarray, n_perm: int = 5000, seed: int = 42) -> float:
    mask = np.isfinite(x) & np.isfinite(y)
    x, y = x[mask], y[mask]
    n = len(x)
    if n < 4:
        return np.nan
    obs = float(stats.spearmanr(x, y).statistic)
    if not np.isfinite(obs):
        return np.nan
    rng = np.random.default_rng(seed)
    import math
    if math.factorial(n) <= n_perm:
        from itertools import permutations
        perms = [stats.spearmanr(x, np.array(p)).statistic for p in permutations(y)]
        vals = np.array([v for v in perms if np.isfinite(v)], dtype=float)
        return float(np.mean(np.abs(vals) >= abs(obs) - 1e-12))
    y_perms = np.column_stack([rng.permutation(y) for _ in range(n_perm)])
    x_ranks = stats.rankdata(x)[:, None]
    y_ranks = np.apply_along_axis(stats.rankdata, 0, y_perms)
    xr = x_ranks - x_ranks.mean(axis=0, keepdims=True)
    yr = y_ranks - y_ranks.mean(axis=0, keepdims=True)
    denom = np.sqrt((xr ** 2).sum(axis=0) * (yr ** 2).sum(axis=0))
    rhos = np.where(denom > 0, (xr * yr).sum(axis=0) / denom, np.nan)
    rhos = rhos[np.isfinite(rhos)]
    return float(np.mean(np.abs(rhos) >= abs(obs) - 1e-12)) if len(rhos) else np.nan


def bh_fdr(pvals):
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    order = np.argsort(p)
    q = np.empty(n, dtype=float)
    prev = 1.0
    for rank_rev, idx in enumerate(reversed(order)):
        rank = n - rank_rev
        val = min(prev, p[idx] * n / rank)
        q[idx] = val
        prev = val
    return q


def ar1_residuals(s: pd.Series):
    s = s.dropna().astype(float)
    if len(s) < 4:
        return np.array([]), np.nan
    x_lag = s.iloc[:-1].to_numpy()
    x_cur = s.iloc[1:].to_numpy()
    slope, intercept, *_ = stats.linregress(x_lag, x_cur)
    resid = x_cur - (intercept + slope * x_lag)
    return resid, float(slope)



def ensure_prerequisite_flaw_csvs(out_dir: Path, flaw_dir: Path) -> None:
    hist_path = out_dir / "india_wjp_2026_historical_long.csv"
    recon_path = out_dir / "wjp_2026_subfactor_reconciliation.csv"
    tri_path = out_dir / "wjp_wgi_vdem_triangulation_2014_2025.csv"
    metrics_path = out_dir / "wjp_wgi_vdem_metrics_2014_2025.csv"

    did_path = flaw_dir / "step1_did_attribution.csv"
    if not did_path.exists() and hist_path.exists():
        hist = pd.read_csv(hist_path)
        did = hist.copy()
        did["did_check_india_minus_peer"] = did["india_delta_prev"] - did["peer_median_delta_prev"]
        did["did_abs_err"] = (did["did_vs_median_prev"] - did["did_check_india_minus_peer"]).abs()
        did["peer_share_of_did_mag"] = (
            did["peer_median_delta_prev"].abs()
            / (did["india_delta_prev"].abs() + did["peer_median_delta_prev"].abs()).replace(0, np.nan)
        )
        did[[
            "year", "metric", "india_delta_prev", "peer_median_delta_prev",
            "did_vs_median_prev", "peer_share_of_did_mag", "did_abs_err",
        ]].to_csv(did_path, index=False)

    swaps_path = flaw_dir / "step2_subfactor_swaps_and_mismatches.csv"
    if not swaps_path.exists() and recon_path.exists():
        recon = pd.read_csv(recon_path)
        swaps = recon[(recon["diff_sheet_minus_hist"].abs() > 1e-9) | (recon["label_mismatch"] == True)].copy()
        swaps.to_csv(swaps_path, index=False)

    rob_path = flaw_dir / "step3_triangulation_robustness.csv"
    if not rob_path.exists() and tri_path.exists() and metrics_path.exists():
        tri_df = pd.read_csv(tri_path)
        met_df = pd.read_csv(metrics_path)
        rows = []
        for _, r in met_df.iterrows():
            ca = resolve_col(tri_df, str(r["col_a"]))
            cb = resolve_col(tri_df, str(r["col_b"]))
            if not ca or not cb:
                continue
            sub = tri_df[["year", ca, cb]].dropna().sort_values("year")
            x = sub[ca].to_numpy(dtype=float)
            y = sub[cb].to_numpy(dtype=float)
            rho_lvl, p_lvl = stats.spearmanr(x, y)
            dx, dy = np.diff(x), np.diff(y)
            rho_d1, p_d1 = stats.spearmanr(dx, dy) if len(dx) >= 3 else (np.nan, np.nan)
            loo = [
                stats.spearmanr(np.delete(x, i), np.delete(y, i)).statistic
                for i in range(len(x))
            ]
            circular_risk = ("VA" in (str(r["col_b"]), str(r["col_a"]))) or (
                {"RL", "v2x_rule"}.issubset({str(r["col_a"]), str(r["col_b"])})
            )
            rows.append({
                "pair": r["pair"],
                "col_a_resolved": ca,
                "col_b_resolved": cb,
                "n": len(sub),
                "rho_level": rho_lvl,
                "p_level": p_lvl,
                "rho_first_diff": rho_d1,
                "p_first_diff": p_d1,
                "loo_min": float(np.min(loo)),
                "loo_max": float(np.max(loo)),
                "circularity_or_overlap_flag": circular_risk,
            })
        pd.DataFrame(rows).to_csv(rob_path, index=False)


def main():
    root = Path(".")
    out_dir = root / "outputs"
    flaw_dir = out_dir / "flaw_checks"
    flaw_dir.mkdir(parents=True, exist_ok=True)

    ensure_prerequisite_flaw_csvs(out_dir, flaw_dir)

    # 1. DiD sign & peer-shock flags
    did = pd.read_csv(flaw_dir / "step1_did_attribution.csv")
    eps = 1e-12
    sign_a = np.where(did["india_delta_prev"].abs() <= eps, 0, np.sign(did["india_delta_prev"]))
    sign_d = np.where(did["did_vs_median_prev"].abs() <= eps, 0, np.sign(did["did_vs_median_prev"]))
    did["sign_flip"] = (sign_a != sign_d) & (sign_a != 0) & (sign_d != 0)
    did["peer_dominant_gt_75"] = did["peer_share_of_did_mag"].fillna(0) > 0.75
    did["flagged"] = did["sign_flip"] | did["peer_dominant_gt_75"]
    did[did["flagged"]].to_csv(flaw_dir / "step1_did_sign_and_peer_flags.csv", index=False)

    # 2. FDR, 1-year lags/leads, and AR(1) residuals
    tri = pd.read_csv(out_dir / "wjp_wgi_vdem_triangulation_2014_2025.csv")
    rob = pd.read_csv(flaw_dir / "step3_triangulation_robustness.csv")
    lag_rows = []
    for _, r in rob.iterrows():
        ca = resolve_col(tri, str(r["col_a_resolved"]))
        cb = resolve_col(tri, str(r["col_b_resolved"]))
        sub = tri[["year", ca, cb]].copy()
        sub["year_num"] = pd.to_numeric(sub["year"], errors="coerce")
        sub = sub.dropna(subset=["year_num"]).sort_values("year_num").reset_index(drop=True)
        a = sub[ca].astype(float)
        b = sub[cb].astype(float)
        lag1 = pd.concat([a, b.shift(1)], axis=1).dropna()
        lead1 = pd.concat([a, b.shift(-1)], axis=1).dropna()
        rho_lag1, p_lag1 = stats.spearmanr(lag1.iloc[:, 0], lag1.iloc[:, 1]) if len(lag1) >= 4 else (np.nan, np.nan)
        rho_lead1, p_lead1 = stats.spearmanr(lead1.iloc[:, 0], lead1.iloc[:, 1]) if len(lead1) >= 4 else (np.nan, np.nan)
        ra, phi_a = ar1_residuals(a)
        rb, phi_b = ar1_residuals(b)
        m = min(len(ra), len(rb))
        rho_ar1, p_ar1 = stats.spearmanr(ra[:m], rb[:m]) if m >= 4 else (np.nan, np.nan)
        p_perm_lvl = perm_spearman_pvalue(a.to_numpy(dtype=float), b.to_numpy(dtype=float))
        da = np.diff(a.to_numpy(dtype=float))
        db = np.diff(b.to_numpy(dtype=float))
        p_perm_d1 = perm_spearman_pvalue(da, db)
        lag_rows.append({
            "pair": r["pair"],
            "p_level": r["p_level"],
            "p_perm_level": p_perm_lvl,
            "p_first_diff": r["p_first_diff"],
            "p_perm_first_diff": p_perm_d1,
            "rho_lag1_b": rho_lag1,
            "p_lag1_b": p_lag1,
            "rho_lead1_b": rho_lead1,
            "p_lead1_b": p_lead1,
            "ar1_phi_a": phi_a,
            "ar1_phi_b": phi_b,
            "rho_ar1_resid": rho_ar1,
            "p_ar1_resid": p_ar1,
        })
    lag_df = pd.DataFrame(lag_rows)
    lag_df["q_level_bh"] = bh_fdr(lag_df["p_level"].fillna(1.0))
    lag_df["q_first_diff_bh"] = bh_fdr(lag_df["p_first_diff"].fillna(1.0))
    lag_df["q_perm_first_diff_bh"] = bh_fdr(lag_df["p_perm_first_diff"].fillna(1.0))
    lag_df.to_csv(flaw_dir / "step2_triangulation_fdr_lags_ar1.csv", index=False)

    # 3. 2012-2013 remapping, boundary scores, duplicates & 2025->2026 deltas
    swaps = pd.read_csv(flaw_dir / "step2_subfactor_swaps_and_mismatches.csv")
    swaps[["subfactor", "sheet_label", "hist_label", "india_sheet_score", "india_hist_score", "diff_sheet_minus_hist", "label_mismatch"]].drop_duplicates().to_csv(
        flaw_dir / "step3_2012_2013_label_map_matrix.csv", index=False
    )
    hist = pd.read_csv(out_dir / "india_wjp_2026_historical_long.csv")
    hist["year_str"] = hist["year"].astype(str).str.strip()
    piv = hist.pivot_table(index="metric", columns="year_str", values="india_score", aggfunc="first")
    hist[(hist["india_score"] <= 0.01) | (hist["india_score"] >= 0.99)][["year_str", "metric", "india_score"]].to_csv(
        flaw_dir / "step3_boundary_scores.csv", index=False
    )
    cols = list(piv.columns)
    dup_pairs = []
    for i in range(1, len(cols)):
        prev_c, cur_c = cols[i - 1], cols[i]
        eq = (piv[cur_c] - piv[prev_c]).abs() == 0
        for m in piv.index[eq]:
            dup_pairs.append({"metric": m, "prev_year": prev_c, "curr_year": cur_c, "score": piv.loc[m, cur_c]})
    pd.DataFrame(dup_pairs).to_csv(flaw_dir / "step3_exact_adjacent_duplicates.csv", index=False)
    if "2025" in piv.columns and "2026" in piv.columns:
        d26 = (piv["2026"] - piv["2025"]).reset_index()
        d26.columns = ["metric", "delta_25_26"]
        d26["abs_delta"] = d26["delta_25_26"].abs()
        d26["regime"] = np.where(
            d26["abs_delta"] == 0, "exact_zero_carry_or_lock",
            np.where(d26["abs_delta"] < 1e-4, "near_zero_micro_delta", "material_move")
        )
        d26.to_csv(flaw_dir / "step3_2025_2026_delta_audit.csv", index=False)

    # 4. WGI vintage reference & 2026 peer gaps
    rev = pd.read_csv(out_dir / "wgi_2023_vintage_revision_2024_vs_2026.csv")
    rev.to_csv(flaw_dir / "step4_wgi_2023_revision_ref.csv", index=False)
    peer = pd.read_csv(out_dir / "india_wjp_2026_peer_cohort_full.csv")
    peer["year_str"] = peer["year"].astype(str).str.strip()
    peer[peer["year_str"] == "2026"][
        ["metric", "india_score", "global_median", "g20_ex_india_median", "income_ex_india_median", "india_minus_g20", "india_minus_income"]
    ].head(5).to_csv(flaw_dir / "step4_wjp_2026_peer_gaps_ref.csv", index=False)

    # 5. Schema invariants & SHA-256 manifest refresh
    assert hist["india_score"].dropna().between(0.0, 1.0).all(), "WJP score out of [0, 1]"
    assert not hist.duplicated(subset=["year", "metric"]).any(), "Duplicate (year, metric)"
    existing = [
        line for line in (out_dir / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and "flaw_checks/" not in line
    ]
    flaw_lines = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  flaw_checks/{p.name}"
        for p in sorted(flaw_dir.glob("*.csv"))
    ]
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(existing + flaw_lines) + "\n", encoding="utf-8")
    print(f"Saved flaw_checks outputs and updated outputs/SHA256SUMS.txt ({len(flaw_lines)} flaw_checks CSVs).")


if __name__ == "__main__":
    main()
