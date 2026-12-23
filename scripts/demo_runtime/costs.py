"""Account-bound Demo cost assumptions, independent of swap-free entitlement."""

from datetime import datetime, timedelta
import math
import hashlib
import json


_SPEC_DIAGNOSTIC_FIELDS = frozenset({
    "trade_contract_size", "trade_tick_size", "point", "volume_min", "volume_max",
    "volume_step", "swap_mode", "swap_long", "swap_short", "swap_rollover3days",
})


# Bounded swap-rate tolerance (optional policy field ``swap_tolerance_points``).
# Only swap_long / swap_short may drift; every other spec field stays exact. Swap is a
# holding cost that is NOT part of the entry risk/SL math (risk uses slippage + commission),
# so these caps only bound a few cents per 0.01 lot per rollover night.
#
# SWAP-WARN (owner-approved rule change 2026-11-24, owner message t166u): a broker swap_long /
# swap_short RATE that differs from the stored policy value no longer refuses the policy.
# It is classified (MATCH / WITHIN_BAND / DRIFT_WARN) by swap_observation() and journaled
# by the runner as a warning. A swap value that is missing, non-numeric or non-finite is
# still a fail-closed cost_spec_mismatch (unreadable broker data, not drift). swap_mode,
# swap_rollover3days and every other spec field stay exact; the band itself is still
# validated (malformed/oversized => cost_swap_tolerance_invalid).
SWAP_BAND_FIELDS = ("swap_long", "swap_short")
MAX_SWAP_ADVERSE_POINTS = 15.0     # observed rate WORSE (lower) than stored
MAX_SWAP_FAVOURABLE_POINTS = 30.0  # observed rate BETTER (higher) than stored
MAX_SWAP_RELATIVE = 0.10           # and never more than 10% of |stored rate|


def _finite_float(value):
    return type(value) is float and math.isfinite(value)


def swap_band(raw):
    """Validated (adverse, favourable) point bounds, or None when the policy is exact-only.

    Raises ValueError for any malformed/oversized band so a bad policy fails closed.
    """
    band = raw.get("swap_tolerance_points")
    if band is None:
        return None
    if (not isinstance(band, dict) or set(band) != {"adverse", "favourable"}
            or not all(_finite_float(v) and v >= 0 for v in band.values())
            or band["adverse"] > MAX_SWAP_ADVERSE_POINTS
            or band["favourable"] > MAX_SWAP_FAVOURABLE_POINTS):
        raise ValueError("cost_swap_tolerance_invalid")
    return band["adverse"], band["favourable"]


def swap_within_band(stored, observed, band):
    """Exact match, or inside the bounded band with the same sign (no regime flip)."""
    if observed == stored:
        return True
    if band is None or isinstance(observed, bool) or not isinstance(observed, (int, float)):
        return False
    if not (math.isfinite(stored) and math.isfinite(observed)) or stored == 0 or stored * observed <= 0:
        return False
    adverse, favourable = band
    delta = observed - stored
    cap = MAX_SWAP_RELATIVE * abs(stored)
    return -delta <= min(adverse, cap) if delta < 0 else delta <= min(favourable, cap)


def _swap_slack_points(stored, band):
    """(adverse, favourable) point slack actually granted for a stored non-zero swap rate."""
    if band is None or stored == 0:
        return 0.0, 0.0
    cap = MAX_SWAP_RELATIVE * abs(stored)
    return min(band[0], cap), min(band[1], cap)


def _readable_swap(value):
    """A broker swap rate the cost model can use: a finite int/float (bool excluded)."""
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value))


def swap_observation(raw, spec):
    """Classify the live broker swap rates against the stored policy. Never raises.

    Returns None when there is no v2 stored spec or no live spec. Otherwise a compact
    dict per field: stored, observed, delta_points (observed - stored) and state
    MATCH | WITHIN_BAND | DRIFT_WARN | UNREADABLE, plus an overall ``state``
    (worst of the fields). Pure: no I/O, no journal write, grants nothing.
    """
    try:
        fields = raw["evidence"]["spec"]["document"]["fields"]
        if spec is None:
            return None
        try:
            band = swap_band(raw)
        except ValueError:
            band = None
        out, rank = {}, {"MATCH": 0, "WITHIN_BAND": 1, "DRIFT_WARN": 2, "UNREADABLE": 3}
        worst = "MATCH"
        for key in SWAP_BAND_FIELDS:
            stored = float(fields[key])
            try:
                observed = getattr(spec, key, None)
            except Exception:
                observed = None
            if not _readable_swap(observed):
                state, delta, shown = "UNREADABLE", None, _safe_spec_number(observed)
            else:
                shown, delta = observed, round(float(observed) - stored, 6)
                state = ("MATCH" if observed == stored
                         else "WITHIN_BAND" if swap_within_band(stored, observed, band)
                         else "DRIFT_WARN")
            out[key] = dict(stored=stored, observed=shown, delta_points=delta, state=state)
            worst = state if rank[state] > rank[worst] else worst
        out["state"] = worst
        return out
    except Exception:
        return None


class CostPolicyError(ValueError):
    """Keep the legacy refusal text while carrying safe explanatory facts."""

    def __init__(self, reason, diagnostics):
        super().__init__(reason)
        self.diagnostics = dict(diagnostics)


def _diagnose(diagnostics, stage, code, **facts):
    if isinstance(diagnostics, dict):
        diagnostics.clear()
        diagnostics.update(stage=stage, code=code, **facts)
    return False


def _safe_spec_number(value):
    if value is None:
        return {"state": "MISSING"}
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else {"state": "NONFINITE"}
    return {"state": "INVALID"}


def validate_policy(raw, *, fingerprint: str, now: datetime, strategy="trial30", spec=None,
                    diagnostics=None):
    """Original financial predicate with optional, non-authorizing diagnostics."""
    if isinstance(diagnostics, dict):
        diagnostics.clear()
    if not isinstance(raw, dict):
        _diagnose(diagnostics, "cost.policy", "cost_policy_missing")
        return {}, "missing"

    def failed(code):
        return _diagnose(diagnostics, "cost.policy", code)

    try:
        reviewed = datetime.fromisoformat(raw["reviewed_utc"])
        commission = float(raw["commission_per_lot"])
        slippage = float(raw["slippage_allowance_price"])
        evidence = raw["account_evidence_sha256"]
        valid = (
            ((raw.get("version") == 1 or (raw.get("version") == 2 and strategy == "c22h4"))
             or failed("cost_policy_version_unsupported"))
            and (raw.get("account_fingerprint") == fingerprint
                 or failed("cost_policy_account_mismatch"))
            and (raw.get("account_type") == "Standard Demo"
                 or failed("cost_policy_account_type_invalid"))
            and (raw.get("commission_unit") == "USD_per_lot_round_trip"
                 or failed("cost_policy_commission_unit_invalid"))
            and (raw.get("commission_from_symbol_info") is False
                 or failed("cost_policy_commission_basis_invalid"))
            and (raw.get("slippage_basis") == "declared_assumption"
                 or failed("cost_policy_slippage_basis_invalid"))
            and (bool(str(raw.get("source") or "").strip())
                 or failed("cost_policy_source_missing"))
            and (bool(str(raw.get("commission_source") or "").strip())
                 or failed("cost_policy_commission_source_missing"))
            and (isinstance(evidence, str)
                 or failed("cost_policy_account_evidence_invalid"))
            and (len(evidence) == 64 or failed("cost_policy_account_evidence_invalid"))
            and (all(c in "0123456789abcdef" for c in evidence)
                 or failed("cost_policy_account_evidence_invalid"))
            and (reviewed.tzinfo is not None
                 or failed("cost_policy_review_timezone_invalid"))
            and (reviewed.utcoffset() == timedelta(0)
                 or failed("cost_policy_review_timezone_invalid"))
            and (timedelta(0) <= now - reviewed
                 <= timedelta(hours=168 if raw.get("version") == 2 else 24)
                 or failed("cost_policy_review_future" if now < reviewed
                           else "cost_policy_expired"))
            and (math.isfinite(commission) or failed("cost_policy_commission_invalid"))
            and (commission >= 0 or failed("cost_policy_commission_invalid"))
            and (math.isfinite(slippage) or failed("cost_policy_slippage_invalid"))
            and (slippage > 0 or failed("cost_policy_slippage_invalid"))
            and (float(raw.get("spread_buffer", 0)) == 0
                 or failed("cost_policy_spread_buffer_invalid"))
        )
        if valid and raw.get("version") == 2:
            valid = validate_evidence(raw, spec=spec, diagnostics=diagnostics)
        if valid:
            return dict(
                raw, commission_per_lot=commission, slippage_allowance_price=slippage
            ), "attested_demo_assumptions"
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        if not diagnostics:
            _diagnose(diagnostics, "cost.policy", "cost_policy_input_invalid",
                      exception_class=type(exc).__name__)
    return {}, "invalid_or_stale"


def validate_evidence(raw, *, spec=None, diagnostics=None):
    """v2 binds explicit tariff, broker spec and dated USD swap schedule."""
    if isinstance(diagnostics, dict):
        diagnostics.clear()
    evidence = raw.get("evidence", {})
    stage = "cost.evidence"
    try:
        docs = {}
        for name in ("tariff", "spec", "swap_calendar"):
            item = evidence[name]
            doc = item["document"]
            encoded = json.dumps(doc, sort_keys=True, allow_nan=False).encode()
            if hashlib.sha256(encoded).hexdigest() != item["sha256"]:
                return _diagnose(diagnostics, stage, "cost_evidence_hash_mismatch",
                                 document=name)
            if not doc.get("source"):
                return _diagnose(diagnostics, stage, "cost_evidence_source_missing",
                                 document=name)
            docs[name] = doc
        stage = "cost.tariff"
        tariff = docs["tariff"]
        if (
            tariff["commission_per_lot"] != raw["commission_per_lot"]
            or tariff["unit"] != "USD_per_lot_round_trip"
        ):
            return _diagnose(diagnostics, stage, "cost_tariff_contract_invalid")
        stage = "cost.spec"
        fields = docs["spec"]["fields"]
        required = {
            "trade_contract_size",
            "trade_tick_size",
            "volume_min",
            "volume_max",
            "volume_step",
            "swap_mode",
            "swap_long",
            "swap_short",
            "swap_rollover3days",
        }
        if not required.issubset(fields):
            return _diagnose(diagnostics, stage, "cost_spec_required_fields_missing")
        if (any(not math.isfinite(float(v)) for v in fields.values())
                or any(not _readable_swap(fields[key]) for key in SWAP_BAND_FIELDS)):
            return _diagnose(diagnostics, stage, "cost_spec_stored_value_invalid")
        try:
            band = swap_band(raw)
        except ValueError:
            return _diagnose(diagnostics, stage, "cost_swap_tolerance_invalid")
        if spec is not None:
            for key, value in fields.items():
                try:
                    observed = getattr(spec, key, None)
                except Exception as exc:
                    detail = {}
                    _diagnose(detail, stage, "cost_spec_read_failed",
                              field=key if key in _SPEC_DIAGNOSTIC_FIELDS
                              else "UNRECOGNIZED_SPEC_FIELD",
                              exception_class=type(exc).__name__)
                    if isinstance(diagnostics, dict):
                        diagnostics.update(detail)
                    try:
                        exc.diagnostics = detail
                    except Exception:
                        pass
                    raise
                if key in SWAP_BAND_FIELDS and _readable_swap(observed):
                    # SWAP-WARN: any readable broker swap rate is accepted here; drift
                    # versus the stored value is reported by swap_observation(), never
                    # refused. Unreadable values fall through to cost_spec_mismatch.
                    continue
                # Never use equality for an unreadable swap rate: False == 0.0, True == 1.0.
                if key in SWAP_BAND_FIELDS or observed != value:
                    facts = {"field": "UNRECOGNIZED_SPEC_FIELD"}
                    if key in _SPEC_DIAGNOSTIC_FIELDS:
                        facts = dict(field=key, expected=_safe_spec_number(value),
                                     observed=_safe_spec_number(observed))
                    return _diagnose(diagnostics, stage, "cost_spec_mismatch", **facts)
        stage = "cost.calendar"
        calendar = docs["swap_calendar"]
        if calendar["unit"] != "USD_per_lot" or not calendar["days"]:
            return _diagnose(diagnostics, stage, "cost_calendar_contract_invalid")
        for day, row in calendar["days"].items():
            rollover = datetime.fromisoformat(row["rollover_utc"])
            if rollover.tzinfo is None or rollover.utcoffset() != timedelta(0):
                return _diagnose(diagnostics, stage, "cost_calendar_rollover_invalid")
            if rollover.date().isoformat() != day:
                return _diagnose(diagnostics, stage, "cost_calendar_rollover_invalid")
            if any(not math.isfinite(float(row[k])) for k in ("buy", "sell")):
                return _diagnose(diagnostics, stage, "cost_calendar_value_invalid")
        return True
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        if not diagnostics:
            _diagnose(diagnostics, stage, "cost_evidence_input_invalid",
                      exception_class=type(exc).__name__)
        return False


def validate_observed_costs(cost, deals, *, magic, now):
    """Closed ledgers must match the tariff (commission/fee); no zero fallback.

    SWAP-WARN: realised swap that differs from the dated swap schedule is no longer
    cost_broker_deal_drift. It is returned as a list of warning records (one per
    closed native position outside the old tolerance) for the caller to journal.
    Commission/fee overcharge still raises cost_broker_deal_drift and a missing
    calendar day still raises cost_swap_calendar_missing (fail closed).
    """
    warnings = []
    if cost["version"] != 2:
        return warnings
    calendar = cost["evidence"]["swap_calendar"]["document"]["days"]
    spec_fields = cost["evidence"]["spec"]["document"]["fields"]
    band = swap_band(cost)
    if now.date().isoformat() not in calendar:
        raise ValueError("cost_swap_calendar_missing")
    reviewed = datetime.fromisoformat(cost["reviewed_utc"])
    ids = {
        int(d.position_id)
        for d in deals
        if int(d.entry) == 0 and int(d.type) in (0, 1) and int(d.magic) == magic
    }
    for ident in ids:
        ledger = [d for d in deals if int(d.position_id) == ident and int(d.type) in (0, 1)]
        exits = [d for d in ledger if int(d.entry) in (1, 3)]
        if not exits or max(int(d.time_msc) for d in exits) < reviewed.timestamp() * 1000:
            continue
        if abs(sum(float(d.volume) * (1 if int(d.type) == 0 else -1) for d in ledger)) > 1e-8:
            continue
        opened = min((d for d in ledger if int(d.entry) == 0), key=lambda d: int(d.time_msc))
        entry = datetime.fromtimestamp(int(opened.time_msc) / 1000, now.tzinfo)
        exit_at = datetime.fromtimestamp(max(int(d.time_msc) for d in exits) / 1000, now.tzinfo)
        expected_swap = 0.0
        slack_adverse = slack_favourable = 0.0
        stored_rate = float(spec_fields["swap_long" if int(opened.type) == 0 else "swap_short"])
        band_points = _swap_slack_points(stored_rate, band)
        day = entry.replace(hour=0, minute=0, second=0, microsecond=0)
        while day.date() <= exit_at.date():
            row = calendar.get(day.date().isoformat())
            if row is None:
                raise ValueError("cost_swap_calendar_missing")
            rollover = datetime.fromisoformat(row["rollover_utc"])
            if entry < rollover <= exit_at:
                held = sum(
                    float(d.volume) * (1 if int(d.type) == 0 else -1)
                    for d in ledger
                    if int(d.time_msc) <= rollover.timestamp() * 1000
                )
                night = float(row["buy" if int(opened.type) == 0 else "sell"]) * abs(held)
                expected_swap += night
                if stored_rate != 0:
                    # Bounded band: realised swap may differ from the stored schedule by at most
                    # the granted points for this night (adverse = more cost than scheduled).
                    slack_adverse += abs(night) * band_points[0] / abs(stored_rate)
                    slack_favourable += abs(night) * band_points[1] / abs(stored_rate)
            day += timedelta(days=1)
        observed_swap = sum(float(d.swap) for d in ledger)
        if not math.isfinite(observed_swap):
            raise ValueError("cost_broker_deal_drift")
        charges = sum(max(0.0, -float(d.commission)) + max(0.0, -float(d.fee)) for d in ledger)
        if (
            charges
            > float(cost["commission_per_lot"])
            * sum(float(d.volume) for d in ledger if int(d.entry) == 0)
            + 0.00000001
        ):
            raise ValueError("cost_broker_deal_drift")
        if not -(0.02 + slack_adverse) <= observed_swap - expected_swap <= 0.02 + slack_favourable:
            warnings.append(dict(position_id=ident, expected_swap=round(expected_swap, 6),
                                 observed_swap=round(observed_swap, 6),
                                 delta=round(observed_swap - expected_swap, 6),
                                 state="SWAP_LEDGER_DRIFT_WARN"))
    return warnings
