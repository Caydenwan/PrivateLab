"""PrivateLab analysis on the OPERF panel: portfolio cash flows, vintage dispersion, PME, TA calibration,
pacing and liquidity stress, subscription lines. Writes results/*.json."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from privatelab import metrics, oregon, plan, ta  # noqa: E402

OUT = ROOT / 'results'
BUCKETS = [(0, 2014, 'pre-2015'), (2015, 2018, '2015-2018'), (2019, 2021, '2019-2021'), (2022, 2100, '2022+')]


def load() -> pd.DataFrame:
    p = pd.read_csv(ROOT / 'data' / 'operf_pe_panel.csv', parse_dates=['as_of'])
    f = oregon.quarterly_flows(p)
    f['age_years'] = (f['as_of'].dt.year + f['as_of'].dt.dayofyear / 365.25) - (f['vintage'] + 0.5)
    # a fund that drops out with value left is treated as sold at its last NAV in that quarter
    f['exit'] = np.where(f['dropped'], f['nav'], 0.0)
    return f


def portfolio(f: pd.DataFrame) -> dict:
    f = f.assign(unfunded=(f['commitment'] - f['contributed']).clip(lower=0).where(~f['liquidated'], 0.0))
    q = f.groupby('as_of').agg(nav=('nav', 'sum'), calls=('call', 'sum'), dists=('dist', 'sum'), funds=('fund_id', 'nunique'),
                               unfunded=('unfunded', 'sum'))
    q.loc[q.index.min(), ['calls', 'dists']] = np.nan                   # flows into the first report are unobserved
    q['dist_yield_ann'] = 4 * q['dists'] / q['nav'].shift()
    q['call_rate_ann'] = 4 * q['calls'] / q['unfunded'].shift()
    q['net_cash_flow'] = q['dists'] - q['calls']
    y = q.groupby(q.index.year).agg(calls=('calls', 'sum'), dists=('dists', 'sum'), nav_end=('nav', 'last'),
                                    dist_yield=('dist_yield_ann', 'mean'), call_rate=('call_rate_ann', 'mean'))
    y['net'] = y['dists'] - y['calls']
    return {'quarterly': {str(k.date()): {c: (None if pd.isna(v) else round(float(v), 4)) for c, v in r.items()} for k, r in q.iterrows()},
            'annual': {int(k): {c: round(float(v), 4) for c, v in r.items()} for k, r in y.iterrows()}}


def vintages(f: pd.DataFrame) -> dict:
    last = f[f['as_of'] == f['as_of'].max()]
    last = last[last['contributed'] > 0]
    out = {}
    for v, g in last.groupby('vintage'):
        tv = (g['distributed'] + g['nav']) / g['contributed']
        out[int(v)] = {'funds': int(len(g)), 'commitment': float(g['commitment'].sum()), 'paid_in': float(g['contributed'].sum()),
                       'pooled_tvpi': float((g['distributed'].sum() + g['nav'].sum()) / g['contributed'].sum()),
                       'pooled_dpi': float(g['distributed'].sum() / g['contributed'].sum()),
                       'tvpi_p25': float(tv.quantile(0.25)), 'tvpi_median': float(tv.median()), 'tvpi_p75': float(tv.quantile(0.75)),
                       'irr_median': float(g['irr_reported'].median()) if g['irr_reported'].notna().any() else None,
                       'share_below_1x': float((tv < 1).mean())}
    return out


def pme(f: pd.DataFrame, idx: pd.DataFrame) -> dict:
    """Window PME over the panel: positions at the first report are bought at reported NAV, flows at quarter
    ends, positions at the last report sold at reported NAV. Funds starting inside the window enter at zero."""
    start, end = f['as_of'].min(), f['as_of'].max()
    idx = idx[(idx.index >= start) & (idx.index <= end)]
    out = {'window': [str(start.date()), str(end.date())], 'note': 'quarter-end timing; first-report NAV treated as a contribution'}
    groups = {'all': f} | {name: f[(f.vintage >= a) & (f.vintage <= b)] for a, b, name in BUCKETS}
    for name, g in groups.items():
        nav0 = float(g.loc[g['as_of'] == start, 'nav'].sum())
        flows = g[g['as_of'] > start]
        calls = flows.groupby('as_of')['call'].sum()
        dists = flows.groupby('as_of')['dist'].sum() + flows.groupby('as_of')['exit'].sum()
        nav_end = float(g.loc[(g['as_of'] == end), 'nav'].sum())
        row = {'nav_start': nav0, 'calls': float(calls.sum()), 'dists': float(dists.sum()), 'nav_end': nav_end}
        cf = pd.concat([pd.Series([-nav0], index=[start]), -calls, dists, pd.Series([nav_end], index=[end])]).groupby(level=0).sum()
        row['window_irr'] = metrics.xirr(cf.index, cf.to_numpy())
        for k in idx.columns:
            s = idx[k].dropna()
            row[f'ks_pme_{k}'] = metrics.ks_pme(calls, dists, nav_end, s, nav_start=nav0)
            row[f'direct_alpha_{k}'] = metrics.direct_alpha(calls, dists, nav_end, s, nav_start=nav0)
            row[f'index_return_ann_{k}'] = float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1)
        out[name] = row
    return out


def params_from(cal: dict) -> ta.TAParams:
    rc = [cal['rc_ann_by_year'].get(y, np.nan) for y in range(1, 7)]
    rc = pd.Series(rc).ffill().bfill().clip(0.05, 0.95).tolist()
    return ta.TAParams(rc_ann=rc, bow=float(np.clip(cal['bow'], 0.5, 6.0)), life=cal['life'], g_ann=cal['g_ann'])


def main() -> None:
    f = load()
    res = {'portfolio': portfolio(f), 'vintages': vintages(f)}
    idx = pd.read_csv(ROOT / 'cache' / 'index_q.csv', index_col=0, parse_dates=True)
    res['pme'] = pme(f, idx)
    print('PME', json.dumps(res['pme']['all'], indent=0))
    cal = ta.calibrate(f[~f['prior_history'] | (f['as_of'] > f['as_of'].min())])
    res['ta_calibration'] = cal
    res['data_checks'] = {'funds': int(f['fund_id'].nunique()), 'fund_quarters': int(len(f)),
                          'negative_flow_rows': int(((f['call'] < -0.05) | (f['dist'] < -0.05)).sum()),
                          'dropped_funds': int(f['dropped'].sum()), 'funds_started_in_window': int((f['first_seen'] & ~f['prior_history']).sum())}
    p = params_from(cal)
    print('TA', cal)
    # scenario calibration: distribution yield in the drought vs the 2021 level, from the data
    ann = res['portfolio']['annual']
    yields = {y: v['dist_yield'] for y, v in ann.items()}
    base_y = float(np.median(list(yields.values())))
    drought = {y: yields[y] / base_y for y in (2022, 2023, 2024) if y in yields}
    res['distribution_yield'] = {'by_year': yields, 'median_2021_2026': base_y, 'scale_vs_median': drought}
    d22 = plan.Scenario('2022-style exit drought (calibrated)', [-0.16, 0.14, 0.10, 0.065], [-0.05, 0.04, 0.08, p.g_ann],
                        [drought.get(2022, 0.5), drought.get(2023, 0.55), drought.get(2024, 0.8), 1.0])
    # The pacing study plans with a 10% long-run NAV growth, the same rate the base case realises; the 2021-2026
    # window rate (which includes the 2022 markdowns) is used only as a sensitivity in docs/method.md.
    window_g = p.g_ann
    p = ta.TAParams(rc_ann=p.rc_ann, bow=p.bow, life=p.life, g_ann=plan.BASE.pe_g[0])
    d22.pe_g[-1] = p.g_ann
    k = plan.constant_commitment(p)
    kappa = plan.calibrate_pacing(p, k)
    sims = {}
    for sc in (plan.BASE, plan.GFC, d22):
        for pol in ('constant', 'pacing'):
            df = plan.simulate(pol, sc, p, const_commit=k, pace_scale=kappa)
            sims[f'{sc.name} | {pol}'] = {'pe_share_max': float(df.pe_share.max()), 'pe_share_mean': float(df.pe_share.mean()),
                                          'years_above_25pct': int((df.pe_share > 0.25).sum()),
                                          'years_outside_2pp': int(((df.pe_share - 0.20).abs() > 0.02).sum()),
                                          'year_back_within_2pp': plan.back_within(df, 0.20, 0.02),
                                          'commit_total_5y': float(df.commit.iloc[:5].sum()),
                                          'peak_net_call_pct_public': float(df.net_call_pct_public.max()),
                                          'peak_unfunded_pct_public': float(df.unfunded_pct_public.max()),
                                          'path': df.round(4).to_dict(orient='list')}
            print(sc.name, pol, {a: round(b, 3) for a, b in sims[f'{sc.name} | {pol}'].items() if a != 'path'})
    res['plan'] = {'assumptions': {'assets0_bn': 100, 'target': 0.20, 'benefit_rate': 0.03, 'base_public_return': 0.065,
                                   'constant_commit_per_100bn': k, 'pacing_scale': kappa}, 'runs': sims}
    # subscription line: a calibrated fund at the window's NAV growth and at a long-run 12% a year
    res['subscription_line'] = {}
    for label, g in (('window_growth', window_g), ('growth_12pct', 0.12)):
        pp = ta.TAParams(rc_ann=p.rc_ann, bow=p.bow, life=p.life, g_ann=g)
        proj = ta.project(100.0, pp, quarters=48)
        dates = pd.date_range('2015-03-31', periods=48, freq='QE')
        calls, dists = pd.Series(proj['call'].to_numpy(), index=dates), pd.Series(proj['dist'].to_numpy(), index=dates)
        res['subscription_line'][label] = {f'{dq}q_{int(r * 100)}pct': plan.subscription_line(calls, dists, float(proj['nav'].iloc[-1]), dates[-1], dq, r)
                                           for dq in (2, 4) for r in (0.05, 0.07)}
    print('subline', res['subscription_line'])
    OUT.mkdir(exist_ok=True)
    (OUT / 'privatelab.json').write_text(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
