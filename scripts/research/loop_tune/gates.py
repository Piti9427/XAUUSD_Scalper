"""Selection and pass gates. Test-fold and neighbor results cannot change the winner."""

from __future__ import annotations

from .preregister import OBJECTIVE
from .windows import TRAIN_YEARS, assert_selection_years


def _rank_key(row: dict):
    pf = row["pf"]
    return (
        row["median_year_net"],
        row["net_usd"],
        -1.0 if pf is None else pf,
        row["trades"],
        -row["max_dd_usd"],
    )


def choose(rows: list[dict], years) -> dict:
    assert_selection_years(years)
    if not rows:
        raise ValueError("empty selection set")
    best = max(_rank_key(row) for row in rows)
    tied = [row for row in rows if _rank_key(row) == best]
    return sorted(tied, key=lambda row: row["name"])[0]


def median_year_net(nets_by_year: dict[int, float], years=TRAIN_YEARS) -> float:
    assert_selection_years(years)
    values = sorted(float(nets_by_year.get(year, 0.0)) for year in years)
    mid = len(values) // 2
    if len(values) % 2:
        return values[mid]
    return (values[mid - 1] + values[mid]) / 2.0


def stability_pass(year_nets: list[float], required: int | None = None) -> bool:
    need = OBJECTIVE["walk_forward_positive_years_required"] if required is None else required
    return sum(value > 0 for value in year_nets) >= need


def neighbor_pass(rows: list[dict]) -> bool:
    if not rows:
        return False
    ok = 0
    for row in rows:
        pf = row["pf"]
        if row["net_usd"] > 0 and pf is not None and pf > 1.0:
            ok += 1
    return ok * 2 > len(rows)


def _scenario_ok(row: dict, min_pf: float) -> bool:
    pf = row["pf"]
    return row["net_usd"] > 0 and pf is not None and pf >= min_pf and row["trades"] > 0


def research_gate(
    *,
    oos_rows: dict[str, dict],
    holdout_rows: dict[str, dict],
    wf_year_nets: list[float],
    neighbor_ok: bool,
    stress_rows: dict[str, dict],
) -> dict:
    """One predeclared gate. Missing scenarios fail. They never become a pass."""
    reasons = []

    def need(condition: bool, reason: str) -> None:
        if not condition:
            reasons.append(reason)

    oos = oos_rows.get("base_4760")
    need(oos is not None, "oos_base_4760_missing")
    if oos is not None:
        need(oos["trades"] >= OBJECTIVE["oos_min_trades"], "oos_trades")
        need(oos["pf"] is not None and oos["pf"] >= OBJECTIVE["oos_min_pf"], "oos_pf")
        need(oos["net_usd"] > 0, "oos_net")
        need(oos["max_dd_usd"] <= OBJECTIVE["oos_max_dd_usd"], "oos_dd")
        need(
            oos["profit_concentration"] <= OBJECTIVE["oos_max_profit_concentration"],
            "oos_concentration",
        )
    for name in ("base_4679", "stress_spread_036", "stress_swap_drift", "stress_joint"):
        row = stress_rows.get(name)
        need(row is not None and _scenario_ok(row, 1.0), f"oos_{name}")
    for name in ("base_4760", "base_4679"):
        row = holdout_rows.get(name)
        need(row is not None and row["net_usd"] > 0 and row["trades"] > 0, f"holdout_{name}")
    for name in ("stress_spread_036", "stress_swap_drift", "stress_joint"):
        row = holdout_rows.get(name)
        need(row is not None and _scenario_ok(row, 1.0), f"holdout_{name}")
    need(stability_pass(wf_year_nets), "walk_forward")
    need(bool(neighbor_ok), "neighbors")
    return {
        "research_gate": "PASS" if not reasons else "FAIL",
        "reasons": reasons,
        "live_promotion": "BLOCKED",
    }
