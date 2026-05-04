#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Финальный эксперимент: Влияние операции ExorLink-5 на минимизацию.
Сравниваем 3 режима:
1. Baseline: только ExorLink-4
2. D5_Aggressive: ExorLink-5 только для сокращения, Last Gasp использует D4
3. D5_Full: ExorLink-5 используется и для сокращения, и для Last Gasp
"""

import csv
import time
import random
from typing import List, Dict, Tuple

from esop_2 import Cube, esop_minimize, RunStats, simplify_cover

SEED = 42
Q = 5
OUT_CSV = "experiment_exorlink5_impact.csv"

def _random_esop(n_vars: int, n_cubes: int, rng: random.Random) -> str:
    cubes = []
    for _ in range(n_cubes):
        literals = []
        for i in range(1, n_vars + 1):
            if rng.random() < 0.6:
                neg = rng.random() < 0.5
                literals.append(f"x{i}'" if neg else f"x{i}")
        if not literals:
            literals.append("x1")
        cubes.append("".join(literals))
    return " + ".join(cubes)

def build_suite(seed: int = SEED) -> List[Dict]:
    rng = random.Random(seed)
    suite = []
    pid = 0
    # Генерируем полиномы покрупнее, чтобы D5 было где разгуляться
    for _ in range(50):
        n = rng.randint(6, 7)
        k = rng.randint(20, 50)
        suite.append({"id": pid, "n": n, "k": k, "expr": _random_esop(n, k, rng)})
        pid += 1
    return suite

def parse_esop(expr: str) -> List[Cube]:
    if not expr or expr.strip() == "0":
        return []
    return [Cube(t.strip()) for t in expr.split(" + ") if t.strip() and t.strip() != "0"]

def clone_cover(cover: List[Cube]) -> List[Cube]:
    res = []
    for c in cover:
        cc = Cube()
        cc.vars = dict(c.vars)
        res.append(cc)
    return res

def cover_to_str(cover: List[Cube]) -> str:
    return " + ".join(c.to_string() for c in cover) if cover else "0"

def run_mode(cover: List[Cube], mode_name: str, max_dist: int, use_d5_lg: bool) -> dict:
    stats = RunStats()
    t0 = time.time()
    
    # Изолированный запуск без изменения базового алгоритма
    _, final_cover = esop_minimize(
        clone_cover(cover),
        quality=Q,
        max_distance=max_dist,
        use_d5_in_last_gasp=use_d5_lg,
        stats=stats,
        do_refinement=False,
    )
    
    return {
        "mode": mode_name,
        "cubes": len(final_cover),
        "lits": sum(len(c.vars) for c in final_cover),
        "time": round(time.time() - t0, 4),
        "d4_tested": stats.groups_tested.get(4, 0),
        "d4_accepted": stats.groups_accepted.get(4, 0),
        "d5_tested": stats.groups_tested.get(5, 0),
        "d5_accepted": stats.groups_accepted.get(5, 0),
        "final_expr": cover_to_str(final_cover)
    }

def main():
    suite = build_suite(SEED)
    summary_rows = []

    print("Запуск финального эксперимента: ExorLink-4 vs ExorLink-5...\n")
    n=1
    for p in suite:
        init_cover = simplify_cover(parse_esop(p["expr"]))
        if not init_cover:
            continue
            
        N0 = len(init_cover)
        
        # Режим 1: Классика (D4)
        res_base = run_mode(init_cover, "Base_D4", max_dist=4, use_d5_lg=False)
        
        # Режим 2: D5 только в агрессивной фазе
        res_d5_agg = run_mode(init_cover, "D5_Aggressive", max_dist=5, use_d5_lg=False)
        
        # Режим 3: D5 везде (и агрессивная, и Last Gasp)
        res_d5_full = run_mode(init_cover, "D5_Full", max_dist=5, use_d5_lg=True)

        # Вычисляем дельты для понимания вклада
        lg_d5_accepted_est = res_d5_full["d5_accepted"] - res_d5_agg["d5_accepted"]

        for res in [res_base, res_d5_agg, res_d5_full]:
            row = {
                "poly_id": p["id"],
                "n_vars": p["n"],
                "N0": N0,
                "mode": res["mode"],
                "final_cubes": res["cubes"],
                "final_lits": res["lits"],
                "d4_accepted": res["d4_accepted"],
                "d5_accepted": res["d5_accepted"],
                "time_sec": res["time"]
            }
            summary_rows.append(row)
        print(n)
        # Отлавливаем примеры, где D5 победил D4
        best_d5_cubes = min(res_d5_agg["cubes"], res_d5_full["cubes"])
        if best_d5_cubes < res_base["cubes"]:
            print(f"=== НАЙДЕНО УЛУЧШЕНИЕ (Poly ID: {p['id']}, Variables: {p['n']}) ===")
            print(f"Начальное покрытие (кубов: {N0}):\n  {cover_to_str(init_cover)}\n")
            print(f"[Baseline D4] Результат (кубов: {res_base['cubes']}):\n  {res_base['final_expr']}")
            print(f"  Принято D4: {res_base['d4_accepted']}\n")
            print(f"[D5 Aggressive] Результат (кубов: {res_d5_agg['cubes']}):\n  {res_d5_agg['final_expr']}")
            print(f"  Принято D4: {res_d5_agg['d4_accepted']} | Принято D5: {res_d5_agg['d5_accepted']}\n")
            print(f"[D5 Full] Результат (кубов: {res_d5_full['cubes']}):\n  {res_d5_full['final_expr']}")
            print(f"  Принято D4: {res_d5_full['d4_accepted']} | Принято D5: {res_d5_full['d5_accepted']}")
            print(f"  (Оценочно принято D5 в Last Gasp: {lg_d5_accepted_est})\n")
            print("-" * 60)
        n+=1

    # Сохранение в CSV
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        fields = ["poly_id", "n_vars", "N0", "mode", "final_cubes", "final_lits", "d4_accepted", "d5_accepted", "time_sec"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(summary_rows)

    print(f"\nЭксперимент завершен. Данные сохранены в {OUT_CSV}")

if __name__ == "__main__":
    main()
