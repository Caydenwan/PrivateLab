# PrivateLab

**Private equity cash flows, performance and liquidity from a real LP's quarterly disclosures.**

Yunhao (Cayden) Wan · Independent research

Work in progress. The data are the Oregon Public Employees Retirement Fund's (OPERF) public quarterly Private
Equity Portfolio reports, Q1 2021 to Q2 2026: for every partnership, commitment, capital contributed, capital
distributed, fair value, TVPI and IRR. Consecutive reports differ by one quarter of capital calls and
distributions, which turns 22 snapshots into a fund-level cash-flow panel.

| Module | What it does |
|---|---|
| `privatelab/oregon.py` | Download (in GitHub Actions), parse, link each fund across quarters, quarterly calls and distributions |
| `privatelab/metrics.py` | IRR, TVPI/DPI/RVPI, Kaplan-Schoar PME, direct alpha |
| `privatelab/ta.py` | Takahashi-Alexander model of calls, distributions and NAV, calibrated to the panel |
| `privatelab/plan.py` | Pension PE program: commitment pacing vs a fixed share, denominator effect and liquidity under stress; subscription lines |

```bash
pip install -r requirements.txt
python -m pytest -q
python scripts/build_data.py && python scripts/analyze.py     # needs internet (runs in GitHub Actions)
```
