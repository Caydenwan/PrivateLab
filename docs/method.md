# Method and limitations

## Panel
* Source: OPERF Private Equity Portfolio reports (public, quarterly), Q1 2021 to Q2 2026, $ millions.
* Quarterly call = change in cumulative contributed; distribution = change in cumulative distributed.
* Funds held at the first report enter at their reported NAV; flows before that are not observed. Funds first
  reported later enter at zero, so their whole contributed and distributed amounts count as window flows.
* 51 fund-quarters have negative changes (recallable distributions, restatements); they are kept.
* Linking: normalized name (punctuation, LP/fund words, OPERS/OPERF, USV, Novalpina/NOAL); vintage added only
  where two funds share a name in one report; series (Pathway III-Co A-D) summed into the parent; fuzzy match
  for a fund that reappears under a new name with the same commitment and a vintage within a year.

## Benchmarks
* KS-PME (Kaplan and Schoar 2005) and direct alpha (Gredil, Griffiths and Stucke 2014), against the S&P 500
  total return index and the MSCI ACWI ETF, quarter-end levels.
* Window version: the starting NAV is treated as a contribution at the start, the ending NAV as a distribution.
  This mixes manager skill with how fairly the March 2021 NAV was marked; reported NAVs are appraisal-based and
  lag public markets, which flatters private equity in falling markets and penalizes it in rising ones.
* All flows at quarter end (no intra-quarter dates in the reports).

## Takahashi-Alexander calibration
* Contribution rate by fund year: pooled calls over unfunded commitment at the start of each quarter.
* Distribution rate by age: pooled distributions over NAV at the start of the quarter; bow fitted by least
  squares on log(rate) = B log(age / 12).
* Growth: pooled (NAV change - calls + distributions) / NAV at the start, 2021-2026. This window included the
  2022 markdowns, so 4.7% a year is low for a long-run assumption. The pacing study therefore plans with 10%,
  the same rate its base case realises; the subscription-line study shows both 4.7% and a 12% fund.

## Pacing study
* $100bn plan, 20% target, 3% of assets paid as benefits each year, public assets earning 6.5% in the base case.
* Fifteen base-case warm-up years under the same policy, so the program is mature when a scenario starts.
* Every live vintage feels each year's shock; the pacing rule only uses what is known at the start of the year
  and base-case projections (no look-ahead). Its target scale is fitted once so the base case averages 20%.
* 2008-style: public -28%, PE marks -20%, distribution rates at 35%, 50%, 80% of normal over three years.
  2023-style drought: public -16%, PE -5%, distribution rates at the observed 2022-2024 ratios to the median.

* Sensitivity to the growth assumption (same rate in the base case and in the pacing rule), 2008-style shock,
  first year back within 2 points of target, fixed share vs pacing: 4.7%: year 6 vs 5; 8%: 6 vs 4; 10%: 6 vs 4;
  12%: 5 vs 4. Pacing recovers one to two years sooner in every case; the peak share is about the same.
* Correction (2026-12-22): the first version realised 10% in the base case but projected 4.7% inside the pacing
  rule. Making them equal left the 2008-style result unchanged (year 6 vs 4).

## Not covered
* Fees and carry are inside the reported net figures; no gross-to-net analysis.
* One LP's portfolio: OPERF's manager selection, not the PE market.
* Index levels and PDFs are not committed; the workflow downloads them.
