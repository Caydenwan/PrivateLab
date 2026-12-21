"""Private-markets performance metrics.

Sign convention: cash flows are from the investor's (LP's) side. Contributions (capital calls) are negative,
distributions positive. A NAV at the end of a window is treated as a final positive flow, a NAV at the start
as an initial negative flow (the investor "buys" the portfolio at its reported value).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import brentq


def years(dates: pd.DatetimeIndex | list, start=None) -> np.ndarray:
    d = pd.DatetimeIndex(dates)
    s = d.min() if start is None else pd.Timestamp(start)
    return np.asarray((d - s).days, dtype=float) / 365.25


def xirr(dates, flows) -> float:
    """Annual IRR of dated flows; NaN when the flows never change sign or no root exists."""
    f = np.asarray(flows, dtype=float)
    if not (np.any(f > 0) and np.any(f < 0)):
        return np.nan
    t = years(dates)

    def npv(r):
        return np.sum(f / (1.0 + r) ** t)

    lo, hi = -0.99, 10.0
    try:
        if npv(lo) * npv(hi) > 0:
            return np.nan
        return float(brentq(npv, lo, hi, xtol=1e-10, maxiter=500))
    except (ValueError, OverflowError):
        return np.nan


def multiples(contributed: float, distributed: float, nav: float) -> dict:
    """TVPI = (D + NAV) / PI, DPI = D / PI, RVPI = NAV / PI."""
    if contributed <= 0:
        return {'tvpi': np.nan, 'dpi': np.nan, 'rvpi': np.nan}
    return {'tvpi': (distributed + nav) / contributed, 'dpi': distributed / contributed, 'rvpi': nav / contributed}


def ks_pme(calls: pd.Series, dists: pd.Series, nav_end: float, index: pd.Series, nav_start: float = 0.0) -> float:
    """Kaplan-Schoar PME: distributions plus ending NAV over contributions (plus starting NAV), each
    compounded with the public index to the end date. > 1 means the fund beat the index.

    calls, dists: positive amounts indexed by date. index: index level by date, covering every flow date
    and the start/end. The start date is the first index date, the end date the last.
    """
    end = index.index.max()
    grow = index.loc[end] / index
    num = float((dists * grow.reindex(dists.index)).sum()) + nav_end
    den = float((calls * grow.reindex(calls.index)).sum()) + nav_start * float(grow.iloc[0])
    return num / den if den > 0 else np.nan


def direct_alpha(calls: pd.Series, dists: pd.Series, nav_end: float, index: pd.Series, nav_start: float = 0.0) -> float:
    """Gredil-Griffiths-Stucke direct alpha: the IRR of the flows after compounding each one with the index
    to the end date, as a continuously compounded annual rate (log(1 + IRR))."""
    end = index.index.max()
    start = index.index.min()
    grow = index.loc[end] / index
    f = pd.concat([-calls * grow.reindex(calls.index), dists * grow.reindex(dists.index)])
    if nav_start:
        f = pd.concat([f, pd.Series([-nav_start * float(grow.loc[start])], index=[start])])
    f = pd.concat([f, pd.Series([nav_end], index=[end])])
    f = f.groupby(level=0).sum().sort_index()
    r = xirr(f.index, f.to_numpy())
    return float(np.log1p(r)) if np.isfinite(r) else np.nan
