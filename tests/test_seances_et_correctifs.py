"""Séances / fériés, Weekly Open DE30, force devise partielle, KPI ADX, bascule HMA."""

from __future__ import annotations

import random
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest
import pytz

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bluestar.clock import FixedClock  # noqa: E402
from bluestar.config import ASSETS, SESSION_GROUP, STRENGTH_PAIRS  # noqa: E402
from bluestar.engine import analyze_asset, run_scan  # noqa: E402
from bluestar.levels import weekly_open  # noqa: E402
from bluestar.signals import hma_state  # noqa: E402
from bluestar.timeutil import open_minutes_between  # noqa: E402
from bluestar.ui.render import kpi_html  # noqa: E402


def utc(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=UTC)


def bars(last_open: datetime, n: int = 300) -> pd.DataFrame:
    idx = pd.date_range(end=pd.Timestamp(last_open), periods=n, freq="15min")
    return pd.DataFrame({"open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0}, index=idx)


def reason_for(ticker: str, last_open: datetime, now: datetime) -> str:
    frames = {"M15": bars(last_open), "D": bars(last_open)}
    return analyze_asset(ticker, frames, {}, now, {})[1] or "SIGNAL"


def test_every_asset_has_a_session():
    assert set(SESSION_GROUP) == set(ASSETS)


@pytest.mark.parametrize(
    ("ticker", "last_open", "now"),
    [
        ("DE30_EUR", utc(2026, 12, 23, 20, 45), utc(2026, 12, 24, 17, 12)),   # capture du 24/12
        ("DE30_EUR", utc(2026, 12, 23, 20, 45), utc(2026, 12, 28, 0, 10)),    # pont de Noël
        ("DE30_EUR", utc(2026, 7, 7, 19, 45), utc(2026, 7, 7, 23, 50)),       # nuit d'été
        ("DE30_EUR", utc(2026, 7, 7, 19, 45), utc(2026, 7, 8, 0, 25)),        # ouvre à 00:15 UTC l'été
        ("US30_USD", utc(2026, 12, 24, 18, 0), utc(2026, 12, 24, 20, 0)),     # clôture 13:15 NY
        ("XAU_USD", utc(2026, 12, 24, 18, 30), utc(2026, 12, 25, 9, 0)),
        ("EUR_USD", utc(2026, 12, 24, 21, 45), utc(2026, 12, 25, 12, 0)),
        ("NAS100_USD", utc(2026, 12, 22, 21, 45), utc(2026, 12, 22, 22, 50)),  # pause 17-18 h NY
        ("US30_USD", utc(2027, 1, 18, 17, 45), utc(2027, 1, 18, 21, 0)),      # MLK
        ("DE30_EUR", utc(2026, 12, 15, 20, 45), utc(2026, 12, 16, 0, 29)),    # pas encore de bougie possible
    ],
)
def test_known_closure_is_named_closed(ticker, last_open, now):
    assert reason_for(ticker, last_open, now).startswith("MARKET_CLOSED")


@pytest.mark.parametrize(
    ("ticker", "last_open", "now"),
    [
        ("DE30_EUR", utc(2026, 12, 22, 12, 0), utc(2026, 12, 22, 14, 0)),
        ("DE30_EUR", utc(2026, 12, 22, 15, 0), utc(2026, 12, 24, 12, 0)),     # panne avant le férié
        ("DE30_EUR", utc(2026, 7, 7, 19, 45), utc(2026, 7, 8, 1, 30)),        # rien après réouverture
        ("EUR_USD", utc(2026, 12, 22, 12, 0), utc(2026, 12, 22, 14, 0)),
        ("US30_USD", utc(2026, 12, 24, 15, 0), utc(2026, 12, 24, 17, 0)),     # panne avant 13:15 NY
        ("XAU_USD", utc(2026, 12, 23, 1, 0), utc(2026, 12, 23, 3, 0)),        # nuit = séance ouverte
        ("EUR_USD", utc(2027, 12, 23, 21, 45), utc(2027, 12, 24, 12, 0)),     # date non listée
        ("EUR_USD", utc(2026, 12, 11, 21, 45), utc(2026, 12, 13, 22, 30)),    # 30 min après réouverture
        ("US30_USD", utc(2026, 12, 15, 21, 45), utc(2026, 12, 15, 23, 30)),
        ("XAU_USD", utc(2026, 12, 15, 21, 45), utc(2026, 12, 15, 23, 15)),    # 15 min pile
        ("DE30_EUR", utc(2026, 12, 15, 20, 45), utc(2026, 12, 16, 0, 45)),
    ],
)
def test_outage_stays_stale(ticker, last_open, now):
    assert reason_for(ticker, last_open, now).startswith("STALE_DATA")


def test_open_minutes_matches_minute_by_minute_oracle():
    ny, berlin = pytz.timezone("America/New_York"), pytz.timezone("Europe/Berlin")
    xmas, new_year = date(2026, 12, 25), date(2027, 1, 1)
    closed = {"DE30_EUR": {date(2026, 12, 24), xmas, date(2026, 12, 31), new_year},
              "EUR_USD": {xmas, new_year}}

    def is_open(ticker: str, moment: datetime) -> bool:
        if ticker == "DE30_EUR":
            local = moment.astimezone(berlin)
            after_open = (moment.hour, moment.minute) >= (0, 15) and moment.date() == local.date()
            return (local.weekday() < 5 and local.date() not in closed[ticker]
                    and after_open and local.hour < 22)
        local = moment.astimezone(ny)
        session = local.date() + timedelta(days=1 if local.hour >= 17 else 0)
        return session.weekday() < 5 and session not in closed[ticker]

    rng = random.Random(7)
    for _ in range(60):
        ticker = rng.choice(["DE30_EUR", "EUR_USD"])
        start = utc(2026, 12, 18) + timedelta(minutes=rng.randrange(0, 12 * 1440))
        length = rng.randrange(1, 3 * 1440)
        expected = sum(is_open(ticker, start + timedelta(minutes=i)) for i in range(length))
        got = open_minutes_between(ticker, start, start + timedelta(minutes=length))
        assert got == expected, (ticker, start, length)


@pytest.mark.parametrize("first_bar", [utc(2026, 12, 14, 0, 15), utc(2026, 7, 6, 0, 15)])
def test_de30_weekly_open_found_winter_and_summer(first_bar):
    frame = bars(first_bar + timedelta(hours=10), 41)        # 1re bougie = first_bar
    now = first_bar + timedelta(hours=11)
    assert weekly_open(frame, now, "DE30_EUR") == 1.0
    assert weekly_open(frame, now, "EUR_USD") is None        # tolérance par défaut inchangée


def test_hma_flat_start_is_not_a_flip():
    state = hma_state(pd.Series([5.0, 5, 5, 5, 6, 7, 8]))
    assert state.direction == 1 and state.bars_since_flip is None
    assert hma_state(pd.Series([8.0, 7, 6, 7, 8])).bars_since_flip == 1


class _NoH1:
    """Toutes les bougies sont valides sauf le H1 de deux paires."""

    def fetch(self, instrument, granularity, count):
        if instrument in ("EUR_USD", "GBP_JPY") and granularity == "H1":
            return bars(utc(2026, 12, 15)).iloc[:0], "Aucune bougie complète"
        return bars(utc(2026, 12, 15, 13, 45)), None


def test_missing_strength_pairs_are_reported():
    out = run_scan(_NoH1(), FixedClock(utc(2026, 12, 15, 14, 5)), recovery_pause=0)
    assert out.strength_missing == ["EUR_USD", "GBP_JPY"]
    assert len(STRENGTH_PAIRS) == 28


def test_adx_kpi_ignores_expired():
    frame = pd.DataFrame(
        {"expired": [True, False], "grade": ["A", "A"], "is_bull": [True, True], "adx_strong": [3, 3]}
    )
    assert 'ADX 3/3</div><div class="kpi-v">1</div>' in kpi_html(frame)
