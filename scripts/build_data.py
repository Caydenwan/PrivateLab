"""Download the OPERF quarterly PE reports and index levels (GitHub Actions only), parse, check, link funds.

Outputs (committed): data/operf_pe_panel.csv (one row per fund and quarter, as reported, $ millions),
results/parse_report.json. Cached, not committed: the PDFs and the index levels.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from privatelab import oregon  # noqa: E402

CACHE = ROOT / 'cache'
INDICES = {'SP500TR': '^SP500TR', 'ACWI': 'ACWI'}


def indices() -> pd.DataFrame:
    f = CACHE / 'index_q.csv'
    if f.exists():
        return pd.read_csv(f, index_col=0, parse_dates=True)
    import yfinance as yf
    out = {}
    for k, t in INDICES.items():
        s = yf.download(t, start='2020-06-01', auto_adjust=True, progress=False)['Close'].squeeze().dropna()
        out[k] = s.groupby(s.index.to_period('Q')).last()
    df = pd.DataFrame(out)
    df.index = df.index.to_timestamp(how='end').normalize()
    df.to_csv(f)
    return df


def main() -> None:
    pdfs = oregon.download(CACHE / 'pdf')
    frames, report = [], {'quarters': {}}
    for q, path in sorted(pdfs.items()):
        df = oregon.parse_pdf(path, q)
        tv = (df['distributed'] + df['nav']) / df['contributed'].where(df['contributed'] > 0)
        bad = (tv - df['tvpi_reported']).abs() > 0.015
        report['quarters'][q] = {'rows': int(len(df)), 'as_of_in_pdf': df.attrs.get('as_of_text'),
                                 'commitment_total': float(df['commitment'].sum()), 'nav_total': float(df['nav'].sum()),
                                 'tvpi_mismatch_rows': int(bad.sum()), 'tvpi_mismatch_examples': df.loc[bad, 'fund'].head(5).tolist()}
        print(q, report['quarters'][q])
        frames.append(df)
    raw = pd.concat(frames, ignore_index=True)
    panel = oregon.link_funds(raw)
    report['funds'] = int(panel['fund_id'].nunique())
    report['rows'] = int(len(panel))
    report['missing_quarters'] = sorted(set(oregon.REPORTS) - set(pdfs))
    (ROOT / 'data').mkdir(exist_ok=True)
    panel.drop(columns=['key']).to_csv(ROOT / 'data' / 'operf_pe_panel.csv', index=False)
    (ROOT / 'results').mkdir(exist_ok=True)
    (ROOT / 'results' / 'parse_report.json').write_text(json.dumps(report, indent=1))
    idx = indices()
    print('index quarters', len(idx), idx.index.min().date(), idx.index.max().date())


if __name__ == '__main__':
    main()
