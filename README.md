# PrivateLab

**Private equity cash flows, benchmarking and liquidity planning from a real LP's public quarterly reports.**

Yunhao (Cayden) Wan · Independent research

The data are the Oregon Public Employees Retirement Fund's (OPERF) public quarterly Private Equity Portfolio
reports, Q1 2021 to Q2 2026. For every partnership each report gives commitment, capital contributed, capital
distributed, fair value, TVPI and IRR. Consecutive reports differ by one quarter of capital calls and
distributions, so 22 snapshots become a fund-level cash-flow panel: **451 funds, 9,356 fund-quarters,
$65.8bn of commitments, $24.7bn of NAV at June 2026.**

## Results

**1. Liquidity: the 2022-23 exit drought, in an LP's own cash flows**

| Year | Calls ($bn) | Distributions ($bn) | Net to LP ($bn) | Distribution yield (annualized, on NAV) |
|---|---|---|---|---|
| 2021 (Q2-Q4) | 4.5 | 6.4 | +1.9 | 34% |
| 2022 | 3.3 | 3.9 | +0.6 | 15% |
| 2023 | 2.9 | 2.4 | **-0.5** | **9%** |
| 2024 | 2.4 | 4.7 | +2.3 | 18% |
| 2025 | 2.2 | 4.3 | +2.1 | 17% |
| 2026 (H1) | 1.2 | 1.9 | +0.8 | 15% |

**2. Benchmarking against public markets (window Q1 2021 to Q2 2026)**

The window PME buys the portfolio at its March 2021 reported NAV, applies every call and distribution at quarter
end, and sells at the June 2026 NAV.

| Funds | Window IRR | KS-PME vs S&P 500 TR | Direct alpha vs S&P 500 | KS-PME vs MSCI ACWI | Direct alpha vs ACWI |
|---|---|---|---|---|---|
| All | 6.9% | 0.83 | -6.8% | 0.89 | -4.4% |
| Vintages before 2015 | 0.2% | 0.79 | -11.5% | 0.84 | -8.1% |
| 2015-2018 | 7.3% | 0.85 | -5.8% | 0.92 | -2.9% |
| 2019-2021 | 8.7% | 0.82 | -6.2% | 0.87 | -4.5% |
| 2022 onward | 15.0% | 0.91 | -5.7% | 0.91 | -5.9% |

The S&P 500 returned 14.5% a year over the window. Read with care: the start is a reported NAV at a market high,
reported NAVs are smoothed and lag public prices, and five years is a short window for funds that live twelve.

**3. Vintage dispersion (June 2026).** 2019 and 2020 funds are at TVPI 1.4 but DPI only 0.38 and 0.55: most of the
value is still marks, not cash. 23% of 2021-vintage funds are below 1.0x.

**4. Takahashi-Alexander model calibrated to the panel.** Funds call 13%, 29%, 41%, 40% and 49% of their unfunded
commitment in years 1 to 5; distribution bow 1.9; NAV growth 4.7% a year over the window.

**5. Commitment pacing and the denominator effect** ($100bn plan, 20% PE target, 3% benefit payments a year;
fixed share of assets vs a pacing rule that projects every vintage three years ahead with the calibrated model)

| Scenario | Policy | Peak PE share | Back within 20% ± 2pp | Commitments, first 5 years ($bn) | Peak net calls / public assets | Peak unfunded / public assets |
|---|---|---|---|---|---|---|
| 2008-style shock | Fixed share | 26.2% | year 6 | 38.9 | 5.2% | 22.7% |
| 2008-style shock | Pacing | 26.3% | **year 4** | 36.7 | 5.2% | 22.8% |
| 2023-style drought (calibrated) | Fixed share | 22.8% | year 3 | 43.0 | 2.0% | 18.2% |
| 2023-style drought (calibrated) | Pacing | 22.5% | year 3 | 42.3 | 1.7% | 18.3% |

Pacing cannot prevent the overshoot (public assets fall at once, PE marks and unfunded calls do not) but it
brings the allocation back two years sooner after a 2008-style shock (one to two years across growth assumptions
from 4.7% to 12%; see the method notes). The drought scenario uses the observed
2023 distribution yield, 58% of the 2021-2026 median.

**6. Subscription lines.** Delaying calls four quarters on a 5% credit line lifts the IRR of a 12%-a-year fund
from 12.0% to 14.4% while TVPI falls from 1.60 to 1.52. On a fund growing 4.7% a year, a 7% line *lowers* IRR from
4.7% to 3.9%: a line flatters IRR only when the fund out-earns its cost.

## How it works

| Module | What it does |
|---|---|
| `privatelab/oregon.py` | Download (GitHub Actions), parse, link each fund across quarters, quarterly calls and distributions |
| `privatelab/metrics.py` | IRR, TVPI/DPI/RVPI, Kaplan-Schoar PME, direct alpha |
| `privatelab/ta.py` | Takahashi-Alexander model and its calibration |
| `privatelab/plan.py` | Pension PE program: pacing vs fixed share, denominator effect, liquidity; subscription lines |

Data checks (`results/parse_report.json`): TVPI recomputed from the parsed columns matches the report in all but
2-7 rows per quarter from Q3 2021 (Q1-Q2 2021 reports used another TVPI definition). Funds are linked by
normalized name because reports revise vintage years, skip funds for a quarter, split funds into series and
rename them; a first version that keyed on vintage double-counted the distributions of 53 funds.
See [method and limitations](docs/method.md).

```bash
pip install -r requirements.txt
python -m pytest -q
python scripts/build_data.py && python scripts/analyze.py     # needs internet (runs in GitHub Actions)
```
The PDFs and index levels are downloaded in GitHub Actions and not committed; the parsed panel
(`data/operf_pe_panel.csv`) and results are.
