"""A pension plan's private equity program: commitment pacing, the denominator effect and liquidity.

The plan holds public assets and a PE program built from annual vintage commitments, each projected with the
Takahashi-Alexander model. Benefit payments take a fixed share of assets each year. Two commitment policies:

* constant:  commit the same share of plan assets every year, sized so the mature base-case program sits at
             target on average
* pacing:    each year, project every live vintage three years ahead with the base-case model from its current
             state, and commit the level amount c (now and in each of the next two years) that brings the
             projected NAV to the target share of projected plan assets
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .ta import TAParams, project


@dataclass
class Scenario:
    name: str
    public_ret: list            # annual public-portfolio returns, year 1 first; the last value repeats
    pe_g: list                  # annual PE NAV growth (before calls and distributions)
    dist_scale: list            # multiplier on distribution rates per year (1 = normal)

    def at(self, xs: list, y: int) -> float:
        return xs[min(y, len(xs) - 1)]


BASE = Scenario('base', [0.065], [0.10], [1.0])
GFC = Scenario('2008-style shock', [-0.28, 0.20, 0.12, 0.065], [-0.20, 0.02, 0.12, 0.10], [0.35, 0.5, 0.8, 1.0])
DROUGHT = Scenario('2022-style exit drought', [-0.16, 0.14, 0.10, 0.065], [-0.05, 0.04, 0.08, 0.10], [0.5, 0.55, 0.8, 1.0])


def _paths(sc: Scenario, warmup: int, total: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Absolute-year arrays: base case before `warmup`, the scenario from then on."""
    def arr(xs, base):
        return np.array([base if y < warmup else sc.at(xs, y - warmup) for y in range(total)])
    return arr(sc.public_ret, BASE.public_ret[0]), arr(sc.pe_g, BASE.pe_g[0]), arr(sc.dist_scale, 1.0)


def unit_vintage(p: TAParams, start: int, total: int, g_y: np.ndarray, ds_y: np.ndarray) -> pd.DataFrame:
    """Annual call, distribution, year-end NAV and year-end unfunded of $1 committed at the start of year
    `start`, along the realised path (every vintage alive in a year feels that year's shock)."""
    nav, paid, rows = 0.0, 0.0, []
    for k in range((total - start) * 4):
        y = start + k // 4
        age_q = k + 1
        call = min(p.rc_q((age_q - 1) // 4 + 1) * (1.0 - paid), 1.0 - paid) if age_q / 4 <= p.life else 0.0
        grown = nav * (1 + g_y[y]) ** 0.25
        dist = p.rd_q(age_q / 4) * grown * ds_y[y]
        nav = grown + call - dist
        paid += call
        rows.append((y, call, dist, nav, 1.0 - paid))
    df = pd.DataFrame(rows, columns=['year', 'call', 'dist', 'nav', 'unfunded'])
    return df.groupby('year').agg(call=('call', 'sum'), dist=('dist', 'sum'), nav=('nav', 'last'),
                                  unfunded=('unfunded', 'last')).reindex(range(total), fill_value=0.0)


def simulate(policy: str, sc: Scenario, p: TAParams, assets0: float = 100.0, target: float = 0.20,
             years: int = 12, benefit_rate: float = 0.03, warmup: int = 15, const_commit: float = 5.0,
             pace_scale: float = 1.0) -> pd.DataFrame:
    """Plan path for `years` after `warmup` base-case years under the same policy (so the program is mature
    when the scenario starts). $ billions; plan assets start at assets0. The pacing rule only uses what is
    known at the start of each year plus base-case aggregate rates (no look-ahead into the scenario)."""
    total = warmup + years
    pub, g, ds = _paths(sc, warmup, total)
    units = {v: unit_vintage(p, v, total, g, ds) for v in range(total)}
    commits: dict[int, float] = {}
    public, nav_prev, unf_prev = assets0, 0.0, 0.0
    assets = assets0
    rows = []
    for y in range(total):
        if policy == 'constant':
            commit = const_commit * assets / assets0          # a fixed share of plan assets
        else:
            # Pacing: base-case TA projection of every live vintage from its current state, three years ahead,
            # plus the NAV that $1 committed now would have by then. Uses only what is known today.
            n3 = 0.0
            for v, c in commits.items():
                if c <= 0:
                    continue
                st = units[v].loc[y - 1] if y > 0 else None
                if st is None:
                    continue
                paid, nav_v = c * (1 - st['unfunded']), c * st['nav']
                age_q = (y - v) * 4
                n3 += float(project(c, p, quarters=12, paid_in=paid, nav=nav_v, start_age_q=age_q)['nav'].iloc[-1])
            unit = project(1.0, p, quarters=12)['nav']
            new3 = float(unit.iloc[11] + unit.iloc[7] + unit.iloc[3])    # commit c now and again in each of the next two years
            want = pace_scale * target * assets * (1 + BASE.public_ret[0] - benefit_rate) ** 3
            commit = float(np.clip((want - n3) / new3, 0.0, 3.0 * const_commit))
        commits[y] = commit
        call = sum(c * units[v].loc[y, 'call'] for v, c in commits.items())
        dist = sum(c * units[v].loc[y, 'dist'] for v, c in commits.items())
        nav = sum(c * units[v].loc[y, 'nav'] for v, c in commits.items())
        unf = sum(c * units[v].loc[y, 'unfunded'] for v, c in commits.items())
        benefits = benefit_rate * assets
        public = public * (1 + pub[y]) - call + dist - benefits
        assets = public + nav
        rows.append({'year': y - warmup + 1, 'commit': commit, 'call': call, 'dist': dist, 'net_call': call - dist,
                     'pe_nav': nav, 'unfunded': unf, 'public': public, 'assets': assets, 'pe_share': nav / assets,
                     'pe_exposure': (nav + unf) / assets, 'net_call_pct_public': (call - dist) / public,
                     'unfunded_pct_public': unf / public})
        nav_prev, unf_prev = nav, unf
    return pd.DataFrame(rows[warmup:]).reset_index(drop=True)


def constant_commitment(p: TAParams, assets0: float = 100.0, target: float = 0.20, benefit_rate: float = 0.03) -> float:
    """Annual commitment per $100bn of plan assets whose mature base-case program sits at target on average."""
    lo, hi = 0.5, 30.0
    for _ in range(40):
        mid = (lo + hi) / 2
        share = simulate('constant', BASE, p, assets0, target, years=12, benefit_rate=benefit_rate, const_commit=mid)['pe_share'].mean()
        lo, hi = (mid, hi) if share < target else (lo, mid)
    return (lo + hi) / 2


def calibrate_pacing(p: TAParams, const_commit: float, target: float = 0.20) -> float:
    """Scale on the pacing rule's NAV target so that, in the base case, the program sits at target on average
    (the rule's three-year projection is only approximate). Fitted once on the base case, then held fixed."""
    lo, hi = 0.7, 1.3
    for _ in range(30):
        mid = (lo + hi) / 2
        share = simulate('pacing', BASE, p, target=target, const_commit=const_commit, pace_scale=mid)['pe_share'].mean()
        lo, hi = (mid, hi) if share < target else (lo, mid)
    return (lo + hi) / 2


def back_within(df: pd.DataFrame, target: float, band: float):
    """First year after the peak deviation in which the share is back within target +/- band and stays there."""
    dev = (df['pe_share'] - target).abs()
    peak = int(dev.idxmax())
    for y in range(peak, len(df)):
        if (dev.iloc[y:] <= band).all():
            return int(df['year'].iloc[y])
    return None


def subscription_line(calls: pd.Series, dists: pd.Series, nav_end: float, end: pd.Timestamp,
                      delay_q: int, rate_ann: float) -> dict:
    """Effect of funding each capital call with a credit line for `delay_q` quarters at `rate_ann`.
    The LP pays the call plus interest `delay_q` quarters later. Returns IRR and TVPI with and without."""
    from .metrics import xirr
    def stats(c):
        f = pd.concat([-c, dists, pd.Series([nav_end], index=[end])]).groupby(level=0).sum().sort_index()
        return {'irr': xirr(f.index, f.to_numpy()), 'tvpi': (dists.sum() + nav_end) / c.sum()}
    late = calls.copy()
    late.index = late.index + pd.DateOffset(months=3 * delay_q)
    late = late * (1 + rate_ann) ** (delay_q / 4)
    late.index = late.index.map(lambda d: min(d, end))           # calls still outstanding are paid at the end
    return {'no_line': stats(calls), 'with_line': stats(late), 'delay_quarters': delay_q, 'rate_ann': rate_ann}
