"""Tracked stop arm: the primary 25-wide Kalman spread, closed once SPX has
moved one candle ATR against the entry spot. ATR is the 14-bar average true
range of sealed regular-hours 5-minute candles, read at the entry."""

from datetime import datetime, timedelta, timezone
from typing import cast

import pytest

from tastytrade.analytics.engines.models import TradeSignal
from tastytrade.messaging.models.events import CandleEvent

from research.tt156_zero_dte_butterfly import report
from research.tt156_zero_dte_butterfly.config import VariantConfig, default_variants
from research.tt156_zero_dte_butterfly.signals import SealedBarSignalEngine
from research.tt156_zero_dte_butterfly.simulator import ButterflySimulator

SYM5 = "SPX{=5m}"
OPEN_BELL = datetime(2026, 12, 1, 14, 30, tzinfo=timezone.utc)  # 09:30 ET
TS = datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc)  # 11:00 ET


def bar(start: datetime, high: float, low: float, close: float) -> CandleEvent:
    return CandleEvent(eventSymbol=SYM5, time=start, high=high, low=low, close=close)


def session_bars(count: int, spread: float = 4.0) -> list[CandleEvent]:
    """Regular-hours bars from the bell, each ``spread`` points high to low,
    closing mid-range at a constant level so no bar gaps from the last."""
    return [
        bar(
            OPEN_BELL + timedelta(minutes=5 * i),
            7000.0 + spread / 2,
            7000.0 - spread / 2,
            7000.0,
        )
        for i in range(count)
    ]


class TestCandleAtr:
    def test_empty_until_fourteen_regular_hours_bars(self) -> None:
        eng = SealedBarSignalEngine()
        for event in session_bars(13):
            eng.ingest_sealed(event, emit=False)
        assert eng.candle_atr() is None
        eng.ingest_sealed(session_bars(14)[-1], emit=False)
        assert eng.candle_atr() == pytest.approx(4.0)

    def test_true_range_reaches_back_to_the_prior_close(self) -> None:
        eng = SealedBarSignalEngine()
        for event in session_bars(14):
            eng.ingest_sealed(event, emit=False)
        # Gaps up from the 7000 close: the bar itself spans 2 points, but its
        # true range runs from the prior close to its high.
        gap = bar(OPEN_BELL + timedelta(minutes=70), 7012.0, 7010.0, 7011.0)
        eng.ingest_sealed(gap, emit=False)
        assert eng.candle_atr() == pytest.approx((13 * 4.0 + 12.0) / 14)

    def test_first_bar_of_a_session_ignores_the_overnight_gap(self) -> None:
        eng = SealedBarSignalEngine()
        for event in session_bars(14):
            eng.ingest_sealed(event, emit=False)
        next_bell = OPEN_BELL + timedelta(days=1)
        eng.ingest_sealed(bar(next_bell, 7103.0, 7100.0, 7101.0), emit=False)
        assert eng.candle_atr() == pytest.approx((13 * 4.0 + 3.0) / 14)

    def test_after_hours_bars_are_left_out(self) -> None:
        eng = SealedBarSignalEngine()
        for event in session_bars(14):
            eng.ingest_sealed(event, emit=False)
        evening = OPEN_BELL + timedelta(hours=8)  # 17:30 ET
        eng.ingest_sealed(bar(evening, 7050.0, 6950.0, 7000.0), emit=False)
        assert eng.candle_atr() == pytest.approx(4.0)

    def test_a_bar_presented_twice_counts_once(self) -> None:
        eng = SealedBarSignalEngine()
        bars = session_bars(13)
        for event in bars:
            eng.ingest_sealed(event, emit=False)
        eng.ingest_sealed(bars[-1], emit=False)
        assert eng.candle_atr() is None


class KalmanOpen:
    eventSymbol = SYM5
    signal_type = "OPEN"
    direction = "BEARISH"
    trigger = "kalman_flip"
    engine = "kalman"


class KalmanOpenBullish(KalmanOpen):
    direction = "BULLISH"


def stop_variant() -> VariantConfig:
    return VariantConfig(
        name="w25_5m_m0_kal_atr1",
        width=25.0,
        signal_interval="5m",
        completion_margin=0.0,
        signal_source="kalman",
        adverse_stop_atr=1.0,
    )


def primary_variant() -> VariantConfig:
    return VariantConfig(
        name="w25_5m_m0_kal",
        width=25.0,
        signal_interval="5m",
        completion_margin=0.0,
        signal_source="kalman",
    )


def quotes_at(spot: float, base: float = 4.0) -> dict:
    """Synthetic chain: entry verticals collect a small credit and the two
    sides together never reach the width, so no butterfly forms by itself."""
    q = {}
    start = (int(spot) - 200) // 5 * 5
    for k in range(start, start + 405, 5):
        extrinsic = max(0.5, base - 0.02 * abs(k - spot))
        for cp in ("C", "P"):
            intrinsic = max(spot - k, 0.0) if cp == "C" else max(k - spot, 0.0)
            mid_val = intrinsic + extrinsic
            q[(float(k), cp)] = {"bid": mid_val - 0.2, "ask": mid_val + 0.2}
    return q


def entered(
    variant: VariantConfig, signal: object, atr: float | None
) -> ButterflySimulator:
    sim = ButterflySimulator([variant])
    signals = cast("list[TradeSignal]", [signal])
    sim.on_snapshot(TS, 7700.0, quotes_at(7700.0), signals, candle_atr=atr)
    return sim


class TestStopArm:
    def test_default_grid_tracks_the_stop_beside_the_primary(self) -> None:
        by_name = {v.name: v for v in default_variants()}
        arm, primary = by_name["w25_5m_m0_kal_atr1"], by_name["w25_5m_m0_kal"]
        assert arm.adverse_stop_atr == 1.0
        assert primary.adverse_stop_atr is None
        assert (arm.width, arm.signal_source, arm.entry_timing) == (
            primary.width,
            primary.signal_source,
            primary.entry_timing,
        )

    def test_entry_records_the_atr(self) -> None:
        sim = entered(stop_variant(), KalmanOpen(), 8.0)
        assert sim.structures[0].entry_atr == 8.0

    def test_open_until_a_full_atr_against(self) -> None:
        sim = entered(stop_variant(), KalmanOpen(), 8.0)
        sim.on_snapshot(TS, 7707.9, quotes_at(7707.9), [], candle_atr=8.0)
        assert sim.structures[0].status == "OPEN"

    def test_closes_at_one_atr_against_a_call_spread(self) -> None:
        sim = entered(stop_variant(), KalmanOpen(), 8.0)
        s = sim.structures[0]
        sim.on_snapshot(TS, 7708.0, quotes_at(7708.0), [], candle_atr=8.0)
        assert (s.status, s.close_reason) == ("CLOSED", "atr_stop")
        assert s.pnl_points == pytest.approx(s.entry_credit - (s.close_cost or 0.0))
        assert (s.pnl_points or 0.0) < 0

    def test_closes_at_one_atr_against_a_put_spread(self) -> None:
        sim = entered(stop_variant(), KalmanOpenBullish(), 8.0)
        s = sim.structures[0]
        sim.on_snapshot(TS, 7708.0, quotes_at(7708.0), [], candle_atr=8.0)
        assert s.status == "OPEN"  # a rally is in a put spread's favour
        sim.on_snapshot(TS, 7692.0, quotes_at(7692.0), [], candle_atr=8.0)
        assert (s.status, s.close_reason) == ("CLOSED", "atr_stop")

    def test_distance_is_fixed_at_entry(self) -> None:
        sim = entered(stop_variant(), KalmanOpen(), 8.0)
        # ATR has since shrunk; the stop still sits 8 points from the entry.
        sim.on_snapshot(TS, 7705.0, quotes_at(7705.0), [], candle_atr=3.0)
        assert sim.structures[0].status == "OPEN"

    def test_primary_arm_has_no_stop(self) -> None:
        sim = entered(primary_variant(), KalmanOpen(), 8.0)
        sim.on_snapshot(TS, 7715.0, quotes_at(7715.0), [], candle_atr=8.0)
        assert sim.structures[0].status == "OPEN"

    def test_no_entry_when_the_atr_is_unknown(self) -> None:
        sim = entered(stop_variant(), KalmanOpen(), None)
        assert sim.structures == []
        assert sim.skipped_entries == 1

    def test_primary_arm_enters_without_an_atr(self) -> None:
        sim = entered(primary_variant(), KalmanOpen(), None)
        assert len(sim.structures) == 1

    def test_waits_for_usable_quotes_before_closing(self) -> None:
        sim = entered(stop_variant(), KalmanOpen(), 8.0)
        s = sim.structures[0]
        sim.on_snapshot(TS, 7710.0, {}, [], candle_atr=8.0)
        assert s.status == "OPEN"
        sim.on_snapshot(TS, 7710.0, quotes_at(7710.0), [], candle_atr=8.0)
        assert (s.status, s.close_reason) == ("CLOSED", "atr_stop")

    def test_a_completed_butterfly_is_never_stopped(self) -> None:
        sim = entered(stop_variant(), KalmanOpen(), 8.0)
        s = sim.structures[0]
        # A counter side rich enough to complete on this snapshot, with spot
        # already past the stop: completion is checked first and kept.
        rich = quotes_at(7708.0)
        rich[(s.short_strike, "P")] = {"bid": 39.8, "ask": 40.2}
        sim.on_snapshot(TS, 7708.0, rich, [], candle_atr=8.0)
        assert s.status == "COMPLETED"
        sim.on_snapshot(TS, 7720.0, quotes_at(7720.0), [], candle_atr=8.0)
        assert s.status == "COMPLETED"


def ledger_row(pnl: float, reason: str) -> dict:
    return {
        "variant": "w25_5m_m0_kal_atr1",
        "direction": "BEARISH",
        "short_strike": 7700.0,
        "width": 25.0,
        "opened_at": "2026-12-01T11:00:00",
        "outcome": "closed",
        "pnl_points": pnl,
        "close_reason": reason,
        "entry_legs": [{}, {}],
        "completion_legs": [],
    }


def test_report_shows_the_arm_and_its_stop_count() -> None:
    rows = [ledger_row(-2.5, "atr_stop"), ledger_row(1.0, "signal_kalman")]
    lines = report.off_strategy_lines(rows, 7700.0)
    line = next(text for text in lines if "1 ATR stop" in text)
    assert report.usd(report.cell_all_in(rows, 7700.0)) in line
    assert "1 of 2 trades stopped" in line
