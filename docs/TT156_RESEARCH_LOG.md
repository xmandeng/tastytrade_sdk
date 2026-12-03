# TT-156 Research Log — 0DTE SPX Butterfly

Living document. The **Current strategy** section always reflects the rule the
collector runs today; the **Findings log** is append-only, newest first. Update
both whenever the rule changes, and record the evidence that forced the change.

Data home: `research_data/TT-156/` (per-day `events.jsonl` ledger,
`SCOREBOARD.md` running totals). Ticket: TT-156.

## Current strategy (as of 2026-08-28)

- **Signal (primary):** constant-velocity Kalman filter on sealed 5m SPX
  closes, q/r = 0.025 (`KALMAN_Q_OVER_R`). The velocity sign is the tangent;
  a sign flip on a sealed bar is the signal. No intra-candle action
  (`confirm_on_close`).
- **Entries:** on a kalman flip inside 10:00–13:00 ET, sell the ATM vertical
  in the flip direction (bull put spread on up-flip, bear call spread on
  down-flip). First 30 min is churn; 13:00+ entries lack time to complete.
- **Exits (either-flip):** close an incomplete vertical on the FIRST flip from
  *either* family — kalman or hull. The hull flip is a deliberate kill-switch
  backstop for errant/wrong-direction spreads. No stop-loss on the primary
  arms: the flip exit is the stop. A stop at one candle ATR against the
  entry is tracked beside the primary (approved 2026-12-02; see the tracked
  stop arm below and the 2026-12-02 finding).
- **Completion:** when total credit ≥ width, buy the counter vertical —
  lossless iron fly; hold tents to settlement. Forced close of
  incomplete verticals at 15:45.
- **Settlement price (since 2026-09-04, source corrected 2026-09-08):**
  the official SPX close. Live, at 16:15 ET, the collector reads the SPX
  daily candle from the Redis latest-event hash (the feed's own value,
  final by ~16:05); for history and restatement the same candle is read
  from InfluxDB, where it lands only when the next session's bar begins.
  Never a snapshot spot: the index keeps updating for ~4 minutes after
  16:00. If the candle is missing or dated on another day the day stays
  unsettled; there is no approximation. The whole ledger was restated
  once on 2026-09-04 (see findings).
- **Primary arms:** `w25_5m_m0_kal` (25-wide), `w50_5m_m0_kal` (50-wide),
  `w25_5m_m0_kal_ef5` (early-fly: at 5 pts adverse, buy the counter side now —
  bounded deficit, tent kept). These drive the charts, strategy table, and
  running totals.
- **Tracked controls:** the hull arms (`w25_5m_m0`, `w25_5m_m1`,
  `w25_5m_m0_ef5`, `w50_5m_m0`) stay in the grid as the lagging control.
- **Tracked provisional-entry arms (since 2026-09-11, TT-188):**
  `w25_5m_m0_kal_prov`, `w50_5m_m0_kal_prov` enter at the first intra-bar
  crossing of the provisional velocity instead of the seal; until the seal
  confirms, a −1× credit stop and long-strike breach are armed, and a bar
  that seals without flipping exposes a false start that leaves at the
  first scratch or 30 minutes after that seal. Confirmed launches trade
  under production rules. See the 2026-09-10 finding.
- **Tracked stop arm (approved 2026-12-02, TT-200):** `w25_5m_m0_kal_atr1`
  is the primary 25-wide arm with one extra exit: the open spread is bought
  back at the first 15-second snapshot where spot sits one candle ATR
  against the entry spot (reason `atr_stop`). The ATR is the 14-bar average
  true range of sealed regular-hours 5m bars, read at the entry and fixed
  for the life of the spread. Completion is checked first, so a butterfly is
  never stopped. Same entries, same flip exits, same completion as the
  primary. See the 2026-12-02 finding.
- **End-of-day fly — mandatory every session (decision 2026-09-03; arms
  added 2026-08-31):** a defined-debit long ATM 25-wide butterfly bought in
  the 14:00 ET window, held to settlement — long the afternoon pin, max
  loss = the debit. `pinfly25_all` is the primary and drives the chart
  card's EOD line. `pinfly25_notent` (only when no kalman tent exists yet)
  and `pinfly25_notent_mid` (no-tent + spot in the middle half of the
  day's range) stay in the grid as tracked alternatives. Evidence and the
  falsified short-premium alternatives:
  [TT156_CONDOR_OVERLAY_STUDY.md](TT156_CONDOR_OVERLAY_STUDY.md).
- **Cost model (all-in):** mid fills − 0.10 slippage buffer per spread order
  (user fills 0DTE at ~0.05; 0.10 guarantees the fill) − real fees measured
  on live 2026-08-26 fills ($3.44 per opening spread, $1.44 per closing
  spread — commission is charged on opens only; the CBOE index fee is the
  dominant component) − $5 per ITM leg at settlement.
- **MACD:** not a control anywhere. Post-hoc report label only
  (agree/converge/diverge at entry).

## Targets & protections (as of 2026-08-29)

Measured performance profile of the kal early-fly arm (`w25_5m_m0_kal_ef5`,
the full 54-session restated ledger, canonical all-in cost model). This is
the yardstick the live forward test is judged against.

| Metric | Value |
|---|---|
| Total all-in P&L | $24,773 / 202 cycles |
| Cycle win rate | 43.1% (87/202) |
| Day win rate | 62% (31 up / 19 down, 50 traded days) |
| Avg winner / avg loser | $533 / −$188 (2.83 : 1) |
| Median winner / loser | $328 / −$165 |
| Largest win / largest loss | $2,452 / **−$612** |
| Profit factor | 2.15 (gross $46,370 / −$21,597) |
| Daily mean / stdev | $459 / $1,055 |
| Sharpe (annualized, daily) | 6.9 |
| Sortino (annualized, daily) | 29.1 |
| Max drawdown | −$1,460 on $24,773 cumulative |

**Margin expectations (planning):** the day's peak concurrent buying-power
reduction, from the same 50 traded days (open verticals hold width − credit;
completed lossless flies hold $0; early-fly deficits hold the bounded
deficit to settlement). Now a per-day scoreboard column (HW margin).

| Arm | Median | p90 | Max |
|---|---|---|---|
| kal 25-wide | $1,851 | $2,023 | $2,078 |
| kal 25-wide early-fly | $1,860 | $2,078 | $3,158 |
| kal 50-wide | $4,174 | $4,502 | $4,538 |

Rule of thumb: a one-lot 25-wide needs ~$2k of buying power ($3.2k worst
observed when a deficit fly overlapped a fresh vertical); a 50-wide needs
~$4.5k. Return on peak capital is extreme because the capital is only at
risk until the fly locks.

**The structural loss cap is the essential feature.** The worst cycle in 54
sessions lost $610 and the deepest equity drawdown was $1,449 — on a strategy
that made $24.8k — with **no stop-loss anywhere**. The cap is built from
three layers of the structure itself, not from a risk rule bolted on top:

1. **Defined-risk vertical:** max theoretical loss is width − credit,
   ~$1,500–1,700 on a 25-wide, before any exit fires.
2. **Either-flip exit:** the position closes on the first kalman *or* hull
   flip against it, cutting errant spreads long before max loss — realized
   losses cluster at $150–250, a fraction of the theoretical cap.
3. **Early-fly conversion (5 pts adverse):** converts a losing vertical into
   a bounded-deficit fly, capping the cycle while keeping the tent alive.

This is why Sortino (29) dwarfs Sharpe (6.9): the volatility is almost
entirely upside. Losses are small, frequent, and bounded; the P&L lives in
the right tail (in-tent settlements: 42 cycles, +$28.8k; the 160 flip-exited
cycles net −$4.0k combined — the cost of holding lottery tickets).

**Where the win rate lives:** 44% per cycle is the *expected* shape — the
strategy scratches often (152 kalman-flip closes net −$6.3k, hull backstop
+$2.4k) and is paid by tents at 2.73:1. Judge the forward test on profit
factor and the loss cap holding, not on cycle win rate.

**Targets, execution-adjusted:** mid-fill resim overstates fillable edge
(see 2026-08-29 execution-sensitivity finding). Planning band for the
25-wide family is the persistence-haircut range, ~76–100% of the numbers
above; the fill-persistence arms (`_p2`/`_p4`) accumulate the live bound.

**Protections that must hold live (violations are red flags, not noise):**
- No single cycle loses more than ~$700 (worst observed −$610).
- Drawdown materially past ~$1.5k means the regime, not the luck, changed —
  stop and re-characterize before continuing.
- No stop-loss gets added, ever: four independent falsifications (stops,
  defer-to-fade, bank-on-fade, credit-trailing) all subtract. The flip exit
  and the early-fly conversion *are* the stop.

## Findings log

### 2026-12-02 — A stop at one candle ATR against the entry adds a little on the recorded sessions; tighter stops cut off butterflies; a tracked arm goes live (TT-200)

**Question.** Close the open spread once SPX has moved a set multiple of
the 5-minute candle ATR against the entry: does that filter the losers?
ATR is the 14-bar average true range of sealed regular-hours 5m bars at
the entry signal (median 7.6 points over the period). Judged on the
recorded sessions only (real 15-second option quotes), June 11 to
December 2, 2026, one contract, all costs in. The half session on
November 27 is left out.

**Result, by stop distance.** Research replay of the 25-wide Kalman spread
(kalman flips in and out, no hull backstop), 108 sessions, 450 trades. Each
row adds up: the no-stop P&L plus the two change columns.

| Stop distance | Change on spreads that closed at a gain or loss | Butterflies stopped out (of 75) | Change on butterflies | P&L |
|---|---|---|---|---|
| No stop | $0 | 0 | $0 | $18,974 |
| 0.1 ATR | $22,670 | 48 | -$40,038 | $1,605 |
| 0.3 ATR | $16,203 | 33 | -$30,208 | $4,968 |
| 0.5 ATR | $13,687 | 20 | -$14,251 | $18,410 |
| 0.7 ATR | $9,025 | 10 | -$5,255 | $22,743 |
| 1.0 ATR | $4,150 | 3 | -$597 | $22,527 |
| 1.5 ATR | $1,892 | 1 | -$378 | $20,488 |
| 2.0 ATR | $610 | 0 | $0 | $19,584 |

- **The stop does find the losers.** At 1 ATR, 152 of the 162 stopped
  trades would have closed at a loss anyway. Losing trades reach a median
  1.09 ATR against at their worst point; butterflies and gains 0.27 to 0.33.
- **It saves little on each.** At 1 ATR the spread is already down about
  $266 and holding to the flip exit costs about $22 more.
- **Tight stops work on ordinary spreads and fail on butterflies.** On
  spreads that never become butterflies, the tighter the stop the more it
  adds. Butterflies dip before they run (one in ten goes past 0.8 ATR
  against first), so anything tighter than about 0.5 ATR removes more
  butterfly dollars than it saves.
- **0.6 to 1.0 ATR is one flat zone** ($19,379 to $22,745); the wobble
  inside it is a handful of butterflies. Waiting for a 5m bar to close
  beyond the stop instead of acting on the 15-second touch did no better
  ($15,929 to $20,114 from 0.5 to 2 ATR).
- **How sure.** The 1 ATR gain is $3,553 with a 95% session-bootstrap range
  of about $0 to $7,000. It is better in 5 of 7 months and September
  carries the largest part. Measuring ATR over 7 bars instead of 14 gives
  $18,671, below no stop. Choosing the distance from earlier sessions only
  gave $9,229 against $9,563 with no stop. The stop does not turn a losing
  month into a winning one: butterflies still decide the month.

**The same arm through the package engine and simulator** (production
rules, so the hull backstop exit is in; 109 sessions, 447 trades):

| Arm | P&L | June 11 to August 28 | August 31 to December 2 | Deepest drawdown |
|---|---|---|---|---|
| `w25_5m_m0_kal` (primary) | $22,382 | $18,312 | $4,070 | -$9,630 |
| `w25_5m_m0_kal_atr1` (1 ATR stop) | $25,401 | $18,446 | $6,954 | -$7,111 |

145 trades stopped; under the primary rule 136 of them closed at a loss or
scratch, 6 at a gain, and 3 became butterflies that settled for about
nothing. Entries are identical on all 109 sessions. Better on 50 sessions,
worse on 29, unchanged on 30.

**Also checked and left out** (same sessions): skipping the last session of
each month moves no-stop $18,974 to $20,520 and adds only $347 once the
stop is on; capping signals per session gives up profit (first 3 only
$14,442); cutting month-end sessions off after 3 signals is worse (-$3,332
against -$1,548) because two of the six month-end butterflies came on the
4th signal. None of these is layered on.

**Older history is not the rubric.** On twelve years of price-only history
the stop does not help, but the user's standard is the regime we have
recorded data for (2026-12-02: "Nothing stays true that long"). The arm is
scored on new sessions from here.

**Decision.** Primary rule unchanged. `w25_5m_m0_kal_atr1` is tracked
beside it from the first session after merge; the daily report carries it as one
line with its stop count. Research rigs and outputs:
`research_data/TT-156/strategy_review_20261123/atr_stop_20261202/`.

### 2026-09-15 — The hull either-exit challenged, removed, and reinstated on P&L; clipping winners is where it earns its keep (TT-194)

**Trigger.** 2026-09-14 trade 3: the 25-wide leg completed into a lossless
fly at 11:42 and rode to settlement; the 50-wide sibling (credit 8.68,
+7.43 in hand, spot ~35 pts above the strike, kalman still up) was closed
at 12:35 by a hull flip. The user challenged the hull exit as never
intended, it was removed and the ledger restated (PR #208, closed unmerged);
the numbers reversed the decision the same evening. Rule unchanged: a
kalman-arm vertical closes on the first flip of either family.

**What removing it cost (28 hull-closed verticals, 14 sessions).** Left to
the later kalman flip, 19 of 26 paid less, average −0.5 pt: 25-wide −6.2,
50-wide −8.3 over 61 sessions. None reached a tent; the kalman flipped
against every one before the close.

**Three rules replayed (`research_data/TT-156/hull_backstop_scope_20260914.py`,
61 sessions, rules applied by wrapping the simulator's close path):**

| Arm | Every hull flip (production) | Losers only | Kalman only |
|---|---|---|---|
| 25-wide | +156.3 (135.0 / 21.4) | +153.2 (134.7 / 18.5) | +149.5 (134.3 / 15.3) |
| 50-wide | +129.5 (105.6 / 23.9) | +125.3 (103.7 / 21.6) | +120.5 (103.4 / 17.2) |
| 25-wide early | +144.2 (108.0 / 36.2) | +142.4 (108.1 / 34.3) | +138.3 (107.7 / 30.6) |
| 50-wide early | +69.3 (41.8 / 27.5) | +65.5 (40.0 / 25.5) | +60.8 (39.7 / 21.1) |

All-in points, first / second half in brackets; entries and tents identical
across rules. "Losers only" closes on a hull flip only when the buyback
exceeds the entry credit.

| Hull exits under production | Count | Points |
|---|---|---|
| 25-wide, winners at the flip | 8 | +33.7 |
| 25-wide, losers or flat | 4 | −3.5 |
| 50-wide, winners at the flip | 13 | +82.4 |
| 50-wide, losers or flat | 4 | −4.9 |

**Reading.** Production > losers-only > kalman-only on every arm and in
both halves. The hull's value is in clipping winners before the kalman
flip gives a little back; a losers-only version keeps three exits per arm
and forfeits most of it. Settled by P&L twice (2026-08-28, today); the
cost is the occasional clipped winner such as trade 3.

**Ledger.** Restated twice in place, no backup (user directive), and back
on the either-exit rule: 25-wide +156.3, 50-wide +129.5, early arms −1.5 /
−7.5. Side effect: three sessions with no hull exit (06-25, 08-31, 09-02)
now carry the engine's clean replay rather than their as-lived rows
(25-wide +23.8 → +9.9, −6.6 → −14.3, −4.1 → −10.7), and the live-only
09-01 13:05 entry is not reproduced. The ledger is exactly what the
current engine and simulator produce on the recorded snapshots.

### 2026-09-10 — Entry at the intra-bar crossing: the head start is real, the exit has no timing edge, and a tracked arm goes live (TT-188)

**Question.** The user's observation that the sealed 5m Kalman "sticks to a
regime": could the entry come at the moment the velocity crosses inside the
forming bar instead of at the seal, and what happens to the trades that
turn out to be false starts?

**Provisional velocity.** One Kalman predict+update on a copy of the sealed
state with the current spot (the sealed state is untouched). Velocity gain
k1 = 0.119, so a crossing is a forming close ~8 pts past the filter's
prediction. Rigs: `research_data/TT-156/provisional_flip_sweep_20260910.py`
and companions (all dated 20260910/20260911, mids, no friction unless stated).

**What the crossing is worth (360 crossings, 59 sessions).** Toggle parity
decides the seal: an odd number of intra-bar toggles confirms 94–100 %, an
even number reverts. Flicker lives in bars entering with sealed |v| < 0.25.
Of the 360 first crossings, 234 confirmed (launches) and 126 did not (false
starts). The two populations are indistinguishable at the crossing. The head
start over the seal scales with the flip bar's size, 0.6 to 2.8 pts by
quartile; per launch it costs ~0.54 false starts.

**False-start handling (settled).** A false start reaches scratch 94 % of the
time after the seal that exposed it, median 5 min; the 8 that never do are
the max-loss tail. Regime: out at the first scratch after the exposing seal,
else a 30-minute clock, with a −1× credit stop and long-strike breach armed
from entry. 30 min beats 15 (79→96 scratches); −1× and −0.5× are flat in
expectation but −0.5× fires three times as often and interrupts recoveries;
forming a fly at the stop is worse than closing (spot is ~15 pts past the
short strike, counter credit ~1.3).

**Good starts and the exit (234 launches).** Held to settlement 67 % win, but
no launch survives to the close: the opposite flip of either family closes
every one, median 40 min after the seal. The flip exit is fair: +2.8 mean
when it fires with spot beyond the short strike, −1.3 inside. Holding
through a beyond-strike flip (decay hold, full-arm replay on sealed entries,
`strike_exit_replay_20260910.py`) is a wash on w25 (+154 vs +154; tents
38→54, but 10 of 56 holds fail via stop/breach and the hold blocks 32
re-entries) and +7 on w50 without the stop. Exiting at the first crossing
against the position instead of the seal saves 8 pts on 197 exits and
pre-empts 4 of 38 tents; net −19. The sealed flip stays as the exit.

**Tent timing (`tent_timing_20260910.py`).** A tent is a continuation event:
completion arrives when spot has run a full width in the vertical's favour,
median 48 min after entry, median 12:27. The fly's aggregate mark is flat
from 13:00 to the close and equals settlement; every structural harvest
(strike touch, strike cross, close at completion) is a wash or worse; the
hindsight best is 2× but bimodal in time. Tent odds for a still-open
vertical are one in three for 90 min, then fall with the clock: one in five
after 14:30, none four hours after entry. Closing the open vertical at any
hour vs holding is within ±0.5 pt per position. No timing edge exists in
either structure; holding to the close is variance, not cost.

**Decision.** Production unchanged. A tracked arm goes live 2026-09-11
(TT-188): entry at the first crossing, the false-start regime until the seal,
production rules after it. Two widths, `w25_5m_m0_kal_prov` and
`w50_5m_m0_kal_prov`.

**Full-arm replay of the arm (59 sessions, package engine + simulator on the
recorded snapshots, `research_data/TT-156/provisional_arm_replay_20260911.py`;
control reproduces the ledger exactly):**

| Arm | All-in pts | Entries | Tents | Per entry | Sessions better / worse |
|---|---|---|---|---|---|
| w25 control | +154.4 | 240 | 38 | +0.64 | — |
| w25 provisional | +145.6 | 323 | 43 | +0.45 | 31 / 27 |
| w50 control | +133.2 | 240 | 4 | +0.56 | — |
| w50 provisional | +76.8 | 326 | 4 | +0.24 | 28 / 30 |

On w25 the 191 confirmed launches earn +292 at mids against the control's
+218 on 240 entries (+1.53 vs +0.91 per launch; 33 tents from launches,
43 in all), which is the head start and the strike cushion showing up. The
83 false starts give back −79 at mids plus their friction: 65 scratch at
+0.22 each, 9 time out at −3.9, 6 breach at −6.8, 3 stop at −5.7. On w50
the −1× credit stop is the cost (10 stops at −10.9). The arm is live to
answer, in real fills, whether the launches' gain survives the false
starts' friction.

### 2026-09-10 — dxFeed transaction records sealed forming bars early and double-updated the Kalman (TT-187)

**Symptom.** The chart's Kalman pane and the ledger disagreed. Trade #1 (7590/7565 put vertical, +8.50 credit at 10:15) closed at 10:46 and three churn trades followed (bear 10:46, bull 11:00, bear 11:05, −4.35 pts combined), while the chart's velocity stayed positive through 10:45 (+1.54) and only dipped at the 11:15 bar.

**Cause.** dxFeed brackets multi-record history changes with a transaction: a copy of the forming 5m bar flagged `TX_PENDING`, then a virtual `REMOVE_EVENT` record at index `Long.MAX_VALUE` (time 2038-01-19, count 0, no prices) that closes the bracket. The engines' bar-close gate detects a new bar by a newer timestamp, so the 2038 record sealed the forming bar early on a partial close (10:45 bar at 10:46:11 on 7601.95) and the real close sealed the same bar again (10:50:00 on 7600.73). The hull rebuilds from a frame deduped by bar time and shrugged it off; the Kalman is recursive and took two updates for one bar, which flipped its sign three times. Eight pairs arrived that session between 10:24 and 11:59, some a minute apart. Our service never resubscribed; the sweeps are server-side (typically another client on the shared multiplexer re-requesting the symbol) and unpredictable. The records are not new: the 2038 placeholder sits in InfluxDB for 113 series back to early 2025, and no pipeline version ever filtered them.

**Scope.** Kalman-arm ledgers are contaminated where the pairs landed inside the entry window: 2026-09-03 (8 ledger entries vs 4 clean), 2026-09-04, 09-08 and 09-09 (one bar late each) and 2026-09-10. August sessions show no off-grid entries. Backtests are unaffected: they run on sealed bars from InfluxDB and recorded chain snapshots.

**Fix (TT-187).** The check lives in the consumer whose logic depends on bar boundaries: both engines ignore a record with no close or with `REMOVE_EVENT` set before it can touch the forming-bar buffer, and the Kalman refuses a second update for a bar time it has seen (UTC-normalized; warmup rows are naive, live bars aware). The subscribe service, its publisher and the shared feed classes stay untouched by principle: a publisher must not know what its readers need. The engine is renamed `SealedBarSignalEngine`: one pass over sealed bars, Kalman primary, hull backstop. Replaying the raw 2026-09-10 feed through the fixed engine reproduces the chart's flips exactly (10:20 bull, 11:15 bear, 11:20 bull, 11:50 bear, 12:40 bull). The chart feed still receives the placeholder; if the sporadic odd plots persist, the chart is the consumer that needs its own check.

**How it was caught twice.** A parallel session (TT-184, merged first) found the same early seals from a passive tap on the collector's input channel and shipped a null-close guard at the gate, calling the record a snapshot marker. The follow-up research on this ticket established the record's real identity as dxFeed's transaction-close bookkeeping, and the flag-based check here subsumes that guard.


### 2026-09-09 — The kalman warmup earns its place; the chart pane now warms the same way

The chart's Kalman pane flipped Up at 09:55 on a 20-point gap-down open
while the engine stayed Down until the 10:35 bar, because the chart seeded
its filter from the session's first bar and the engine from three prior
sessions. Replay of 57 settled sessions with the production rule fixed and
only the filter's starting state varied:

| Start state | 25-wide | 50-wide | 10:00-hour entries (25-wide) |
|---|---|---|---|
| 3-session warmup (production) | $17,458 | $14,372 | 69 for +$8,960 |
| 1-session warmup | identical | identical | identical |
| Seeded at the session's 00:00 bar | identical | identical | identical |
| Cold start at 09:30 | $14,406 | $11,484 | 74 for +$4,495 |

Cold start loses about $3,000 per arm, worse in both halves, all of it in
first-hour entries. Mechanism: the gain schedule is fixed by q/r and
settles in nine bars regardless of data (level 0.43, velocity 0.12); what
the warmup supplies is yesterday's close in the state, so a gap registers
as velocity and is treated as trend for roughly the first hour. The cold
filter never sees the gap and fades the first bounce, which loses.

Why it surfaced only now: on a normal day the chart's day-only seed
includes 114 flat overnight SPX bars and converges to the engine; on
2026-09-09 InfluxDB held zero SPX 5m bars before 09:30 (SPY, QQQ and BTC
kept theirs) after a 03:08 DNS outage, so the chart started cold. Fix:
the chart seeds from the engine's warmup window (`KALMAN_WARMUP_DAYS`),
which also makes it immune to a missing-bar day. Rig and results:
`research_data/TT-156/warmup_sweep_20260909.{py,json}`. Adaptive-gain
filters are a separate research ticket.

### 2026-09-08 — First live settle at the official close failed on its data source; ledger completed by hand at 7673.52

The 2026-09-04 rule read the official close from the InfluxDB daily
candle. At 16:15:11 on its first live run the candle for 2026-09-08 did
not exist: since the sealed-bar write change (2026-08-28) InfluxDB gets a
candle only when the next bar for that symbol begins, so a session's
daily candle is written hours after the close. The date check refused the
walk-back to 2026-09-04 and the collector left the three pin flies
unsettled, as designed. The read also broke the project's data-source
rule (live values from Redis, history from InfluxDB).

Repair: the day was settled at 16:17 at 7673.52, the close of the SPX
daily candle in the Redis latest-event hash, equal to the frozen 1-minute
print from 16:04 onward. Fix: the live settle now reads that Redis
candle (date-checked, at or after 16:05); InfluxDB stays the historical
source. Day result: five kalman cycles, none completed, two one-bar
whipsaws; 25-wide -$352, 50-wide -$257, EOD fly -$907 (7690 body,
settled 16.5 points below it).

### 2026-09-05 — Kalman Velocity Trend Filter proposal replayed: the KSV entry wait gate is a plateau (θ 0.25–1.0) that removes whipsaw entries; every other component subtracts

**Proposal** (docs/Kalman Velocity Trend Filter Proposal - Updated.pdf, Rev 1.1;
ticket TT-180): keep the kalman direction but gate entries on standardized
velocity (KSV = v / sqrt(P_vv)) and the Kaufman efficiency ratio (ER), exit
by hysteresis at a lower hold threshold, arm that exit with a velocity-decay
warning, and veto entries under a sticky CHOP latch on repeated sign flips.

**Method.** Replay over 56 sessions (2026-06-11 → 09-04, settled at the
official close; 06-23, 06-24 and 06-29 lack a daily candle or snapshots) on
top of the production rule — kalman flip entries 10:00–13:00, either-family
flip exits kept as the backstop in every cell, lock-ASAP completion, 15:45
forced close, tents held to settlement, all-in cost model. One feature at a
time, 93 cells × 2 widths. Rig and results archived at
`research_data/TT-156/kalman_trend_filter_sweep_20260905.{py,_results.json,_report.txt}`.

**Calibration fact first.** With r fixed at 1 and q/r = 0.025 the posterior
velocity variance converges to a constant, σ_v = 0.278 pts/bar. KSV is
therefore raw velocity in units of 0.278 pts/bar, not an adaptive z-score,
and the proposal's 1.0–2.0 thresholds sit at the flip bar's own |KSV|
(median 1.24 at the flip, 2.85 one bar later, 4.35 across the entry
window). The grid was run from 0.25 to 8 so the gate was tested on both
sides of where it bites.

**The one component that works: the KSV entry wait gate (test A).** The
gate applies only to the entry vertical of each butterfly — enter on the
first sealed bar after a kalman flip whose |KSV| exceeds θ, in the flip's
direction — with completion, exits and everything else unchanged.

| θ (pts/bar) | 25-wide total / cycles / tents | 1st half | 2nd half | 50-wide total / cycles / tents | 1st half | 2nd half |
|---|---|---|---|---|---|---|
| production | $17,862 / 225 / 20 | $15,377 | $2,485 | $14,714 / 225 / 3 | $10,087 | $4,626 |
| 0.25 (0.07) | $18,468 / 214 / 20 | $15,779 | $2,689 | $15,675 / 214 / 3 | $10,762 | $4,913 |
| 0.5 (0.14) | $19,105 / 210 / 20 | $16,799 | $2,306 | $14,909 / 210 / 3 | $10,536 | $4,373 |
| 0.75 (0.21) | $19,918 / 202 / 19 | $17,282 | $2,636 | $14,796 / 202 / 3 | $9,976 | $4,820 |
| 1.0 (0.28) | $20,375 / 197 / 19 | $17,512 | $2,863 | $15,453 / 197 / 3 | $10,278 | $5,174 |
| 1.25 (0.35) | $19,460 / 195 / 19 | $17,084 | $2,375 | $13,597 / 195 / 3 | $8,996 | $4,602 |
| 1.5 (0.42) | $18,817 / 186 / 18 | $15,900 | $2,917 | $13,511 / 186 / 3 | $8,180 | $5,331 |
| 2.0 (0.56) | $13,484 / 173 / 14 | $15,285 | −$1,800 | $12,300 / 173 / 3 | $9,562 | $2,738 |
| 3.0 / 6.0 | $12,021 / −$200 | | | $11,543 / $211 | | |

Reading: a monotone rise from θ 0.25 to 1.0 on 25-wide, above production
at every point on both widths, every tent kept up to 0.5 and one forfeited
at 0.75–1.25; the cliff starts at 1.25 on 50-wide and at 1.75 on 25-wide.
At θ 1.0: +14% on 25-wide, +5% on 50-wide, max drawdown −$3,359 → −$2,701
and −$3,729 → −$3,074, 24 sessions better / 18 worse / 14 unchanged
(26 / 14 / 16 at θ 0.75). At θ 0.25 and 1.0 the gate is above production
in both halves on both widths; at 0.5 and 0.75 one half on one width
falls short of production by under $200 (25-wide second half at 0.5,
50-wide first half at 0.75). That is the plateau the proposal asked for.

Mechanism, paired by baseline flip: the cycles the gate never enters are
losers by construction — a flip whose velocity never clears θ before the
next flip is a one-or-two-bar whipsaw that pays friction and nothing else.
At θ 1.0 it skips 28 such cycles worth −$5,307 with no tent among them,
while the 197 kept cycles enter 0.4 bars later on average and earn $20,375
against $23,169 for the same cycles entered at the flip. The gate is
therefore a trade between whipsaws avoided and entry delay paid; the
savings grow faster than the delay cost up to θ 1.0 and slower beyond it.
The flip bar's own |KSV| carries no information (test G, veto without
waiting: dropping 99 of 225 flips at θ 1.0 nets −$411); the information
is in the following bar failing to strengthen.

**Everything else subtracts** (25-wide, production $17,862 / 225 / 20):

| Test | Cell | Total | Cycles | Tents |
|---|---|---|---|---|
| G · KSV flip-bar veto, no wait | θ 1.0 / 1.25 / 1.5 | $18,273 / $16,561 / $11,520 | 126 / 110 / 96 | 16 / 15 / 12 |
| B · ER gate (20 cells) | best er6 > 0.20; er8 > 0.30 | $12,130; $4,910 | 200; 163 | 15; 13 |
| C · KSV + ER (12 cells) | best θ1.5, er6 > 0.25 | $9,270 | 181 | 12 |
| D0 · hysteresis exit, production entries | hold 0.5 / 1.0 / 3.0 | $15,530 / $12,620 / −$80 | 286 / 360 / 758 | 20 / 20 / 17 |
| D · KSV + hysteresis (9 cells) | best θ1.5, hold 1.0 | $17,826 | 202 | 17 |
| E0 · armed decay exit, production entries | hold 0.5 / 1.0 | $16,187 / $14,640 | 264 / 302 | 20 / 20 |
| E · KSV + armed decay (9 cells) | best θ1.5, hold 0.5 | $17,875 | 191 | 18 |
| F · CHOP veto (7 cells) | alone; with θ1.5 | $14,139; $15,697 | 218; 182 | 18; 17 |

50-wide: B best $10,991; C best $8,418; D0 hold 0.5 $12,531; D best
$14,866; E best $14,645; F $13,373 — all below production.

- *Hysteresis / decay exits (D0, E0).* On the same 225 cycles the earlier
  exit is nearly neutral (kept-cycle P&L $17,054–$18,129 vs $17,862): as
  with the fade exit, the vertical's mark barely moves between the hold
  breach and the flip. The state machine's re-entries (61 to 533 extra
  cycles) lose $1.5k–$13k. Tents are unaffected because they are already
  locked.
- *ER and CHOP.* Forfeit tents (20 → 15 or fewer) and never earn it back.
  The CHOP latch fires on 1.6% of bars yet still costs $3.7k, because its
  release condition delays the eventual entry by several bars.

**Verdict.** The KSV entry wait gate at θ 1.0 (0.28 pts/bar) is the first
entry filter in this program to survive a walk-forward split on both
widths; it removes whipsaw entries without touching completion, exits or
tents, and improves drawdown. It is recommended as a tracked live arm
beside the primary (a `_k1` variant on the 25- and 50-wide kalman arms),
not as a retro-justified change to the primary rule: the improvement is
+$2.5k / +$0.7k over 56 sessions and only live fills can confirm the
delay cost. The exit, ER and CHOP components are the seventh falsification
of the earlier-exit / later-entry instinct and are closed.

### 2026-09-04 — Settlement was priced at a stale pre-close snapshot; ledger restated at the official SPX close

**How it surfaced.** The 2026-09-04 EOD fly (7685/7710/7735 calls, 15.78
debit) showed +$268 on the chart card while the close of 7718.60 sat one
point inside the upper breakeven, worth about +$21 all-in. The collector
settled at 7716.28 — the last chain snapshot at or before 16:00:00, taken
at 15:59:56 — and the index rose 2.3 points in the seconds after it.

**Scope.** The rule "last snapshot at or before 16:00" was structurally
wrong, not a one-off: a 15 s cadence makes the spot up to 15 s stale, and
the index's official close is only final ~4 minutes after 16:00 (checked
on five sessions: last change between 16:03 and 16:04). Recorded
settlement spot vs the official close over 56 settled sessions:

| Measure | Value |
|---|---|
| Median absolute miss | 1.48 pts |
| Sessions missing by more than 2 pts | 21 of 56 |
| Largest miss | 15.63 pts (2026-06-26, recorded 7338.39 vs 7354.02) |

**Restatement (gross points × $100, every settled row re-priced at the
official close; 108 session directories incl. the pre-fix archive, 381
rows rewritten; 2026-06-23/24 have no daily candle and no settled rows):**

| Arm | Before | After | Difference |
|---|---|---|---|
| `w25_5m_m0_kal` (25-wide tents, 39) | $28,841 | $27,303 | −$1,538 |
| `w50_5m_m0_kal` (50-wide tents, 4) | $7,193 | $7,147 | −$46 |
| `w25_5m_m0_kal_ef5` | $30,200 | $28,783 | −$1,417 |
| `pinfly25_all` (live sessions, 4) | $2,176 | $2,078 | −$98 |
| `pinfly25_notent` | $1,514 | $1,370 | −$144 |
| `pinfly25_notent_mid` | $478 | $608 | +$130 |

Seventeen structures moved by $100 or more; the largest was the 2026-06-26
25-wide, recorded +$85, actually +$1,427. The 25-wide tent count moved
from 19 to 20. No strategy conclusion changes; every retro sweep that read
`recorded_settlement` inherited the stale spots and now reads the restated
values without change.

**Rule going forward.** Settlement price = official SPX close (daily
candle, date-checked so the provider's walk-back to a prior day can never
substitute). No fallback: an unavailable close leaves the day unsettled.
The restatement was a one-off; the script that ran it is archived with the
other rigs at `research_data/TT-156/restate_official_close_20260904.py`
and the pre-rewrite ledger at
`research_data/TT-156.pre-restate-20260904-165110/`.

### 2026-09-03 — The every-session 14:00 fly earns on tent days too; its place is justified, the no-tent half is the stronger half

Purpose of the no-tent arms was always this split. Replayed the 14:00
ATM 25-wide call fly at mid from the recorded 14:00 snapshot across 55
sessions (2026-06-11 → 09-02), settled to the recorded settlement (32),
the 15:59 1m close (21) or the last snapshot (2), all-in, and split by
whether a 25-wide kalman tent existed at 14:00 (live ledger; 3 sessions
lack a kalman ledger).

| Sessions | n | total | mean | median | win rate | worst | best |
|---|---|---|---|---|---|---|---|
| all | 55 | $14,214 | $258 | $328 | 73% | −$1,299 | $1,392 |
| tent existed at 14:00 | 26 | $4,026 | $155 | $134 | 65% | −$1,169 | $1,392 |
| no tent at 14:00 | 26 | $8,049 | $310 | $545 | 77% | −$1,299 | $1,033 |
| first half / second half | 27 / 28 | $5,859 / $8,355 | | | 67% / 79% | | |

Reading: the fly is not a drag on tent days — it nets +$4k over 26 with
a 65% hit rate — so buying it every session (decision 2026-09-03) costs
nothing in expectation and adds a second, independent afternoon-pin
payoff on days the tent already exists. The no-tent half is the stronger
half (double the mean, four times the median), which is what the
cushion logic predicted: no tent usually means a choppy, range-bound day,
the fly's home regime. The tent-day losers are the trend days that run
through both structures. Both halves are positive out of sample. Rig:
pinfly_tent_split (session scratch); results JSON under research_data/TT-156/.

### 2026-09-03 — "Better tents": completion geometry, entry offset, and a runaway classifier all falsified; one candidate for a tracked arm

Prompted by today's 10:50 25-wide: locked at 11:11 with spot already
7728.8 on a 7680/7705/7730 tent, spot then ran to 7748 and the tent was
worth scratch while the uncompleted 50-wide rode the same move to +8.17
pts at the 11:45 flip. Three parallel replays over the 54–56 settled
sessions (kalman entries, either-family exits, lock-ASAP, all-in, per arm,
IS = first 27 sessions / OOS = the rest). Timing was deliberately NOT
retested (four prior falsifications, 2026-08-28).

**Completion geometry (what counter to sell at the lossless instant):
falsified by construction.** Surplus at lock (total credit − width) over
42 flies: median 0.20 pts, p90 0.70. A shifted or wider counter is also
lossless in 2 of 42 flies; every rule collapses to the baseline (25-wide
within +$310, zero OOS divergence; 50-wide identical). The freebie is a
momentum spike that pushes total credit to exactly the width; any other
geometry needs more travel first, i.e. deferral. Today at 11:11 the
one-strike shift was 1.53 pts short, a 30-wide counter 2.12 pts short.

**Entry strike offset (k strikes OTM/ITM so the tent centers further along
the move): falsified.** Completion timing is invariant to k (all six
offsets locked at the same snapshot today); the offset only slides a fixed
tent against a settlement that is not predictable to ±10 pts. 25-wide:
1 OTM +$4,005 in aggregate but median day $0, median cycle +$15, five days
carry it; ITM offsets monotonically worse and negative OOS. 50-wide 3 ITM
+$8,994 with median cycle −$55 (125 losers / 72 winners) — the half-width
credit-leverage tail, not tent quality.

**Runaway classifier at the lossless moment (1m/5m velocity and its
change, spot−K, minutes since entry/open, OR15/OR30 distance, drive_atr,
retrace_frac, range/ATR, surplus): the fifth falsification.** 38 25-wide
flies, 21 settle in tent (55%, avg $1,301) vs $10 outside; ride-instead
total $15,855 vs tent $27,502. No feature exceeds AUC 0.6, and the
intuitive ones point the wrong way: 15 flies locked with spot already past
the far wing, 9 of those still settled in the tent (riding them nets
−$1,723); strong 1m/5m velocity at lock leans toward in-tent. Today's lock
scored drive 0.71 / retrace 0.79 → complete, exactly what production did.

**One survivor, tracked-arm grade only:** when the freebie arrives as
price reclaims the open (rolling drive_atr < ~0.23 with retrace_frac
saturated), 6 of 8 flagged cycles ran through by 30–45 pts; tent $2,010 vs
ride $5,093 over the 8 (IS +$1,787 / OOS +$1,294, permutation p = 0.03
for the whole select-then-score procedure). Eight cycles from a
14-feature grid confirmed on two OOS cycles: needs forward evidence, not
a rule change.

Conclusion: today's tent was a regime cost, not a rule defect. Lock-ASAP
same-strike stays. Rigs: tent_geometry_sweep, entry_offset_sweep,
runaway_classifier (session scratch); result JSONs archived under
research_data/TT-156/.

### 2026-09-02 — OR-conditioned early entry falsified; the 10:00 start survives

Tested (user speculation after today's missed morning move): open the
entry window from 09:35 when a sealed 5m close breaks the opening range
in the kalman direction — the flip arms, the breakout confirms. 54-session
replay, primary arms, all-in.

5m-OR confirm: worse everywhere (32 triggers, −$605/−$812/−$1,483 vs
control). 15m-OR confirm: +$1,484 on the 25-wide in aggregate — but the
decomposition kills it: 23 trigger days split 6 improved / 17 hurt, the
entire gain sits in three days, the 50-wide loses $2,787 outright, and the
early cycles produce losses of −$705 to −$1,210 — through the structural
cap that the strategy's economics depend on (worst-ever regular cycle:
−$612). The first 30 minutes is churn even when an OR breakout with
kalman agreement says otherwise; the rare early monster is a tail masking
a habitual bleed, the same shape as the defer/bank/trail falsifications.
The hard 10:00 start stays. Rig: or_entry_sweep (session scratch);
results JSON archived with the sweep.

### 2026-08-31 — Feed-lag incident: a lagged candle stream poisons the filter state (not just delays it)

Day one of the kalman-primary forward test hit a DXLink degradation: from
the open-volume ramp (~09:35 ET) the shared candle stream fell ~55 minutes
behind wall clock while staying connected — no disconnect, no reconnect,
events still flowing, every bar late. The collector sealed no 5m bar after
09:55 and the charts froze.

**The key finding came from comparing the live trace against a clean-history
replay: the live engine didn't just trade late, it traded the WRONG
direction.** The corrupted stream (one bar mutating for an hour, then a
compressed catch-up burst) left the kalman/hull recursions in a state that
disagreed with the clean-data recursion — live read the 11:40 flip as
bullish; the truth was bearish. A lagged stream poisons filter state.
Detection must therefore act on bar-TIME staleness (TT-157's watchdog
criterion), not event arrival, and recovery must rebuild engine state from
clean history, never resume a poisoned recursion.

Fixes shipped same day: TT-164 two-tier candle channels (configured fast
pool — SPX 1m/5m — at 0.1s firehose; every other subscription conflated at
1.0s, ~10x wire reduction on 24/36 subscriptions). Ledger cleaned by
replaying the broken window from recorded chains + true candle timing and
keeping the healthy-feed live trades (12:25 onward) verbatim. Day result:
chop, six flip-exit scratches, no tents (kal 25-wide -$662 all-in). Note:
the scoreboard's HW-margin cells for this date are inflated by a 3-minute
merge-seam overlap ($3,600 vs a real ~$1,800).

### 2026-08-29 — Cost model recalibrated to real fills; margin high-water tracked

Pulled the actual fee breakdown from a live SPXW 2-leg vertical in the
account (2026-08-26): opening spread $3.44 all-in ($1.00 commission x2 legs
+ $0.10 clearing + $0.02 regulatory + $0.60 CBOE proprietary index fee per
leg), closing spread $1.44 (no commission on closes). The old model assumed
$5 flat per spread order. Slippage raised from 0.075 to 0.10 per spread
(user fills 0DTE at ~0.05; 0.10 is the guarantee-the-fill buffer). Net
effect ≈ a wash: the extra $2.50 slippage per spread offsets the fee
overstatement almost exactly (kal early-fly 54-session total moved $24,833
→ $24,773). All reports and the scoreboard restated; the scoreboard also
gained per-day HW-margin columns for the primary 25/50-wide arms (see
Targets & protections for the planning numbers).

### 2026-08-29 — Execution sensitivity: how much edge survives if ephemeral freebies don't fill

User concern (raised after the trailing tests kept failing on short-lived
spikes): is the edge itself built on untradable one-tick touches? Measured
directly. Dwell of the 38 baseline 25-wide freebies from first touch: 16
lasted a single 15s snapshot, 8 lasted 30–60s, 14 persisted over a minute.
Persistence haircut (completion only counts if the freebie survives N
snapshots): N=2 (30s) → $17,128 / 32 flies; N=4 (60s) → $16,230 / 28 flies,
vs $21,298 / 38 at baseline. The 50-wide is untouched (~$16.1k at every N —
its completions are all slow moves).

**Reading:** ~42% of completions are ephemeral touches and assuming them
unfillable costs ~24% of the edge — real, but not fatal: the worst case
still runs 2.3x the hull baseline, because missed one-tick completions
become later completions or flip exits (not losses) and the monster tents
come from sustained moves whose freebies persisted for minutes. Live
completion is a resting limit order, so truth sits between N=1 and N=4.
**Planning number: the $16–17k band, not $21k.** Final resolution requires
real fills — a one-lot live test, which no mid-price resim can substitute
for.

### 2026-08-28 (late) — The tent IS the edge: never trade the lottery ticket for a certain profit

Tested the appealing idea of not locking the fly the instant it's free —
holding while velocity still builds so the same fly locks at a *guaranteed*
profit, or banking the entry vertical's profit when momentum fades. Both
versions lose (53 sessions, 25-wide: lock-ASAP $21,298 vs defer-to-fade
$18,051 vs bank-on-fade $11,783).

**The essential takeaway, visible in the per-cycle ledger of the 28 diverged
trades:** deferring/banking is implicitly a bet that settlement will miss the
tent. It wins more often — 15 of 28 cycles, +$200–600 each, exactly the flies
that settle at or outside the wings — but the 13 it loses are the flies that
settle **inside the tent**, worth $675–2,454 (avg ≈ $1,090). Selling that
lottery ticket for a ~$350 certain profit costs double what it earns, because
in this regime settlement lands inside the tent often enough to pay for
everything. The velocity fade is a good profit marker but an unreliable
trend-end marker (several banked cycles saw the trend resume into a
$2k tent without the position).

This is the third independent falsification of the same instinct — stops
(every level subtracts), defer-completion, bank-on-fade — and they all fail
the same way: **the strategy's economics live in the right tail (in-tent
settlements). Lock the fly the moment total credit ≥ width; hold every tent
to settlement.** Any rule that caps, delays, or substitutes for the tent
underperforms.

**Fourth falsification (credit-trailing with a floor guard):** even a
maximally protective deferral — trail the 15s counter-credit high-water
mark, lock on a G-point giveback OR the instant total decays back to the
width (never surrender the freebie) — loses ~$5.5–5.9k across G ∈
{0.5, 1, 2} on the 25-wide (31 vs 38 flies). Root cause: ~25 of the armed
freebies existed for a single 15-second snapshot, and the first touch of
width typically occurs on a momentum spike when the counter credit is at a
local peak — waiting from there has downhill expected drift. The credit
stall and the freebie are the same event; lock-ASAP is the trailing rule
with zero giveback, and zero is optimal.

### 2026-08-28 — Kalman tangent adopted as primary; either-exit backstop; width economics

**Kalman beats hull on a plateau, not a point.** 53-session resim on recorded
chains, identical trade rule, all-in costs. Sweep of the one q/r knob:

| q/r | 25-wide | 25-wide early-fly | 50-wide | trades |
|---|---|---|---|---|
| hull (control) | $7,016 | $7,062 | $5,543 | 190 |
| 0.01 | $6,207 | $7,174 | $5,696 | 158 |
| 0.015 | $13,228 | $14,907 | $11,546 | 175 |
| 0.02 | $19,954 | $22,572 | $16,190 | 181 |
| **0.025** | **$21,016** | **$24,560** | **$15,523** | 202 |
| 0.03 | $17,788 | $23,076 | $12,660 | 210 |
| 0.05 | $14,472 | $17,297 | $14,283 | 236 |
| 0.10 | $7,744 | $10,032 | $4,323 | 295 |

Every setting 0.015–0.05 beats the hull 2–3x. Mechanism (visible in trade
counts): the winning band trades the hull's own flip set with better timing —
faster settings manufacture trades, slower ones revert to hull lag. Frozen at
0.025 (best measured point, consensus of curve fits across arms). A
single-setting win would have been discarded as luck; the plateau is the
evidence.

**Either-exit backstop is free insurance.** Exits on whichever family flips
first. The hull backstop bound on 12 distinct flips in 53 sessions and was
*additive* on every arm — the hull occasionally seals a profit the kalman
would have given back (worst bind -$240; typical binds +$400–800):

| Arm | pure kalman exit | either-exit (adopted) |
|---|---|---|
| 25-wide | $21,016 | $21,298 |
| 25-wide early-fly | $24,560 | $24,843 |
| 50-wide | $15,523 | $15,968 |

**Width is a fixed-cost amortization problem.** Same rule at narrow widths
(early-fly trigger scaled to 20% of width): w5 loses -$470 even with
early-fly; w10 makes $5,908 — rescued by kalman timing but far below w25's
$24,843 on ~40% of the margin. Friction is flat per spread order (~$12.50,
~$50 per completed fly) regardless of width: a couple percent of a 25-wide
credit, the whole edge of a 5-wide. Costs don't scale with risk; w25 is the
sweet spot. Same practical-sweet-spot shape as the q/r tuning — a ridge
between two failure modes (fee-domination vs completion-starvation;
noise-chasing vs lag).

**Early-fly is robust across signals.** The overlay added within *every*
signal config tested (hull, fast/medium/smooth kalman) and its edge grows as
the signal gets twitchier — it converts whipsaw damage into deficit tents.

**Operational.** History restated as the kalman-primary ledger (running
totals through 2026-08-28: 25-wide $21,298, 50-wide $15,968). Prior
hull-primary ledger backed up at
`research_data/TT-156/ledger_backups/hull_primary_20260828/`. Commits:
ec32950, 18cf5d4, 0a509e4. Forward test live from 2026-08-31. Also verified:
the July disk rescue was complete — Influx holds SPX 1m candles back to Jan
2025 (irreplaceable; dxlink's 1m lookback is only months). The backtest bound
is chain snapshots (recording began 2026-06-11), not candles.

### 2026-08-27/28 — Clean slate: hull-only rule after feed-lag contamination

TT-157: the candle pipeline had lagged minutes-to-hours for most of the
program (unbounded queue + per-event Influx writes), contaminating gate
stamps, entry timing, and regime reads; the live profits did not reproduce at
true signal timing. All MACD-based live controls were removed by user
directive ("direction always follows the hull — ignore the MACD"). Rebuilt
rule: hull-only 5m flips, entries 10:00–13:00, flip exits, no stop, complete
into flies, hold tents. History restated on clean candles. Fix: sealed-bar
Influx writes (TT-159, PR #187) + lag alarm (TT-157, PR #186). Companion
findings from the clean replay: 1m timeframe dead in every form (short and
long); afternoon entries net losers (window cut at 13:00); every stop-loss
level subtracts; prior-run stability filter hurts; early-fly conversion beats
any stop.

### Earlier milestones (pre-clean-slate, on contaminated feed — treat with care)

- **Bar-close gate** (`confirm_on_close`): engine acts only on sealed candles;
  eliminated intra-candle whipsaw entries.
- **First-entry calibration and flip-ETA gate**: superseded by the clean-slate
  rule; retained in code for replay tooling only.
- **Half-width credit arm** (24-variant grid, `_hw`): retired with the
  clean slate.
