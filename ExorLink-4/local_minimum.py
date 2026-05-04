#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Эксперимент: локальные минимумы в aggressive-стратегии и выход из них через Last Gasp.
Логика алгоритма сохранена на 100%. Мы просто замеряем покрытие до и после связки LG -> Aggressive.
"""

import csv
import random
import time
from typing import Dict, List, Tuple

import esop_2 as esop

SEED = 42
QUALITY = 5
OUT_SUMMARY = "experiment_local_minima_summary.csv"


def _random_esop(n_vars: int, n_cubes: int, rng: random.Random) -> str:
    cubes: List[str] = []
    for _ in range(n_cubes):
        literals: List[str] = []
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

    for _ in range(100):
        n = rng.randint(6, 8)
        k = rng.randint(20, 50)
        suite.append({"id": pid, "cat": "small", "n": n, "k": k, "expr": _random_esop(n, k, rng)})
        pid += 1

    return suite


def parse_esop(expr: str) -> List[esop.Cube]:
    expr = (expr or "").strip()
    if not expr or expr == "0":
        return []
    out: List[esop.Cube] = []
    for t in expr.split(" + "):
        t = t.strip()
        if t and t != "0":
            out.append(esop.Cube(t))
    return out


def cover_metrics(cover: List[esop.Cube]) -> Tuple[int, int]:
    return len(cover), sum(len(c.vars) for c in cover)


def tracked_esop_minimize(initial_cover: List[esop.Cube], quality: int = 5) -> Tuple[List[esop.Cube], esop.RunStats, int, int, int]:
    """
    Оригинальный цикл минимизации, но со встроенными "шпионами" для отслеживания
    успешных выходов из локальных минимумов.
    """
    manager = esop.CoverManager(esop.simplify_cover(initial_cover))
    stats = esop.RunStats()
    Q = max(0, int(quality))
    
    total_lg_triggers = 0      # Сколько раз Last_Gasp что-то применил (совершил reshape или уменьшил)
    direct_lg_reductions = 0   # Сколько раз сам Last_Gasp напрямую уменьшил число кубов
    successful_escapes = 0     # Сколько раз связка Last_Gasp -> Aggressive вывела из минимума

    while Q > 0:
        manager.reset_cube_pairs()
        outer_seen = set()
        improved_outer = True
        
        while improved_outer:
            fp = tuple(sorted(c.signature for c in manager.current_cover()))
            if fp in outer_seen:
                break
            outer_seen.add(fp)

            # 1. Погружаемся в локальный минимум (естественное исчерпание aggressive)
            improved_inner = True
            while improved_inner:
                improved_inner = esop.aggressive_minimization(manager, stats=stats)

            # ЗАМЕР 1: Мы на дне локального минимума
            N_local_min = len(manager.current_cover())

            # 2. Применяем Last Gasp
            improved_outer = esop.last_gasp_minimization(manager, stats=stats)
            N_after_lg = len(manager.current_cover())

            if improved_outer:
                total_lg_triggers += 1
                if N_after_lg < N_local_min:
                    direct_lg_reductions += 1

                # 3. Подглядываем: вывел ли нас Last Gasp из минимума?
                # Мы сразу запускаем Aggressive. Это не ломает флоу алгоритма, 
                # так как следующая итерация внешнего цикла всё равно началась бы с него.
                improved_inner_escape = True
                while improved_inner_escape:
                    improved_inner_escape = esop.aggressive_minimization(manager, stats=stats)

                # ЗАМЕР 2: Смотрим, удалось ли агрессивному циклу съесть кубы после решейпа LG
                N_after_escape = len(manager.current_cover())
                if N_after_escape < N_local_min:
                    successful_escapes += 1

        Q -= 1

    # Финальная шлифовка литеров (вне циклов качества)
    manager.reset_cube_pairs()
    esop.refinement_minimization(manager)
    return manager.current_cover(), stats, total_lg_triggers, successful_escapes, direct_lg_reductions


def main() -> None:
    suite = build_suite(SEED)
    summary_rows = []

    for p in suite:
        start = time.time()
        init_cover = esop.simplify_cover(parse_esop(p["expr"]))
        if not init_cover:
            continue

        N0, L0 = cover_metrics(init_cover)

        # Запускаем отслеживаемую минимизацию
        final_cover, stats, lg_triggers, escapes, direct_red = tracked_esop_minimize(init_cover, QUALITY)
        
        N_final, L_final = cover_metrics(final_cover)

        ex4_pairs = stats.pairs_considered.get(4, 0)
        ex4_groups_tested = stats.groups_tested.get(4, 0)
        ex4_accepted = stats.groups_accepted.get(4, 0)
        ex4_accept_rate = (ex4_accepted / ex4_groups_tested) if ex4_groups_tested else 0.0

        summary_rows.append(
            {
                "poly_id": p["id"],
                "category": p["cat"],
                "n_vars": p["n"],
                "n_cubes_initial": p["k"],
                "N0": N0,
                "L0": L0,
                "N_final": N_final,
                "L_final": L_final,
                "lg_triggers": lg_triggers,
                "direct_lg_reductions": direct_red,
                "successful_escapes": escapes,
                "ex4_pairs_considered": ex4_pairs,
                "ex4_groups_tested": ex4_groups_tested,
                "ex4_groups_accepted": ex4_accepted,
                "ex4_accept_rate": round(ex4_accept_rate, 6),
                "elapsed_sec": round(time.time() - start, 4),
            }
        )

        print(
            f"[{p['id']:02d}] n={p['n']} k={p['k']} | "
            f"Кубы: {N0} -> {N_final} | "
            f"LG триггеров: {lg_triggers}, прямых сокращений: {direct_red}, успешных побегов: {escapes} | "
            f"EX4 tested={ex4_groups_tested} accepted={ex4_accepted}"
        )

    with open(OUT_SUMMARY, "w", newline="", encoding="utf-8") as f:
        fields = [
            "poly_id", "category", "n_vars", "n_cubes_initial",
            "N0", "L0", "N_final", "L_final",
            "lg_triggers", "direct_lg_reductions", "successful_escapes",
            "ex4_pairs_considered", "ex4_groups_tested", "ex4_groups_accepted",
            "ex4_accept_rate", "elapsed_sec",
        ]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(summary_rows)

    total = len(summary_rows)
    any_escape_cnt = sum(1 for r in summary_rows if r["successful_escapes"] > 0 or r["direct_lg_reductions"] > 0)
    
    print("\nГотово.")
    print(f"Файл сохранен: {OUT_SUMMARY}")
    print(f"Полиномов, где Last Gasp помог уменьшить покрытие: {any_escape_cnt} из {total}")


if __name__ == "__main__":
    main()
