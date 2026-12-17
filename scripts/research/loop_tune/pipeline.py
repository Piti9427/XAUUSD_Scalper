"""Wire preregistered specs to pinned data. Selection never receives holdout or OOS."""

from __future__ import annotations

import pandas as pd

from .cost_policy import SELECTION_SCENARIO, scenario
from .gates import choose, median_year_net, neighbor_pass, research_gate, stability_pass
from .metrics import concentration, summarize, year_nets
from .preregister import ROUTER, SPECS, selectable
from .signals import (
    Intent,
    add_features,
    intents_for_spec,
    mid_as_bid_frame,
    resample_mid,
    route_intents,
)
from .simulate import SimResult, simulate
from .windows import TRAIN_YEARS, WF_TEST_YEARS, clip_end, window_bounds


def selection_record(name: str, result: SimResult) -> dict:
    start, end = window_bounds("train")
    if result.start != start or result.end != end:
        raise ValueError("selection saw a window other than the 2015–2019 train")
    summary = summarize(result)
    nets = year_nets(result)
    return {
        "name": name,
        "median_year_net": median_year_net(nets, TRAIN_YEARS),
        "nets_by_year": {str(year): nets.get(year, 0.0) for year in TRAIN_YEARS},
        "profit_concentration": concentration(nets),
        **summary,
    }


def measured_record(result: SimResult) -> dict:
    summary = summarize(result)
    nets = year_nets(result)
    summary["profit_concentration"] = concentration(nets)
    summary["nets_by_year"] = {str(year): value for year, value in sorted(nets.items())}
    return summary


def prepare_market(paired: pd.DataFrame) -> tuple[dict[int, pd.DataFrame], pd.DataFrame]:
    if paired.index.tz is None:
        raise ValueError("paired M1 must be UTC")
    bid_like = mid_as_bid_frame(paired)
    m1 = pd.DataFrame(
        {
            "open": bid_like["bid_open"],
            "high": bid_like["bid_high"],
            "low": bid_like["bid_low"],
            "close": bid_like["bid_close"],
        },
        index=bid_like.index,
    )
    frames = {minutes: add_features(resample_mid(bid_like, minutes)) for minutes in (60, 240)}
    return frames, m1


def _window_end(
    role: str, last_bar: pd.Timestamp, year: int | None = None
) -> tuple[pd.Timestamp, pd.Timestamp]:
    start, end = window_bounds(role, year)
    if role == "oos":
        end = clip_end(end, last_bar)
    else:
        if last_bar < end - pd.Timedelta(minutes=1):
            raise ValueError(f"{role} is not fully covered by pinned M1")
    return start, end


def run_window(
    m1, intents: list[Intent], scenario_name: str, role: str, year: int | None = None
) -> SimResult:
    start, end = _window_end(role, m1.index[-1], year)
    return simulate(m1, intents, scenario(scenario_name), start, end)


def select_family(family: str, train_results: dict[str, SimResult]) -> dict:
    rows = []
    for spec in selectable(family):
        rows.append(selection_record(spec.name, train_results[spec.name]))
    return choose(rows, TRAIN_YEARS)


def component_neighbor_ok(
    family_winners: dict[str, str], neighbor_rows: dict[str, dict]
) -> dict[str, bool]:
    from .preregister import SPEC_BY_NAME

    verdicts = {}
    for family, name in family_winners.items():
        ring = [neighbor_rows[neighbor] for neighbor in SPEC_BY_NAME[name].neighbors]
        verdicts[family] = neighbor_pass(ring)
    return verdicts


def score_selected(
    *,
    oos: dict[str, SimResult],
    holdout: dict[str, SimResult],
    wf: dict[int, SimResult],
    neighbor_ok: bool,
) -> dict:
    oos_rows = {name: measured_record(result) for name, result in oos.items()}
    holdout_rows = {name: measured_record(result) for name, result in holdout.items()}
    wf_nets = [measured_record(wf[year])["net_usd"] for year in WF_TEST_YEARS]
    stress = {name: row for name, row in oos_rows.items() if name != SELECTION_SCENARIO}
    gate = research_gate(
        oos_rows={SELECTION_SCENARIO: oos_rows[SELECTION_SCENARIO]},
        holdout_rows=holdout_rows,
        wf_year_nets=wf_nets,
        neighbor_ok=neighbor_ok,
        stress_rows=stress,
    )
    gate["walk_forward_positive"] = stability_pass(wf_nets)
    return gate


def router_intents_for(
    frames, trend_name: str, range_name: str, compression_name: str
) -> list[Intent]:
    """Trend leg is an H4 spec only. An H1 winner stays in its family and does not route."""
    from .preregister import SPEC_BY_NAME

    trend_spec = SPEC_BY_NAME[trend_name]
    if trend_spec.family != "trend":
        raise ValueError(f"{trend_name} is not a trend spec")
    trend_intents = intents_for_spec(trend_spec, frames) if trend_spec.timeframe == 240 else []
    return route_intents(
        trend_intents,
        intents_for_spec(SPEC_BY_NAME[compression_name], frames),
        intents_for_spec(SPEC_BY_NAME[range_name], frames),
        frames[240],
        trend_min=ROUTER["trend_efficiency_min"],
        range_max=ROUTER["range_efficiency_max"],
        spec_name=ROUTER["name"],
    )


def iter_specs():
    return SPECS
