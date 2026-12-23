#!/bin/bash
# Creates a NEW staging folder for the next 5751 review/cost-policy renewal from the 16 Dec kit (which is left untouched).
# Installs nothing: no service, pointer, release or live review/policy is changed. Needs owner approval (it writes on the VM).
# Usage: prepare-kit.sh YYYYMMDD [--approved-swap -2370.5]
#   default          : probe swap_long must be in the kit band around -476.0 (-486.0 ... -451.0), otherwise restore.
#   --approved-swap X: ALSO accept exactly X. Use only when the owner has approved that value in writing.
set -euo pipefail
V=${C22_ROOT:-/home/ubuntu/c22-demo}; DAY=$1; AP=None
[[ "$DAY" =~ ^2026[0-9]{4}$ ]] || { echo "bad date"; exit 2; }
if [ "${2:-}" = --approved-swap ]; then AP=$3; [[ "$AP" =~ ^-[0-9]+\.[0-9]+$ ]] || { echo "bad swap"; exit 2; }; fi
OLD=$V/state/staging-5751-20261216; NEW=$V/state/staging-5751-$DAY; K=$NEW/renew-v6-5751
[ ! -e "$NEW" ] || { echo "ABORT: $NEW exists"; exit 2; }
sha(){ if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
( cd "$OLD/renew-v6-5751/v6" && sha -c ../MANIFEST.sha256 >/dev/null ) || { echo "ABORT: source kit MANIFEST"; exit 2; }
mkdir -m 700 "$NEW" "$K" "$K/v6"
while read -r _ f; do cp -p "$OLD/renew-v6-5751/v6/$f" "$K/v6/$f"; done < "$OLD/renew-v6-5751/MANIFEST.sha256"
cp -p "$OLD/renew-v6-5751/expected-cohort.json" "$K/"; cp -p "$OLD/renew-v6-5751/MANIFEST.sha256" "$K/MANIFEST.sha256.orig-20261216"
cp -p "$OLD/preflight.sh" "$NEW/preflight.sh"
python3 -I - "$K/v6" "$NEW/preflight.sh" "$DAY" "$AP" <<'P'
import sys
k, pre, day, ap = sys.argv[1:5]
def edit(path, pairs):
    s = open(path, encoding="utf-8").read()
    for old, new, n in pairs:
        assert s.count(old) == n, (path, old, s.count(old), n)
        s = s.replace(old, new)
    open(path, "w", encoding="utf-8").write(s)
edit(k + "/renewal_transition_v6.py", [
    ('PREVIOUS_CUTOFF = "2026-12-09T00:47:50.737568+00:00"  # v8 (16 Dec): 9 Dec v7 policy (swap_long -467.9)',
     'PREVIOUS_CUTOFF = "2026-12-15T23:17:35.377708+00:00"  # v9: 16 Dec v8 policy (swap_long -476.0)', 1),
    ('PREVIOUS_SWAP_LONG = -467.9  # v8: 9 Dec v7 policy', 'PREVIOUS_SWAP_LONG = -476.0  # v9: 16 Dec v8 policy', 1)])
edit(k + "/mkdecision_v6.py", [
    ("assert swap_within_band(-467.9, x, (10.0, 25.0))",
     "APPROVED_SWAP = %s  # v9: exact owner-approved value, or None\nassert x == APPROVED_SWAP or swap_within_band(-476.0, x, (10.0, 25.0))" % ap, 1),
    ("-467.9", "-476.0", 3)])
edit(pre, [
    ("staging-5751-20261216", "staging-5751-" + day, 2),
    ("owner-renew-approval-20261216.txt", "owner-renew-approval-%s.txt" % day, 1),
    ("16 Dec 2026 renewal", day + " renewal", 1),
    ("swap_within_band(-467.9, float(obs), (10.0, 25.0))", "(float(obs) == %s or swap_within_band(-476.0, float(obs), (10.0, 25.0)))" % ap, 1),
    ("vs stored -467.9 within band", "vs stored -476.0 within band or owner-approved", 1),
    ("selected-review-renewal-v6-20261209T004605Z/", "selected-review-renewal-v6-20261215T231607Z/", 1),
    ("live pointers = 9 Dec renewal", "live pointers = 16 Dec renewal", 1),
    ("== 9 Dec provenance", "== 16 Dec provenance", 1),
    ("staging-5751-20261209/renew-v6-5751/probe-20261209T004605Z/broker-evidence.json", "staging-5751-20261216/renew-v6-5751/probe-20261215T231607Z/broker-evidence.json", 1),
    ("staging-5751-20261209/renew-v6-5751/sources.json", "staging-5751-20261216/renew-v6-5751/sources.json", 1),
    ("$OUT/build 2026-12-09T00:50:00+00:00", "$OUT/build 2026-12-15T23:18:00+00:00", 1),
    ("NOW=2026-12-09T00:50:00Z", "NOW=2026-12-15T23:18:00Z", 1),
    ("9 Dec broker evidence + 9 Dec sources", "16 Dec broker evidence + 16 Dec sources", 1),
    ("on 9 Dec evidence", "on 16 Dec evidence", 1),
    ("for x in (-467.9,-476.0,-477.9,-478.0,-442.9,-442.8): print('  swap_long',x,'accepted' if w(-467.9,x",
     "for x in (-476.0,-486.0,-486.1,-451.0,-450.9,-2370.5): print('  swap_long',x,'accepted' if w(-476.0,x", 1)])
P
( cd "$K/v6" && sha $(awk '{print $2}' ../MANIFEST.sha256.orig-20261216) > ../MANIFEST.sha256 && sha -c ../MANIFEST.sha256 >/dev/null )
echo "KIT_PREPARED $NEW approved_swap=$AP (not installed). Still needed: owner-renew-approval-$DAY.txt and renew-v6-5751/sources.json"
