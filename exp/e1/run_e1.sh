#!/usr/bin/env bash
# run_e1.sh — E1 실행 (계획: docs/prereg-e1.md)
#   ./exp/e1/run_e1.sh smoke     개발 5창으로 동작 확인
#   ./exp/e1/run_e1.sh dev       개발 420창 재측정 + 공식 결정 체크섬 확인
#   ./exp/e1/run_e1.sh heldout   405창. 태그 prereg-e1을 푸시한 뒤에만 돈다
# 환경 변수: PY(파이썬), CPU(고정할 코어, 기본 1)
set -euo pipefail
cd "$(dirname "$0")/../.."
MODE=${1:-}; CPU=${CPU:-1}
PY=${PY:-$HOME/.venvs/membench-g1/bin/python}
[ -x "$(command -v "$PY")" ] || { echo "파이썬이 없다: $PY (PY=... 로 지정한다)" >&2; exit 1; }
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
E=exp/e1; G2=exp/v2dev/g2; D=exp/v2dev/daypool; S=exp/sealed_v2/day; MODEL=$G2/p1b_model.bin; O=$E/out/$MODE
FROZEN="$E/e1_harness.cpp $E/e1_prepare.py $E/e1_analyze.py $E/run_e1.sh docs/prereg-e1.md"
OFFICIAL="rule=b2bb4067b5354578 orig=ba240bd4f8369334 inc=ba240bd4f8369334"

case "$MODE" in smoke|dev|heldout) ;; *) sed -n 2,7p "$0"; exit 1 ;; esac
if [ "$MODE" = heldout ]; then
  T=$(git rev-parse -q --verify 'refs/tags/prereg-e1^{commit}') || { echo "태그 prereg-e1이 없다. 계획을 커밋하고 태그를 푸시한 뒤 실행한다" >&2; exit 8; }
  git diff --quiet "$T" -- $FROZEN *.py exp/v2dev/g1 $G2/g2_prepare.py $G2/g2_common.py $MODEL exp/frozen.json || { echo "계획이나 코드가 태그와 다르다" >&2; exit 8; }
  for f in $FROZEN; do git cat-file -e "$T:$f" 2>/dev/null || { echo "태그에 없는 파일: $f" >&2; exit 8; }; done
  R=$(git ls-remote --tags origin 'refs/tags/prereg-e1' 'refs/tags/prereg-e1^{}' | awk '{print $1}')
  echo "$R" | grep -qx "$T" || { echo "GitHub의 태그 prereg-e1이 이 커밋이 아니다. 먼저 푸시한다" >&2; exit 8; }
  grep "sealed_v2/day/" exp/sealed_v2/SHA256SUMS.txt | sha256sum -c --quiet - || { echo "입력 지문이 다르다" >&2; exit 6; }
fi
[ ! -e "$O/cpu.done" ] || { echo "이미 끝난 실행이 있다: $O (덮어쓰지 않는다)" >&2; exit 1; }
mkdir -p "$O"
{ echo "date: $(date -Iseconds)"; echo "git: $(git rev-parse HEAD) dirty=$(git status --porcelain -uno | wc -l)"; uname -r
  grep -m1 "model name" /proc/cpuinfo; g++ --version | head -1; "$PY" -V; echo "cpu: $CPU"; sha256sum $FROZEN "$MODEL" 2>/dev/null || true; } > "$O/env.txt"
g++ -O2 -std=c++17 -Wall -Wextra -Wno-unused-parameter -Wno-unused-function -o $E/e1_harness $E/e1_harness.cpp -lrt

case "$MODE" in
  smoke) W=$O/windows; N=5; REPS=6; LIST=$D/windows.csv
         rm -rf "$W"; mkdir -p "$W"; ls $G2/windows/*.bin | sort | head -5 | xargs -I{} cp {} "$W/" ;;
  dev)   W=$G2/windows; N=420; REPS=6; LIST=$D/windows.csv ;;
  heldout) W=$O/windows; N=405; REPS=6; LIST=$S/windows_day.csv
         rm -rf "$W"
         "$PY" $E/e1_prepare.py --traces $S/traces --workers $S/workers.txt --sched "$O/sched" --out "$W" --expect $N ;;
esac
[ "$(ls "$W"/*.bin | wc -l)" -eq $N ] || { echo "창 파일이 ${N}개가 아니다: $W" >&2; exit 1; }
taskset -c "$CPU" $E/e1_harness "$W" "$MODEL" "$O/e1" $REPS 2>&1 | tee "$O/run.log"
if [ "$MODE" = dev ] && ! grep -q "$OFFICIAL" "$O/run.log"; then echo "결정 체크섬이 공식 측정과 다르다. 이 결과를 쓰지 않는다" >&2; exit 3; fi
touch "$O/cpu.done"
"$PY" $E/e1_analyze.py "$O/e1" --windows $LIST --expect $N --reps $REPS $([ "$MODE" = heldout ] && echo --heldout) | tee "$O/summary.txt"
