#!/usr/bin/env bash
# c22-research.sh - ทางเข้าเดียวสำหรับวิจัย C22 XAUUSD บน Mac (ไม่ใช้ box, ไม่เชื่อมต่อ VM, ไม่แตะไฟล์บอท live)
# ใช้งาน: scripts/research/c22-research.sh help
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
JOURNAL="$REPO/logs/trade-journal"
RESEARCH="$JOURNAL/research"
VENV="$JOURNAL/.venv-research"
PY="$VENV/bin/python"
TOOLS="$HERE/c22_research_tools.py"
REQ="$JOURNAL/mac-research/requirements.txt"
PARITY_DIR="$RESEARCH/second-system-5751-20261205"
STAMP="${C22_PARITY_STAMP:-$JOURNAL/mac-research/.parity-pass.json}"
TTL="${C22_PARITY_TTL_HOURS:-12}"
MARK=".c22-research-new"

die()  { echo "ผิดพลาด: $*" >&2; exit 1; }
info() { echo "$*"; }
ict_now() { TZ=Asia/Bangkok date '+%Y-%m-%d %H:%M:%S'; }

[ -f "$REPO/AGENTS.md" ] && [ -d "$RESEARCH" ] || die "ไม่พบ repo/โฟลเดอร์วิจัยที่ $REPO (ต้องรันจาก repo XAUUSD_Scalper บน Mac)"

load_env() {
  [ -x "$PY" ] || die "ไม่พบ venv ที่ $VENV - รัน: $0 setup"
  set +u
  # shellcheck disable=SC1091
  source "$JOURNAL/mac-research/c22_env.sh" >/dev/null
  set -u
}

resolve_dir() {
  local n="${1:-}" c=""
  case "$n" in ""|*/*|*..*) die "ชื่อไม่ถูกต้อง: '$n'" ;; esac
  if [ -f "$RESEARCH/$n/$MARK" ]; then c="$RESEARCH/$n"
  else
    c="$(ls -d "$RESEARCH/$n"-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9] 2>/dev/null | sort | tail -1 || true)"
  fi
  [ -n "$c" ] && [ -f "$c/$MARK" ] || die "ไม่พบโฟลเดอร์วิจัย '$n' ที่สร้างด้วย 'new' ใต้ $RESEARCH"
  echo "$c"
}

is_locked() {  # $1 = dir
  [ -f "$1/preregister.sha256" ] && [ -f "$1/lock_time_ict.txt" ] && (cd "$1" && shasum -a 256 -c preregister.sha256 >/dev/null 2>&1)
}

need_parity() {
  "$PY" "$TOOLS" stamp-check "$STAMP" "$PARITY_DIR/parity.json" "$TTL" \
    || die "ยังไม่ผ่าน parity ในช่วง $TTL ชั่วโมงที่ผ่านมา - รัน: $0 parity"
}

cmd_help() {
  cat <<'EOF'
c22-research.sh - วิจัย C22 บน Mac (เฉพาะ Mac/box, ไม่แตะ VM และบอท live, ไม่ git commit)

  setup            ตรวจ/สร้าง venv โปรเจกต์ (logs/trade-journal/.venv-research), แพ็กเกจ, ข้อมูลราคา
  parity           รันฐาน 5751 main+hold + parity_check แล้วพิมพ์ PASS/FAIL เทียบเลขอ้างอิง
  new <ชื่อ>        สร้างโฟลเดอร์รอบใหม่ research/<ชื่อ>-<yyyymmdd> พร้อม preregister.md จากแม่แบบ
  lock <ชื่อ>       ล็อก preregister: sha256 + เวลาล็อก ICT (ล็อกซ้ำไม่ได้)
  run <ชื่อ> [arg]  รัน run.py ของรอบ (ต้อง parity ผ่านใน 12 ชม. และ preregister ล็อกแล้ว)
  judge <ชื่อ>      ตัดสิน PRIMARY ด้วยเกต + เกณฑ์ 7 ข้อ จาก results-primary.json
  status [ชื่อ]     ดูสถานะ parity (และสถานะรอบ)
EOF
}

cmd_setup() {
  info "== setup $(ict_now) ICT"
  info "python3 ระบบ: $(command -v python3 || echo ไม่มี) ($(python3 --version 2>&1 || true)) - ไม่แก้ระบบ ใช้ venv ในโปรเจกต์เท่านั้น"
  if [ ! -x "$PY" ]; then
    local base="" c
    for c in python3.13 /usr/local/bin/python3.13 /opt/homebrew/bin/python3.13; do
      if command -v "$c" >/dev/null 2>&1; then base="$(command -v "$c")"; break; fi
    done
    [ -n "$base" ] || die "ไม่พบ Python 3.13 (แพ็กเกจที่ล็อกไว้ใช้ 3.13) - ติดตั้งเองก่อน เช่น brew install python@3.13 แล้วรัน setup ใหม่"
    info "สร้าง venv ด้วย $base ที่ $VENV"
    "$base" -m venv "$VENV"
    "$PY" -m pip install -r "$REQ"
  fi
  info "venv python: $("$PY" --version 2>&1)"
  if ! "$PY" "$TOOLS" check-imports "$REQ"; then
    info "แพ็กเกจขาด/import ไม่ได้ - ติดตั้งเข้า venv โปรเจกต์จาก $REQ"
    "$PY" -m pip install -r "$REQ"
    "$PY" "$TOOLS" check-imports "$REQ" || die "import ไม่ผ่านหลังติดตั้ง (lightgbm ต้องมี libomp: brew install libomp)"
  fi
  "$PY" "$TOOLS" check-data "$JOURNAL" || die "ไฟล์ข้อมูล/สคริปต์ที่เอนจินต้องใช้ไม่ครบหรือ sha256 ไม่ตรง"
  info "SETUP OK"
}

cmd_parity() {
  info "== parity $(ict_now) ICT (ใช้เวลาหลายนาทีได้)"
  rm -f "$STAMP"          # ทำให้ตราผ่านเดิมเป็นโมฆะก่อนเริ่ม
  load_env
  cd "$PARITY_DIR"
  info "-- base main";  "$PY" base_run.py main
  info "-- base hold";  C22_DATA=hold "$PY" base_run.py hold
  info "-- parity_check"; "$PY" parity_check.py >/dev/null
  "$PY" "$TOOLS" parity-verify "$PARITY_DIR/parity.json" "$STAMP"
}

cmd_new() {
  local n="${1:-}"
  [[ "$n" =~ ^[a-z0-9][a-z0-9._-]*$ ]] || die "ชื่อต้องเป็น a-z 0-9 . _ - เท่านั้น เช่น: new my-idea"
  local d; d="$(TZ=Asia/Bangkok date +%Y%m%d)"
  local dir="$RESEARCH/$n-$d"
  [ ! -e "$dir" ] || die "มีโฟลเดอร์นี้แล้ว: $dir"
  mkdir -p "$dir"
  "$PY" "$TOOLS" new "$dir" "$n-$d" "$(ict_now) ICT (UTC+7)" "$MARK"
  info "สร้างแล้ว: $dir"
  info "ขั้นต่อไป: แก้ $dir/preregister.md ให้ครบ (ทุกช่อง [[กรอก...]]) แล้วรัน: $0 lock $n"
}

cmd_lock() {
  local dir; dir="$(resolve_dir "${1:-}")"
  [ -f "$dir/preregister.md" ] || die "ไม่มี preregister.md"
  if [ -f "$dir/preregister.sha256" ] || [ -f "$dir/lock_time_ict.txt" ]; then die "ล็อกไปแล้ว (ห้ามล็อกซ้ำ): $(cat "$dir/lock_time_ict.txt" 2>/dev/null || true)"; fi
  if ls "$dir"/results-* "$dir"/run-*.log >/dev/null 2>&1 || [ -n "$(ls -A "$dir/state" 2>/dev/null || true)" ]; then die "มีไฟล์ผล/ล็อกการรันแล้ว - ห้ามล็อกหลังเห็นผล"; fi
  if grep -q '\[\[กรอก' "$dir/preregister.md" && [ "${C22_ALLOW_PLACEHOLDER:-0}" != "1" ]; then
    die "preregister.md ยังมีช่อง [[กรอก...]] ค้างอยู่ (ตั้ง C22_ALLOW_PLACEHOLDER=1 เฉพาะตอนทดสอบสคริปต์)"
  fi
  ( cd "$dir" && shasum -a 256 preregister.md > preregister.sha256 )
  echo "$(ict_now) ICT (UTC+7)" > "$dir/lock_time_ict.txt"
  chmod a-w "$dir/preregister.md" "$dir/preregister.sha256" "$dir/lock_time_ict.txt"
  info "ล็อกแล้ว $(cat "$dir/lock_time_ict.txt")"
  info "sha256: $(cat "$dir/preregister.sha256")"
}

cmd_run() {
  local dir; dir="$(resolve_dir "${1:-}")"; shift || true
  is_locked "$dir" || die "preregister ยังไม่ล็อก หรือ sha256 ไม่ตรงไฟล์ - รัน: $0 lock <ชื่อ> (ห้ามแก้ preregister หลังล็อก)"
  [ -x "$PY" ] || die "ไม่พบ venv - รัน: $0 setup"
  need_parity
  [ -f "$dir/run.py" ] || die "ไม่มี run.py ในโฟลเดอร์รอบ"
  load_env
  cd "$dir"
  local log="run-$(TZ=Asia/Bangkok date +%Y%m%dT%H%M%S).log"
  echo "$(ict_now) ICT run.py $*" >> run-history.txt
  info "รัน run.py (log: $dir/$log)"
  "$PY" run.py "$@" 2>&1 | tee "$log"
}

cmd_judge() {
  local dir; dir="$(resolve_dir "${1:-}")"
  is_locked "$dir" || die "preregister ยังไม่ล็อกหรือ sha256 ไม่ตรง - ตัดสินไม่ได้"
  [ -f "$dir/results-primary.json" ] || { echo "ยังไม่มี $dir/results-primary.json (ดูรูปแบบที่ results-primary.json.example)"; exit 2; }
  [ -x "$PY" ] || die "ไม่พบ venv - รัน: $0 setup"
  "$PY" "$TOOLS" judge "$dir"
}

cmd_status() {
  if [ -x "$PY" ]; then "$PY" "$TOOLS" stamp-check "$STAMP" "$PARITY_DIR/parity.json" "$TTL" || true; else echo "ยังไม่มี venv (รัน setup)"; fi
  if [ -n "${1:-}" ]; then
    local dir; dir="$(resolve_dir "$1")"; echo "โฟลเดอร์: $dir"
    if is_locked "$dir"; then echo "preregister: ล็อกแล้ว $(cat "$dir/lock_time_ict.txt")"; else echo "preregister: ยังไม่ล็อก"; fi
    [ -f "$dir/results-primary.json" ] && echo "results-primary.json: มี" || echo "results-primary.json: ยังไม่มี"
  fi
}

sub="${1:-help}"; [ $# -gt 0 ] && shift || true
case "$sub" in
  setup) cmd_setup ;; parity) cmd_parity ;; new) cmd_new "$@" ;; lock) cmd_lock "$@" ;;
  run) cmd_run "$@" ;; judge) cmd_judge "$@" ;; status) cmd_status "$@" ;;
  help|-h|--help) cmd_help ;; *) cmd_help; die "ไม่รู้จักคำสั่ง: $sub" ;;
esac
