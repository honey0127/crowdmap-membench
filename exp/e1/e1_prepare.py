#!/usr/bin/env python3
"""e1_prepare.py — E1용 창 파일(G2W3) 생성. 정책 계산은 g2_prepare.prepare_window를 그대로 부른다(재학습 없음).

  python exp/e1/e1_prepare.py --traces DIR --workers FILE --sched DIR --out DIR --expect N [--limit K]
--traces가 있으면 일정(sched)을 먼저 만든다(run_sealed_v2.sh와 같은 명령). 창 하나라도 실패하면 멈춘다.
run_e1.sh가 부른다. held-out 자료에 직접 실행하지 않는다.
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in ("exp/v2dev/g2", "exp/v2dev/g1", "."):
    sys.path.insert(0, str(ROOT / p))

import g1_common as G  # noqa: E402  (numpy보다 먼저)
import numpy as np  # noqa: E402
import g2_prepare as P  # noqa: E402
from g2_common import write_window  # noqa: E402

KEYS = ("b cap W_cal U W_fb mD g h r ts dec_mask te_mask pos D0 X_rule rule_ne rule_edges_flat grid "
        "T_base T_rule T_rb T_ai T_ai_fb T_c3 R_MiB H_MiB").split()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--traces")
    ap.add_argument("--workers", required=True)
    ap.add_argument("--sched", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--expect", type=int, required=True)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    rows = [l.split() for l in open(a.workers) if l.strip()]
    if len(rows) != a.expect or len({r[0] for r in rows}) != a.expect:
        raise SystemExit(f"창 목록이 {a.expect}개가 아니다: {len(rows)}")
    rows = rows[:a.limit]
    sched, out = Path(a.sched), Path(a.out)
    sched.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.glob("*.bin")):
        raise SystemExit(f"창 파일이 이미 있다: {out} (덮어쓰지 않는다)")
    if a.traces:
        for r in rows:
            subprocess.run([sys.executable, str(ROOT / "traces.py"), "schedule", "--in", f"{a.traces}/{r[0]}.csv",
                            "--out", str(sched / f"{r[0]}.csv"), "--workers", r[1]],
                           check=True, stdout=subprocess.DEVNULL)
        print(f"일정 {len(rows)}개 생성", flush=True)

    pe, p2, p3, _ = G.research_modules()
    import ailearn as al
    import policysim as ps
    cfg = G.read_json(G.REPO / "exp/frozen.json")
    man = G.load_manifest(G.G1_DIR)
    gm, tm = man["build"]["P1b"]["grid"], man["compile"]["P1b"]["table"]
    G.check_sha(G.REPO / gm["path"], gm["sha256"], "P1b 격자")
    G.check_sha(G.REPO / tm["path"], tm["sha256"], "P1b 조회표")
    grid = G.grid_from_json(G.read_json(G.REPO / gm["path"]))
    table = np.load(G.REPO / tm["path"], allow_pickle=False)
    K = G.knots(pe)
    for i, r in enumerate(rows, 1):
        d = P.prepare_window(str(sched / f"{r[0]}.csv"), pe, p2, p3, al, ps, cfg, grid, table, K)
        write_window(str(out / f"{r[0]}.bin"), d["n"], d["G_r"], len(d["grid"]), d["rule_n_rf"], *[d[k] for k in KEYS])
        if i % 50 == 0 or i == len(rows):
            print(f"  창 {i}/{len(rows)}", flush=True)


if __name__ == "__main__":
    main()
