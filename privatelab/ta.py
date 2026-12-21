"""Takahashi-Alexander (2002) model of a private fund's calls, distributions and NAV, quarterly.

    call_t  = RC(age) * (commitment - paid_in_{t-1})
    dist_t  = RD(age) * NAV_{t-1} * (1 + g)          with  RD(age) = Y * (age / L) ** B
    NAV_t   = NAV_{t-1} * (1 + g) + call_t - dist_t

RC is a contribution rate per year of fund age (as fraction of unfunded commitment), Y the distribution yield,
B the bow (how slowly distributions ramp up), L the fund life and g the quarterly NAV growth. All rates here
are quarterly unless named _ann.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class TAParams:
    rc_ann: list = field(default_factory=lambda: [0.25, 0.33, 0.50, 0.67, 1.0])   # by fund year 1..5, then last
    bow: float = 2.5
    life: float = 12.0
    yield_floor: float = 0.0
    g_ann: float = 0.10

    def rc_q(self, year: int) -> float:
        a = self.rc_ann[min(year, len(self.rc_ann)) - 1]
        return 1 - (1 - a) ** 0.25           # quarterly rate that calls the same share over a year

    def rd_q(self, age_years: float) -> float:
        rd_ann = max(self.yield_floor, min(1.0, (age_years / self.life) ** self.bow))
        return 1 - (1 - rd_ann) ** 0.25


def project(commitment: float, p: TAParams, quarters: int = 60, paid_in: float = 0.0, nav: float = 0.0,
            start_age_q: int = 0, g_q: np.ndarray | None = None) -> pd.DataFrame:
    """Quarter-by-quarter projection from a fund's current state. g_q overrides growth per quarter (scenarios)."""
    g = np.full(quarters, (1 + p.g_ann) ** 0.25 - 1) if g_q is None else np.asarray(g_q, float)
    rows = []
    for k in range(quarters):
        age_q = start_age_q + k + 1
        year = (age_q - 1) // 4 + 1
        call = p.rc_q(year) * max(0.0, commitment - paid_in) if age_q / 4 <= p.life else 0.0
        grown = nav * (1 + g[k])
        dist = p.rd_q(age_q / 4) * grown
        nav = grown + call - dist
        paid_in += call
        rows.append({'q': k + 1, 'age_years': age_q / 4, 'call': call, 'dist': dist, 'nav': nav, 'paid_in': paid_in})
    return pd.DataFrame(rows)


def calibrate(flows: pd.DataFrame, life: float = 12.0) -> dict:
    """Fit the model's age profiles to observed quarterly flows (one row per fund-quarter with call, dist,
    commitment, contributed, nav, and age_years at the quarter end).

    Contribution rates: pooled call / unfunded-at-start by fund year. Distribution profile: pooled
    dist / NAV-at-start by age, then the bow fitted by least squares on log(rate) = B * log(age / L).
    Growth: pooled (NAV change - calls + distributions) / NAV-at-start."""
    f = flows.copy()
    f['unfunded0'] = (f['commitment'] - (f['contributed'] - f['call'])).clip(lower=0)
    f = f.sort_values(['fund_id', 'as_of'])
    f['nav_prev'] = f.groupby('fund_id')['nav'].shift()
    f = f[f['nav_prev'].notna()]
    f['year'] = np.ceil(f['age_years']).clip(lower=1).astype(int)
    rc = {}
    for y, g in f[f['unfunded0'] > 0.5].groupby(f['year'].clip(upper=6)):
        q = g['call'].clip(lower=0).sum() / g['unfunded0'].sum()
        rc[int(y)] = float(1 - (1 - min(q, 0.999)) ** 4)                 # quarterly pooled -> annual
    d = f[f['nav_prev'] > 0.5]
    prof = {}
    for a, g in d.groupby(np.ceil(d['age_years']).clip(1, 20)):
        rq = g['dist'].clip(lower=0).sum() / g['nav_prev'].sum()
        prof[int(a)] = float(1 - (1 - min(rq, 0.999)) ** 4)
    ages = np.array(sorted(prof))
    rates = np.array([prof[a] for a in ages])
    ok = (rates > 0) & (ages < life)
    bow = float(np.sum(np.log(ages[ok] / life) * np.log(rates[ok])) / np.sum(np.log(ages[ok] / life) ** 2)) if ok.sum() >= 3 else np.nan
    gq = float((d['nav'] - d['nav_prev'] - d['call'] + d['dist']).sum() / d['nav_prev'].sum())
    return {'rc_ann_by_year': rc, 'dist_rate_ann_by_age': prof, 'bow': bow, 'life': life,
            'g_q': gq, 'g_ann': float((1 + gq) ** 4 - 1), 'fund_quarters': int(len(f))}
