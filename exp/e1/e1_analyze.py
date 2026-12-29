#!/usr/bin/env python3
"""e1_analyze.py — E1 집계와 판정 (계획: docs/prereg-e1.md). 표준 라이브러리 + numpy만 쓴다.

  python exp/e1/e1_analyze.py PREFIX --windows CSV --expect N [--heldout] [--reps 6]
PREFIX_values.csv, PREFIX_cpu.csv를 읽고 표준 출력에 보고한다. 입력이 불완전하면 판정 없이 종료 코드 2로 끝난다.
"""
import argparse
import csv
import re
import sys

import numpy as np

C_MS, TSTAR, B, SEED, USD_S = 0.2818, 2.6, 20000, 20261230, 0.04048 / 3600


def stop(msg):
    print(f"판정 중단: {msg}")
    sys.exit(2)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prefix")
    ap.add_argument("--windows", required=True, help="fano10 열이 있는 창 목록")
    ap.add_argument("--expect", type=int, required=True)
    ap.add_argument("--reps", type=int, default=6)
    ap.add_argument("--heldout", action="store_true")
    a = ap.parse_args()
    val = sorted(csv.DictReader(open(a.prefix + "_values.csv")), key=lambda r: r["trace"])
    names = [r["trace"] for r in val]
    ix = {n: i for i, n in enumerate(names)}
    N = len(names)
    if N != a.expect or len(ix) != N:
        stop(f"창 {N}개 (기대 {a.expect})")
    if any(r["match"] != "1" for r in val):
        stop("결정 불일치 창이 있다")
    meta = {r["name"]: r for r in csv.DictReader(open(a.windows))}
    if not set(names) <= set(meta) or (len(meta) != N and a.heldout):
        stop("창 목록이 다르다")
    P = ("rule", "orig", "inc")
    cpu, ai = np.full((3, a.reps, N), np.nan), np.full((3, a.reps, N), np.nan)
    for r in csv.DictReader(open(a.prefix + "_cpu.csv")):
        k = P.index(r["path"]), int(r["rep"]) - 1, ix[r["trace"]]
        if not np.isnan(cpu[k]):
            stop("중복 측정")
        cpu[k], ai[k] = int(r["cpu_ns"]) / 1e6, int(r["ai_ns"]) / 1e6
    if np.isnan(cpu).any():
        stop("빠진 측정이 있다")
    f = lambda k: np.array([float(r[k]) for r in val])
    V = {s: C_MS * (f(f"R_rule_{s}") - f(f"R_c3_{s}") + (f(f"H_rule_{s}") - f(f"H_c3_{s}")) / TSTAR) for s in ("va", "te")}
    Vall = V["va"] + V["te"]
    hour = [re.match(r"(.+)_h(\d+)$", n).groups() for n in names]
    day = np.array([f"{s}_d{int(h) // 24:03d}" for s, h in hour])
    week = np.array([f"{s}_w{int(h) // 168:02d}" for s, h in hour])

    def cl(x, unit):
        u, inv = np.unique(unit, return_inverse=True)
        t = np.bincount(inv, weights=x)
        s = t[np.random.default_rng(SEED).integers(0, len(u), (B, len(u)))].sum(1)
        return np.percentile(s, [2.5, 97.5]), int((t > 0).sum()), len(u), dict(zip(u, t))

    kind = "held-out" if a.heldout else "개발(판정이 아니다)"
    print(f"E1 결과: {kind}, 창 {N}개, 날 {len(set(day))}개, 반복 {a.reps}회")
    print(f"결정: 시험 {int(f('n_te').sum()):,}, 검증+시험 {int(f('n_dec').sum()):,}, 조회 {int(f('n_lookup').sum()):,}")
    print(f"V(시뮬): 검증 {V['va'].sum():.1f} + 시험 {V['te'].sum():.1f} = {Vall.sum():.1f} ms")
    cr = C_MS * sum((f(f"R_rule_{s}") + f(f"H_rule_{s}") / TSTAR).sum() for s in ("va", "te"))
    rule = cpu[0].sum(1)
    print(f"규칙의 모델 비용 {cr / 1e3:.1f} CPU-s(V는 {Vall.sum() / cr * 100:.2f}%), 규칙 경로 CPU {rule.mean() / 1e3:.3f} s")
    out = {}
    for p, nm in ((1, "원본"), (2, "증분")):
        dI = cpu[p] - cpu[0]
        tot = dI.sum(1)
        Gr = Vall.sum() - tot
        g = Vall - dI.mean(0)
        (lo, hi), pos, nd, per = cl(g, day)
        (wl, wh), wp, nw, _ = cl(g, week)
        out[p] = (Gr, lo, hi)
        print(f"\n[{nm}] dI(실측) 평균 {tot.mean():.1f} ms, SD {tot.std(ddof=1):.1f}, 회차 {np.round(tot, 1).tolist()}, 규칙 CPU의 {tot.mean() / rule.mean() * 100:.1f}%")
        print(f"  C3 전용 구간을 직접 잰 값(참고) {ai[p].sum(1).mean():.1f} ms, SD {ai[p].sum(1).std(ddof=1):.1f}")
        print(f"  G(검증+시험) 평균 {Gr.mean():+.1f} ms, 회차 {np.round(Gr, 1).tolist()}")
        print(f"  날 부트스트랩 95% 구간 [{lo:+.1f}, {hi:+.1f}], 양수인 날 {pos}/{nd}; 주 블록 [{wl:+.1f}, {wh:+.1f}], 양수 {wp}/{nw}")
        print(f"  양수인 창 {int((g > 0).sum())}/{N}; 참고: 이득을 시험 구간만 세면 G {V['te'].sum() - tot.mean():+.1f} ms")
        if p == 2:
            print("  날별 G(ms): " + ", ".join(f"{k} {v:+.1f}" for k, v in per.items()))
    d = (cpu[1] - cpu[2]).sum(1)
    print(f"\n증분화로 줄어든 dI: 평균 {d.mean():.1f} ms, 회차 {np.round(d, 1).tolist()}")
    fano = np.array([float(meta[n]["fano10"]) for n in names])
    q = np.quantile(fano, [1 / 3, 2 / 3])
    b = np.digitize(fano, q)
    gi = Vall - (cpu[2] - cpu[0]).mean(0)
    print("버스트(fano10) 삼분위: " + ", ".join(f"{t} V {Vall[b == i].sum():.0f} / G증분 {gi[b == i].sum():+.0f} ms" for i, t in enumerate(("낮음", "중간", "높음"))))
    if a.heldout:
        Gr, lo, hi = out[2]
        ok1, ok2 = bool((Gr > 0).all()), bool(lo > 0)
        v = "충족" if ok1 and ok2 else ("미충족: 순손실" if hi < 0 else "미확정")
        print(f"\n판정: {v} (회차 모두 G > 0: {ok1}, 95% 하한 > 0: {ok2})")


if __name__ == "__main__":
    main()
