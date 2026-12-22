import numpy as np
import pandas as pd
import pytest

from privatelab import metrics, oregon, plan, ta


def test_xirr_and_multiples():
    d = pd.to_datetime(['2020-01-01', '2022-01-01'])
    assert abs(metrics.xirr(d, [-100, 121]) - 0.10) < 1e-3
    assert np.isnan(metrics.xirr(d, [100, 121]))
    m = metrics.multiples(100, 60, 70)
    assert m['tvpi'] == 1.3 and m['dpi'] == 0.6 and abs(m['rvpi'] - 0.7) < 1e-12


def test_pme_is_one_and_alpha_zero_when_the_fund_tracks_the_index():
    idx = pd.Series([100.0, 110.0, 99.0, 120.0], index=pd.to_datetime(['2021-03-31', '2021-06-30', '2021-09-30', '2021-12-31']))
    calls = pd.Series([50.0], index=[idx.index[1]])
    units = 50.0 / 110.0
    dists = pd.Series([units * 99.0 * 0.4], index=[idx.index[2]])
    nav_end = units * 0.6 * 120.0
    assert abs(metrics.ks_pme(calls, dists, nav_end, idx) - 1.0) < 1e-12
    assert abs(metrics.direct_alpha(calls, dists, nav_end, idx)) < 1e-6
    # starting NAV is treated like a contribution at the start
    assert abs(metrics.ks_pme(calls * 0, dists * 0, 30 * 1.2, idx, nav_start=30) - 1.0) < 1e-12


SAMPLE = """Oregon Public Employees Retirement Fund
Private Equity Portfolio
As of June 30, 2026
($ in millions)
2020 Advent Latin American Private Equity Fund VII $150.0 $112.9 $22.5 $116.2 1.23x 7.1%
2025 Advent Latin American Private Equity Fund VIII LP $150.0 $0.0 $0.0 $0.0  n.m.
* 2009 BDCM Opportunity Fund III $100.0 $146.2 $190.3 $0.0 1.30x 5.8%
2000 2000 Riverside Capital Appreciation Fund $50.0 $45.7 $80.4 $0.0 1.76x 19.1%
* 2007 Asia Opportunity Fund III $150.0 $156.5 $140.6 ($0.0) 0.87x \u20102.8%
2016 Blackstone Capital Partners VII $1,450.0 $490.3 $509.2 $329.0 1.71x 12.1%
Total Private Equity $30,000.0 $25,000.0 $20,000.0 $15,000.0 1.40x 12.0%
"""


def test_parser_handles_the_report_rows():
    df = oregon.parse_text(SAMPLE, '2026-06-30')
    assert len(df) == 6
    r = df.set_index('fund')
    assert r.loc['2000 Riverside Capital Appreciation Fund', 'vintage'] == 2000
    assert r.loc['Asia Opportunity Fund III', 'liquidated'] and r.loc['Asia Opportunity Fund III', 'irr_reported'] == pytest.approx(-0.028)
    assert np.isnan(r.loc['Advent Latin American Private Equity Fund VIII LP', 'irr_reported'])
    assert r.loc['Blackstone Capital Partners VII', 'commitment'] == 1450.0
    # reported TVPI is consistent with the parsed columns
    x = r.loc['Advent Latin American Private Equity Fund VII']
    assert (x.distributed + x.nav) / x.contributed == pytest.approx(x.tvpi_reported, abs=0.006)


def test_linking_and_quarterly_flows():
    q1, q2, q3 = pd.Timestamp('2021-03-31'), pd.Timestamp('2021-06-30'), pd.Timestamp('2021-09-30')
    raw = pd.DataFrame([
        (q1, 2018, 'AEP IV OPERS Co-Investments', 37.5, 30.0, 5.0, 40.0),
        (q2, 2018, 'AEP IV OPERF Co-Investments', 37.5, 33.0, 6.0, 41.0),       # renamed in the report
        (q3, 2018, 'AEP IV OPERF Co-Investments', 37.5, 33.0, 9.0, 39.0),
        (q2, 2021, 'New Fund I', 100.0, 10.0, 0.0, 9.0),                      # starts inside the window
        (q3, 2021, 'New Fund I', 100.0, 25.0, 0.0, 24.0),
        (q1, 2010, 'Old Fund', 50.0, 50.0, 70.0, 5.0),                        # disappears with value left
        (q2, 2010, 'Old Fund', 50.0, 50.0, 71.0, 4.0),
        (q1, 2021, 'Centerbridge Capital Partners IV', 250.0, 100.0, 0.0, 110.0),
        (q2, 2020, 'Centerbridge Capital Partners IV', 250.0, 120.0, 0.0, 135.0),   # vintage revised
        (q1, 2015, 'Gap Fund', 80.0, 60.0, 10.0, 70.0),
        (q3, 2015, 'Gap Fund', 80.0, 65.0, 30.0, 55.0),                         # skipped in q2
    ], columns=['as_of', 'vintage', 'fund', 'commitment', 'contributed', 'distributed', 'nav'])
    f = oregon.quarterly_flows(oregon.link_funds(raw))
    aep = f[f.fund_id.str.startswith('aep')]
    assert aep.fund_id.nunique() == 1 and aep['call'].tolist() == [0.0, 3.0, 0.0] and aep['dist'].tolist() == [0.0, 1.0, 3.0]
    new = f[f.fund_id.str.startswith('new')]
    assert new['call'].tolist() == [10.0, 15.0] and not new['prior_history'].any()
    old = f[f.fund_id.str.startswith('old')]
    assert old['dropped'].tolist() == [False, True]
    cb = f[f.fund_id.str.startswith('centerbridge')]
    assert cb.fund_id.nunique() == 1 and cb['call'].tolist() == [0.0, 20.0] and (cb['vintage'] == 2020).all()
    gap = f[f.fund_id.str.startswith('gap')]
    assert gap['call'].tolist() == [0.0, 5.0] and gap['dist'].tolist() == [0.0, 20.0] and not gap['dropped'].any()


def test_ta_projection_calls_the_commitment_and_winds_down():
    p = ta.TAParams()
    df = ta.project(100.0, p, quarters=60)
    assert df['paid_in'].iloc[-1] == pytest.approx(100.0, abs=0.5)
    assert df['nav'].iloc[-1] < 0.02 * df['nav'].max()
    assert df['nav'].idxmax() < 40


def test_calibration_recovers_the_generating_parameters():
    p = ta.TAParams(rc_ann=[0.3, 0.4, 0.5, 0.6, 0.8], bow=2.0, g_ann=0.08)
    rows = []
    for v in range(12):                           # 12 vintages, observed over 6 years of quarters
        df = ta.project(100.0, p, quarters=v * 4 + 24)
        df = df.iloc[v * 4:]
        for _, r in df.iterrows():
            rows.append({'fund_id': f'f{v}', 'as_of': r['q'], 'call': r['call'], 'dist': r['dist'], 'commitment': 100.0,
                         'contributed': r['paid_in'], 'nav': r['nav'], 'age_years': r['age_years']})
    cal = ta.calibrate(pd.DataFrame(rows))
    assert cal['g_ann'] == pytest.approx(0.08, abs=0.003)
    assert cal['rc_ann_by_year'][2] == pytest.approx(0.4, abs=0.02)
    assert cal['bow'] == pytest.approx(2.0, abs=0.25)


def test_subscription_line_raises_irr_but_not_tvpi():
    dates = pd.date_range('2015-03-31', periods=40, freq='QE')
    calls = pd.Series(10.0, index=dates[:10])
    dists = pd.Series(8.0, index=dates[16:36])
    out = plan.subscription_line(calls, dists, 20.0, dates[-1], delay_q=4, rate_ann=0.06)
    assert out['with_line']['irr'] > out['no_line']['irr']
    assert out['with_line']['tvpi'] < out['no_line']['tvpi']


def test_pacing_keeps_the_base_case_at_target():
    p = ta.TAParams()
    k = plan.constant_commitment(p)
    for pol in ('constant', 'pacing'):
        df = plan.simulate(pol, plan.BASE, p, const_commit=k)
        assert df['pe_share'].mean() == pytest.approx(0.20, abs=0.01)
