"""
Эксперимент 1.1 — влияние параметра качества Q на число кубов в результате.

Для каждого тестового полинома запускаем esop_minimize с Q = 0..Q_MAX
и фиксируем число кубов и время после каждого значения Q.
Результаты сохраняются в experiment_1_1.csv.
"""

import csv
import time
import random
import os
import sys

# --- пути ---
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__))))

from esop_2 import Cube, esop_minimize

# ================================================================
# 1. ГЕНЕРАЦИЯ ТЕСТОВОГО НАБОРА
# ================================================================

def build_test_suite(seed: int = 42) -> list[dict]:
    """Возвращает список полиномов с метаданными."""
    rng = random.Random(seed)
    suite = []
    poly_id = 0

    # маленькие: 3 переменных, 3–6 кубов, 10 шт.
    for _ in range(100):
        n = rng.randint(5, 8)
        k = rng.randint(10, 50)
        expr = _random_esop(n, k, rng)
        suite.append({
            'id': poly_id,
            'category': 'small',
            'n_vars': n,
            'n_cubes_initial': k,
            'expr': expr,
        })
        poly_id += 1

    # средние: 4–5 переменных, 6–12 кубов, 10 шт.
    #for _ in range(10):
     #   n = rng.randint(6, 7)
      #  k = rng.randint(20, 35)
       # expr = _random_esop(n, k, rng)
        #suite.append({
         #   'id': poly_id,
          #  'category': 'medium',
           # 'n_vars': n,
            #'n_cubes_initial': k,
            #'expr': expr,
        #})
        #poly_id += 1

    # большие: 5–6 переменных, 15–25 кубов, 10 шт.
    #for _ in range(10):
    #    n = rng.randint(6, 7)
    #    k = rng.randint(35, 50)
    #    expr = _random_esop(n, k, rng)
    #    suite.append({
    #        'id': poly_id,
    #        'category': 'large',
    #        'n_vars': n,
    #        'n_cubes_initial': k,
    #        'expr': expr,
    #    })
    #    poly_id += 1

    return suite


def _random_esop(n_vars: int, n_cubes: int, rng: random.Random) -> str:
    """Генерирует случайный ESOP-полином."""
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


# ================================================================
# 2. ПАРСИНГ ESOP-СТРОКИ
# ================================================================

def parse_esop_string(expr: str) -> list[Cube]:
    """Разбирает строку вида 'x1x2 + x1x3' в список Cube."""
    if not expr or expr.strip() == '0':
        return []
    cubes = []
    for term in expr.split(' + '):
        term = term.strip()
        if term and term != '0':
            cubes.append(Cube(term))
    return cubes


# ================================================================
# 3. ЗАПУСК ЭКСПЕРИМЕНТА
# ================================================================

Q_MAX     = 10
TIMEOUT   = 60          # секунд — мягкий лимит на один запуск
CSV_OUT   = "experiment_1_1.csv"
SUITE_SEED = 42


def run_experiment():
    suite = build_test_suite(seed=SUITE_SEED)

    print(f"Тестовый набор: {len(suite)} полиномов")
    print(f"Q_MAX={Q_MAX}, TIMEOUT={TIMEOUT}s")
    print(f"Результаты -> {CSV_OUT}\n")

    fieldnames = [
        'poly_id', 'category', 'n_vars', 'n_cubes_initial',
        'q', 'cubes', 'literals', 'elapsed',
    ]

    with open(CSV_OUT, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for poly in suite:
            pid   = poly['id']
            cat   = poly['category']
            nv    = poly['n_vars']
            nki   = poly['n_cubes_initial']
            expr  = poly['expr']
            print(f"[{pid:02d}] {cat:6s} | n={nv} k={nki} | {expr[:60]}...")

            initial_cubes = parse_esop_string(expr)
            if not initial_cubes:
                print("  -> пустое покрытие, пропускаем")
                continue

            cubes_q0 = None
            cubes_qmax = None

            for q_val in range(Q_MAX + 1):
                # Создаём свежую копию исходного покрытия
                cover_copy = []
                for c in initial_cubes:
                    new_cube = Cube()
                    new_cube.vars = dict(c.vars)
                    cover_copy.append(new_cube)

                start = time.time()
                try:
                    # Запуск минимизации с quality=q_val и без финального refinement
                    final_cover = esop_minimize(
                        cover_copy,
                        quality=q_val,
                        #do_refinement=False
                    )
                except Exception as e:
                    print(f"  Ошибка при Q={q_val}: {e}")
                    final_cover = cover_copy   # fallback

                elapsed = time.time() - start
                cubes = len(final_cover)
                literals = sum(len(c.vars) for c in final_cover)

                if q_val == 0:
                    cubes_q0 = cubes
                cubes_qmax = cubes

                writer.writerow({
                    'poly_id': pid,
                    'category': cat,
                    'n_vars': nv,
                    'n_cubes_initial': nki,
                    'q': q_val,
                    'cubes': cubes,
                    'literals': literals,
                    'elapsed': round(elapsed, 4),
                })

            print(f"  -> начальное: {len(initial_cubes)} кубов, "
                  f"Q=0: {cubes_q0} кубов, Q={Q_MAX}: {cubes_qmax} кубов")

    print(f"\nГотово. Данные сохранены в {CSV_OUT}")

        # Анализ: найти полиномы, у которых увеличение Q уменьшало число кубов
    print("\n=== ПОЛИНОМЫ С УЛУЧШЕНИЕМ ПРИ УВЕЛИЧЕНИИ Q (Q >= 1) ===")
    
    # Собираем данные из CSV
    improvements = {}  # {poly_id: [(q_from, q_to, cubes_before, cubes_after), ...]}
    
    with open(CSV_OUT, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    
    # Группируем по poly_id
    poly_data = {}
    for row in rows:
        pid = int(row['poly_id'])
        q = int(row['q'])
        cubes = int(row['cubes'])
        if pid not in poly_data:
            poly_data[pid] = {}
        poly_data[pid][q] = cubes
    
    # Ищем улучшения (начиная с Q=1)
    for pid in sorted(poly_data.keys()):
        data = poly_data[pid]
        improvements[pid] = []
        for q in range(1, Q_MAX):  # начинаем с 1, а не с 0
            if q in data and (q + 1) in data:
                before = data[q]
                after = data[q + 1]
                if after < before:
                    improvements[pid].append((q, q + 1, before, after))
    
    # Выводим результаты
    found_any = False
    for pid in sorted(improvements.keys()):
        if improvements[pid]:
            found_any = True
            poly_info = next((p for p in suite if p['id'] == pid), None)
            if poly_info:
                print(f"\nID={pid:02d} | n={poly_info['n_vars']} | начальных кубов={poly_info['n_cubes_initial']}")
                print(f"  Выражение: {poly_info['expr'][:80]}...")
                for q_from, q_to, before, after in improvements[pid]:
                    print(f"  Q={q_from} → Q={q_to}: {before} кубов → {after} кубов (уменьшение на {before - after})")
    
    if not found_any:
        print("\nНет полиномов с улучшением при увеличении Q >= 1")
    
    print(f"\nГотово. Данные сохранены в {CSV_OUT}")


# ================================================================
# 4. ТОЧКА ВХОДА
# ================================================================

if __name__ == "__main__":
    run_experiment()
