# WJP Rule of Law Index (2026) — India Historical & Cross-Index Audit

Reproducible audit of India's rule-of-law grading in the World Justice Project (WJP) 2026 historical release, reconciled against annual WJP `Scores` sheets and triangulated with World Bank WGI and V-Dem v16 over the 2014–2025 overlap window.

## Key Findings

* **Internal WJP consistency:** Overall scores match across `Historical Data` and all 13 annual `Scores` sheets (`max |diff| = 0.0` from `2012-2013` through `2026`).
* **2012–2013 sub-factor remapping:** All 11 non-zero numeric sub-factor differences (`max |diff| = 0.36`) between `Scores` and `Historical Data` occur in `2012-2013` due to WJP factor/sub-factor renumbering and swaps (alongside 26 total label-mismatch records across `2012-2013` and `2014`, including zero-delta label variants); `2015–2026` shows zero numeric discrepancies.
* **Cohort positioning (2026):** India's overall score (`0.4828`) trails the global median (`0.5199`) and G20 ex-India median (`0.6057`), while remaining above the lower-middle-income ex-India median (`0.4155`).
* **2014–2025 split screen & drift:** WJP Civil Justice (`+0.0326`) and Absence of Corruption (`+0.0138`) edge up, whereas Fundamental Rights (`-0.0900`), Constraints on Government Powers (`-0.0622`), and Criminal Justice (`-0.0587`) decline—tracking V-Dem `v2x_rule` (`-0.2030`) in levels/secular drift while diverging from WGI `RL` (`+0.0492`) and showing weak/non-synchronous first-difference co-movement.
* **WGI vintage sensitivity:** Comparing 2023 India estimates across vintages (`WGI_2026 - WGI_2024`) highlights material revisions on `RL` (`-0.2550`) and `VA` (`-0.1892`), alongside a smaller shift on `CC` (`+0.0306`).

## Repository Layout

* `archive/wjp-2026/` — Immutable WJP 2026 historical workbook and PDFs (`CHECKSUMS.sha256`).
* `scripts/wjp_historical_audit.py` — Longitudinal extraction, missingness, and peer percentiles.
* `scripts/wjp_next_checks.py` — Footnote filtering, 44-sub-factor reconciliation, and G20/income-group slices.
* `scripts/wjp_cross_index_triangulation.py` — Multi-index alignment and 3-panel triangulation plot.
* `scripts/wjp_flaw_checks.py` — DiD peer-shock flags, FDR/permutation tests, vintage checks, and `outputs/flaw_checks/`.
* `outputs/` — CSV/JSON audit tables, 2023 WGI vintage-revision table, and `SHA256SUMS.txt`.
* `figures/` — Exported triangulation charts.

## Replication & Integrity

```zsh
cd <repo-root>
python3 scripts/wjp_historical_audit.py
python3 scripts/wjp_next_checks.py
python3 scripts/wjp_cross_index_triangulation.py \
  --wjp-csv outputs/india_wjp_2026_historical_long.csv \
  --wgi-csv outputs/india_wgi_rl_cc_va_latest.csv \
  --vdem-csv outputs/india_vdem_v16_rol_series.csv \
  --out-csv outputs/wjp_wgi_vdem_triangulation_2014_2025.csv \
  --out-png figures/wjp_cross_index_triangulation_2014_2025.png
(cd outputs && shasum -a 256 -c SHA256SUMS.txt)
```

## Methodological Caveats & Flaw Checks

* **Level correlations vs. first differences:** High 2014–2025 Spearman rank correlations on WJP Factors 1, 4, and 8 against V-Dem `v2x_rule` or WGI `VA` do not hold in first differences (`rho_first_diff` is negative for Constraints and Criminal Justice vs. `v2x_rule`, and `+0.083` for Fundamental Rights vs. `VA`), pointing to shared secular drift rather than synchronous annual shocks.
* **Circularity & overlap flags:** Keep `circularity_or_overlap_flag` visible in `outputs/flaw_checks/step3_triangulation_robustness.csv`—especially on WGI `VA` (which ingests V-Dem inputs) and cross-vintage `RL` vs. `v2x_rule` comparisons.
* **Vintage revisions & coverage expansion:** Factor in the 2023 WGI `RL` revision (`-0.2550` in `WGI_2026 - WGI_2024`), `VA` revision (`-0.1892`), and WJP's country-coverage expansion from `97` to `143` jurisdictions alongside the `2017-2018` bin.
* **WGI vintage sign flips:** Re-running 2014–2025 checks on `WGI_2024` vs. `WGI_2026` leaves level signs intact (`Factor 2` vs. `CC` remains the most consistent AR(1)-residual co-mover), but flips 1st-difference/AR(1) signs on `Factor 1`, `Factor 7`, and `v2x_rule` and produces 6 zero-crossings (`2018 RL` through `2023 VA`).
* **Cohort & band-overlap parity:** Pair DiD flips with `SC_LB`–`SC_UB` band-overlap checks so high-ceiling jitter (as in Germany's `GOV_WGI_RL.EST`) is not conflated with structural regime breaks.

## Companion Repositories & License

Part of the four-repository open-science governance measurement audit program (*mutursprache*, ISSN 3056-6541; see [`CITATION_TRAIL.md`](./CITATION_TRAIL.md)):

* **V-Dem Audit Trilogy (`v1.4.0`):** [`ruralhuman/vdem-v16-audit-india`](https://github.com/ruralhuman/vdem-v16-audit-india)
* **WGI 2026 Sovereign Audit (`v2.1.1`):** [`ruralhuman/wgi-sovereign-audit`](https://github.com/ruralhuman/wgi-sovereign-audit)
* **Grier & Grier (2026) Re-Audit (`v1.2.1`):** [`ruralhuman/grier-2026-india-audit`](https://github.com/ruralhuman/grier-2026-india-audit)

Verify repository integrity with `shasum -a 256 -c SHA256SUMS.txt` (and `(cd outputs && shasum -a 256 -c SHA256SUMS.txt)`). Licensed under **CC BY-SA 4.0** (see [`LICENSE`](./LICENSE) and [`CITATION.cff`](./CITATION.cff)).
