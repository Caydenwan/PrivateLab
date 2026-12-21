"""Oregon PERF (OPERF) quarterly Private Equity Portfolio reports: download, parse, link funds across quarters.

Each public report lists every partnership with vintage year, capital commitment, total capital contributed,
total capital distributed, fair market value, TVPI and IRR, in $ millions, as of a quarter end. Consecutive
reports differ by one quarter of capital calls and distributions, which is what makes this a cash-flow
dataset. The PDFs are downloaded in GitHub Actions and never committed; only the parsed table is.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

import pandas as pd

BASE = 'https://www.oregon.gov/treasury/invested-for-oregon/Documents/Invested-for-OR-Performance-and-Holdings/'
REPORTS = {   # quarter end -> path under BASE (file names are not consistent across years)
    '2021-03-31': '2021/OPERF-Private-Equity-Portfolio-Quarter-1-2021.pdf',
    '2021-06-30': '2021/OPERF-Private-Equity-Portfolio-Quarter-2-2021.pdf',
    '2021-09-30': '2021/OPERF-Private-Equity-Portfolio-Quarter-3-2021.pdf',
    '2021-12-31': '2021/OPERF-Private-Equity-Portfolio-Quarter-4-2021.pdf',
    '2022-03-31': '2022/FOIA-Q1-2022-OPERF.pdf',
    '2022-06-30': '2022/OPERF-Private-Equity-Q2-2022.pdf',
    '2022-09-30': '2022/FOIA-Q3-2022-OPERF.pdf',
    '2022-12-31': '2022/OPERF-Private-Equity-Portfolio-Quarter-4-2022.pdf',
    '2023-03-31': '2023/1Q23-PE-Portfolio-Report.pdf',
    '2023-06-30': '2023/OPERF-Private-Equity-Portfolio-Quarter-2-2023.pdf',
    '2023-09-30': '2023/PrivateEquity-Q3-2023.pdf',
    '2023-12-31': '2023/OPERF_Private_Equity_Portfolio_-_Quarter_4_2023.pdf',
    '2024-03-31': '2024/OPERF_Private_Equity_Portfolio_-_Quarter_1_2024.pdf',
    '2024-06-30': '2024/OPERF_Private_Equity_Portfolio_-_Quarter_2_2024.pdf',
    '2024-09-30': '2024/OPERF_Private_Equity_Portfolio_-_Quarter_3_2024.pdf',
    '2024-12-31': '2024/OPERF_Private_Equity_Portfolio_-_Quarter_4_2024.pdf',
    '2025-03-31': '2025/OPERF_Private_Equity_Portfolio_-_Quarter_1_2025.pdf',
    '2025-06-30': '2025/OPERF_Private_Equity_Portfolio_-_Quarter_2_2025.pdf',
    '2025-09-30': '2025/OPERF_Private_Equity_Portfolio_-_Quarter_3_2025.pdf',
    '2025-12-31': '2026/OPERF-Private-Equity-Portfolio-Quarter-4-2025.pdf',
    '2026-03-31': '2026/OPERF-Private-Equity-Portfolio-Quarter-1-2026.pdf',
    '2026-06-30': '2026/OPERF-Private-Equity-Portfolio-Quarter-2-2026.pdf',
}

_MONEY = r'(\(?\$\s?\(?-?[\d,]+\.\d+\)?)'
ROW = re.compile(r'^(\*\s*)?((?:19|20)\d{2})\s+(.+?)\s+' + r'\s+'.join([_MONEY] * 4) + r'\s*(.*)$')
AS_OF = re.compile(r'As of\s+([A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|[A-Z][a-z]+,?\s+\d{4})')


def money(tok: str) -> float:
    neg = '(' in tok or '-' in tok
    v = float(re.sub(r'[^\d.]', '', tok))
    return -v if neg else v


def parse_tail(tail: str) -> tuple[float, float]:
    """TVPI ('1.23x') and IRR ('7.1%', '-2.8%', 'n.m.', 'NM') from the end of a row."""
    t = tail.replace('\u2010', '-').replace('\u2011', '-').replace('\u2212', '-')
    tv = re.search(r'([\d.]+)x', t)
    ir = re.search(r'(-?[\d.]+)%', t)
    return (float(tv.group(1)) if tv else float('nan'), float(ir.group(1)) / 100 if ir else float('nan'))


def parse_text(text: str, as_of: str) -> pd.DataFrame:
    rows = []
    for line in text.splitlines():
        line = line.strip().replace('\u2010', '-').replace('\u2011', '-')
        m = ROW.match(line)
        if not m:
            continue
        star, vint, name, c, pi, d, nav, tail = m.groups()
        if name.lower().startswith(('total', 'subtotal')):
            continue
        tvpi, irr = parse_tail(tail)
        rows.append({'as_of': pd.Timestamp(as_of), 'vintage': int(vint), 'fund': name.strip(),
                     'liquidated': bool(star), 'commitment': money(c), 'contributed': money(pi),
                     'distributed': money(d), 'nav': money(nav), 'tvpi_reported': tvpi, 'irr_reported': irr})
    return pd.DataFrame(rows)


def download(cache: Path) -> dict[str, Path]:
    import urllib.request
    cache.mkdir(parents=True, exist_ok=True)
    out = {}
    for q, path in REPORTS.items():
        f = cache / f'operf_pe_{q}.pdf'
        if not f.exists():
            req = urllib.request.Request(BASE + path, headers={'User-Agent': 'Mozilla/5.0 (PrivateLab research project)'})
            try:
                f.write_bytes(urllib.request.urlopen(req, timeout=60).read())
            except Exception as e:  # a missing quarter is reported, not fatal
                print('download failed', q, e)
                continue
        out[q] = f
    return out


def parse_pdf(path: Path, as_of: str) -> pd.DataFrame:
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        text = '\n'.join(p.extract_text() or '' for p in pdf.pages)
    df = parse_text(text, as_of)
    found = AS_OF.search(text)
    df.attrs['as_of_text'] = found.group(1) if found else None
    return df


# Renames seen in the reports that string similarity cannot catch
RENAMES = {r'\busv\b': 'union square ventures', r'^noal$': 'novalpina capital i'}


def norm(name: str) -> str:
    s = name.lower().replace('opers', 'operf')
    for pat, rep in RENAMES.items():
        s = re.sub(pat, rep, s)
    s = re.sub(r'\b(l\.?\s?p\.?|scsp|llc|ltd|inc|fund|the)\b', ' ', s)
    s = re.sub(r'[^a-z0-9]+', ' ', s)
    return ' '.join(s.split())


def link_funds(raw: pd.DataFrame, cutoff: float = 0.86) -> pd.DataFrame:
    """Give each partnership one id across quarters.

    The reports revise vintage years by a year now and then (Centerbridge IV: 2021, then 2020), rename funds
    (OPERS / OPERF) and skip a fund for a quarter, so the id is the normalized name alone; the vintage is added
    only where two funds share a normalized name in the same report. A fund that first appears after the
    first report is then linked to an earlier fund that is missing from that report if the vintage is within a
    year, the commitment within 5% and the names similar (difflib ratio >= cutoff). The vintage kept is the
    latest one reported."""
    raw = raw.copy()
    raw['key'] = raw['fund'].map(norm)
    # a fund later reported in series (Pathway III-Co Series A to D) is summed back into one line
    series = raw['key'].str.contains(r' (?:co )?series [a-z]$', regex=True)
    if series.any():
        raw.loc[series, 'key'] = raw.loc[series, 'key'].str.replace(r' series [a-z]$', '', regex=True)
        num = ['commitment', 'contributed', 'distributed', 'nav']
        agg = raw[series].groupby(['as_of', 'key'], as_index=False).agg(
            {**{c: 'sum' for c in num}, 'vintage': 'min', 'fund': 'first', 'liquidated': 'all',
             'tvpi_reported': 'mean', 'irr_reported': 'mean'})
        raw = pd.concat([raw[~series], agg], ignore_index=True)
    dup = raw.duplicated(['as_of', 'key'], keep=False)
    raw.loc[dup, 'key'] = raw.loc[dup, 'key'] + '|' + raw.loc[dup, 'vintage'].astype(str)
    quarters = sorted(raw['as_of'].unique())
    alias: dict[str, str] = {}
    info: dict[str, tuple] = {}                         # id -> (vintage, commitment, last quarter seen)
    for q in quarters:
        cur = raw[raw.as_of == q].drop_duplicates('key').set_index('key')
        for k, r in cur.iterrows():
            if k in alias or k in info or q == quarters[0]:
                continue
            best, score = None, 0.0
            for g, (v, c, last) in info.items():
                if last >= q or g in cur.index or abs(v - r['vintage']) > 1 or abs(c - r['commitment']) > 0.05 * max(1.0, r['commitment']):
                    continue
                s_ = difflib.SequenceMatcher(None, g, k).ratio()
                if s_ > score:
                    best, score = g, s_
            if best is not None and score >= cutoff:
                alias[k] = best
        for k, r in cur.iterrows():
            i = alias.get(k, k)
            info[i] = (r['vintage'], r['commitment'], q)
    raw['fund_id'] = raw['key'].map(lambda k: alias.get(k, k))
    raw = raw.drop_duplicates(['fund_id', 'as_of'], keep='first')
    raw['vintage'] = raw.groupby('fund_id')['vintage'].transform('last')
    return raw


def quarterly_flows(panel: pd.DataFrame) -> pd.DataFrame:
    """Per fund and quarter: calls and distributions as changes in the cumulative totals.

    A fund's first report gives its position at that date (flows before it are not observed). A fund that
    stops appearing after reporting zero NAV is treated as fully liquidated. Negative changes (recallable
    distributions, restatements) are kept and counted."""
    p = panel.sort_values(['fund_id', 'as_of']).copy()
    first_q = p['as_of'].min()
    g = p.groupby('fund_id')
    p['call'] = g['contributed'].diff()
    p['dist'] = g['distributed'].diff()
    p['first_seen'] = p['call'].isna()
    # a fund first reported after the first quarter started inside the window: everything so far is new flow
    late = p['first_seen'] & (p['as_of'] > first_q)
    p.loc[late, 'call'] = p.loc[late, 'contributed']
    p.loc[late, 'dist'] = p.loc[late, 'distributed']
    p['prior_history'] = p['first_seen'] & ~late          # position held at the window start
    p[['call', 'dist']] = p[['call', 'dist']].fillna(0.0)
    # a fund that drops out of the reports for good with value left is treated as sold at its last NAV
    last = g['as_of'].transform('max')
    p['dropped'] = (last < p['as_of'].max()) & (p['as_of'] == last) & (p['nav'].abs() > 0.05)
    return p
