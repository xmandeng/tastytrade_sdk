"""Run configuration for the TT-156 research day."""

from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

# US equity market full-closure holidays (NYSE/Nasdaq). The weekday OS cron
# fires Mon-Fri and can't see holidays, so the collector self-skips these.
# Extend as the calendar rolls forward.
MARKET_HOLIDAYS = frozenset(
    {
        date(2026, 6, 19),  # Juneteenth
        date(2026, 7, 3),  # Independence Day observed (Jul 4 is a Saturday)
        date(2026, 9, 7),  # Labor Day
        date(2026, 11, 26),  # Thanksgiving
        date(2026, 12, 25),  # Christmas
    }
)


def is_trading_day(day: date) -> bool:
    """True if the market is open: a weekday that is not a full-closure holiday."""
    return day.weekday() < 5 and day not in MARKET_HOLIDAYS


SYMBOL = "SPX"
OPTION_ROOT = "SPXW"
STRIKE_STEP = 5.0
CONTRACT_MULTIPLIER = 100

SESSION_START = time(9, 28)
MARKET_OPEN = time(9, 30)
LAST_ENTRY = time(14, 30)
# Hull-only forward-test entry window (Basics v2, 2026-08-27): the first
# half hour is churn (user rule predating this harness, re-confirmed on the
# 50-session clean replay) and afternoon entries lack time to complete the
# fly — 13:00+ entries were net losers (-$2,282/75 trades in the clean
# replay; user cut them 2026-08-27).
HULL_ENTRY_START = time(10, 0)
HULL_ENTRY_END = time(13, 0)
FORCED_CLOSE = time(15, 45)
LAST_COMPLETION = time(15, 55)
MARKET_CLOSE = time(16, 0)
SESSION_END = time(16, 15)

# Half-width credit strike rule: the entry vertical must collect MORE than
# width/2 at mid, selling the shallowest ITM strike that clears it (the ATM
# strike qualifies if it clears on its own). Search depth is capped well above
# anything observed — the 36-session retro replay never needed more than 7
# steps (35 pts) to find a qualifying strike.
HALFWIDTH_MAX_STEPS = 30

# Flip-ETA gate thresholds (sealed 5m bars until the MACD histogram crosses
# zero). Fixed by the 2026-08 research finding (TT-156 comment 15851): entries
# fired while the 5m MACD opposes the direction but is within NEAR bars of
# flipping were the only profitable subset, in-sample and in the 16-month
# candle replay. Deliberately constants, not tunables.
GATE_ETA_IMMINENT = 3.0
GATE_ETA_NEAR = 10.0

# Kalman tangent arm (user-approved 2026-08-28): constant-velocity Kalman on
# sealed 5m closes as a faster tangent than the hull. Calibrated on the
# 53-session resim: a flat ridge of q/r settings 0.015-0.05 beat the hull
# 2-3x with the hull's own flip set timed better; 0.025 was the best measured
# point and the consensus of curve fits across arms. Frozen calibration.
KALMAN_Q_OVER_R = 0.025
# Sessions of sealed bars the kalman and hull filters replay before going
# live. The chart's kalman pane seeds from the same window so it shows the
# state the engine actually trades on.
KALMAN_WARMUP_DAYS = 3

# First-entry filter (calibrated 2026-08-27 on 200 5m-family trades): only the
# first 5m-strategy cluster in any rolling window is "on-strategy"; re-entries
# within the window lost at every width. Frozen calibration, not a tunable.
FIRST_ENTRY_WINDOW_MIN = 90


@dataclass(frozen=True)
class VariantConfig:
    """One paper-trading strategy variant.

    direction of entry comes from the signal; the variant fixes structure
    geometry and the completion threshold.
    """

    name: str
    width: float
    signal_interval: str  # dxlink interval suffix: "m" or "5m"
    completion_margin: float  # extra credit (points) required beyond width
    strike_rule: str = "atm"  # "atm" | "halfwidth" (entry credit > width/2)
    gate_enforced: bool = False  # only enter imminent/near flip-ETA clusters
    # Early-fly conversion (user idea, validated 2026-08-27): when the entry
    # vertical's adverse excursion reaches this many points, buy the counter
    # side NOW — locking a bounded deficit (total credit − width) but keeping
    # the tent. The alternative to a stop that historically added instead of
    # subtracting (+$736/50 sessions vs every stop level losing).
    early_fly_adverse_pts: float | None = None
    # Which signal family drives this variant: "hull" (sealed-bar hull color
    # flips) or "kalman" (Kalman velocity sign flips). The simulator routes
    # signals by this tag so the arms stay disjoint — except exits on kalman
    # arms, which also honor hull flips (either-exit kill-switch backstop).
    signal_source: str = "hull"
    # Fill-persistence overlay (execution-sensitivity tracking, 2026-08-29):
    # the completion threshold must hold for this many consecutive snapshots
    # before the fly counts as filled. 1 = every mid touch fills (baseline);
    # the 16/38 single-snapshot freebies are the contested population. Does
    # not gate early-fly conversions (market-order decisions, not resting
    # limits).
    fill_persistence: int = 1
    # When the kalman entry fires: "sealed" = on the sealed velocity flip
    # (production); "provisional" = at the first intra-bar crossing of the
    # provisional velocity, with the false-start regime until the seal
    # confirms (tracked arm, 2026-09-11).
    entry_timing: str = "sealed"
    # Stop on the open spread, as a multiple of the candle ATR read at entry
    # (14-bar average true range of sealed regular-hours 5m bars): the spread
    # is bought back at the first snapshot where spot sits this far against
    # the entry spot. None = no stop. Tracked arm approved 2026-12-02: on the 108
    # recorded sessions a 1.0 stop took the primary from $18,974 to $22,527,
    # and anything tighter than about 0.5 lost by cutting off butterflies.
    adverse_stop_atr: float | None = None

    @property
    def signal_symbol(self) -> str:
        return f"{SYMBOL}{{={self.signal_interval}}}"


def default_variants() -> list[VariantConfig]:
    """The forward-test grid (Basics v2, 2026-08-27): hull-only 5m signals,
    25-wide primary + 50-wide tracked. The old 30-variant MACD/gate/half-width
    grid was retired with the clean-slate directive — those arms were
    calibrated against the lagged feed (TT-157) and are void."""
    return [
        VariantConfig(
            name="w25_5m_m0",
            width=25.0,
            signal_interval="5m",
            completion_margin=0.0,
        ),
        # Tracked arm (user-approved 2026-08-27): +1 pt minimum extra credit
        # before locking the fly — the E1 refinement hump; earns forward
        # evidence alongside m0 before it can touch the primary rule.
        VariantConfig(
            name="w25_5m_m1",
            width=25.0,
            signal_interval="5m",
            completion_margin=1.0,
        ),
        VariantConfig(
            name="w50_5m_m0",
            width=50.0,
            signal_interval="5m",
            completion_margin=0.0,
        ),
        # Tracked arm (user-approved 2026-08-27): early-fly conversion at
        # 5 pts adverse — "flies leave hope on the table".
        VariantConfig(
            name="w25_5m_m0_ef5",
            width=25.0,
            signal_interval="5m",
            completion_margin=0.0,
            early_fly_adverse_pts=5.0,
        ),
        # PRIMARY arms (user directive 2026-08-28): Kalman-velocity tangent at
        # q/r=KALMAN_Q_OVER_R — the hull lags it at every turn (53-session
        # resim: flat ridge of settings beat the hull 2-3x with the same flip
        # set timed better). History restated under this rule; the hull arms
        # above stay in the grid as the lagging control.
        VariantConfig(
            name="w25_5m_m0_kal",
            width=25.0,
            signal_interval="5m",
            completion_margin=0.0,
            signal_source="kalman",
        ),
        VariantConfig(
            name="w25_5m_m0_kal_ef5",
            width=25.0,
            signal_interval="5m",
            completion_margin=0.0,
            early_fly_adverse_pts=5.0,
            signal_source="kalman",
        ),
        VariantConfig(
            name="w50_5m_m0_kal",
            width=50.0,
            signal_interval="5m",
            completion_margin=0.0,
            signal_source="kalman",
        ),
        # Tracked fill-persistence overlays (user-approved 2026-08-29):
        # identical trades to the primary, but a completion only fills after
        # the freebie survives 2 resp. 4 consecutive 15s snapshots. Brackets
        # the tradable edge until real one-lot fills settle it — the 53-session
        # resim put the band at $17.1k (30s) / $16.2k (60s) vs $21.3k baseline.
        VariantConfig(
            name="w25_5m_m0_kal_p2",
            width=25.0,
            signal_interval="5m",
            completion_margin=0.0,
            signal_source="kalman",
            fill_persistence=2,
        ),
        VariantConfig(
            name="w25_5m_m0_kal_p4",
            width=25.0,
            signal_interval="5m",
            completion_margin=0.0,
            signal_source="kalman",
            fill_persistence=4,
        ),
        # Tracked provisional-entry arms: enter at the first intra-bar
        # crossing of the provisional velocity instead of the seal, manage a
        # non-confirming bar out by scratch / 30-minute clock / -1x credit
        # stop / long-strike breach, then trade as production once the seal
        # confirms. Same widths as the primary arms.
        VariantConfig(
            name="w25_5m_m0_kal_prov",
            width=25.0,
            signal_interval="5m",
            completion_margin=0.0,
            signal_source="kalman",
            entry_timing="provisional",
        ),
        VariantConfig(
            name="w50_5m_m0_kal_prov",
            width=50.0,
            signal_interval="5m",
            completion_margin=0.0,
            signal_source="kalman",
            entry_timing="provisional",
        ),
        # Tracked stop arm: the primary 25-wide Kalman spread, bought back
        # once spot is one candle ATR against the entry. Scored beside the
        # primary every session; the primary rule itself has no stop.
        VariantConfig(
            name="w25_5m_m0_kal_atr1",
            width=25.0,
            signal_interval="5m",
            completion_margin=0.0,
            signal_source="kalman",
            adverse_stop_atr=1.0,
        ),
    ]


@dataclass
class RunConfig:
    """Collector run parameters."""

    data_dir: Path
    cadence_seconds: float = 15.0
    strike_window: float = 160.0  # points either side of spot
    recenter_buffer: float = (
        40.0  # re-resolve chain when spot drifts this close to edge
    )
    warmup_days: int = KALMAN_WARMUP_DAYS
    variants: list[VariantConfig] = field(default_factory=default_variants)
    # Only act on closed Hull/MACD candles: buffer the forming bar from the
    # live feed and forward it to the engine only once a newer bar arrives, so
    # no trade is taken before a full candle establishes the signal. Eliminates
    # the intra-candle whipsaws (TT-156 days 1-3 churn analysis).
    confirm_on_close: bool = True
    max_cycles: int | None = None  # test mode: stop after N cycles
    ignore_session_times: bool = False  # test mode: run regardless of clock
