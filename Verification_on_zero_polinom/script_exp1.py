"""
Эксперимент 1:
Зависимость времени минимизации от n и фактического числа кубов l
после раскрытия скобок для нулевых обобщённых полиномов.
"""

import sys
import os
import time
import csv
import random
from collections import defaultdict

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__))))

try:
    from esop_2 import minimize_expression
    HAS_ESOP = True
except ImportError:
    HAS_ESOP = False
    print("ОШИБКА: Модуль esop_2 не найден.")
    sys.exit(1)

try:
    import generator
    HAS_GEN = True
except ImportError:
    HAS_GEN = False
    print("ОШИБКА: Модуль generator не найден.")
    sys.exit(1)

try:
    from input import expand
    HAS_EXPAND = True
except ImportError:
    HAS_EXPAND = False
    print("ОШИБКА: Модуль expand не найден.")
    sys.exit(1)


def generate_polys_for_n(n, max_samples=100):
    """
    Возвращает список строковых представлений нулевых обобщённых полиномов,
    зависящих от ВСЕХ n переменных, но не более max_samples.
    """
    monoms = generator.all_zero_monomials(n)
    num_monoms = len(monoms)

    var_sets = [
        frozenset(idx for idx, val in enumerate(m, start=1) if val != 0)
        for m in monoms
    ]
    all_vars = frozenset(range(1, n + 1))

    def covers_all_vars_by_indices(indices):
        """Проверяет, покрывают ли выбранные мономы все n переменных."""
        union: set = set()
        for i in indices:
            union |= var_sets[i]
            if len(union) == n:
                return True
        return False

    print(f"  Всего нулевых мономов: {num_monoms}")
    print(f"  (Фильтр: полином должен содержать все {n} переменных)")

    chosen_subsets: list[list[int]] = []

    FULL_ENUM_THRESHOLD = 20
    if num_monoms <= FULL_ENUM_THRESHOLD:
        total_possible = (1 << num_monoms) - 1
        print(f"  Непустых подмножеств (без фильтра): {total_possible}")

        allowed: list[list[int]] = []
        for mask in range(1, total_possible + 1):
            indices = [i for i in range(num_monoms) if mask & (1 << i)]
            if covers_all_vars_by_indices(indices):
                allowed.append(indices)

        print(f"  Допустимых полиномов (с фильтром): {len(allowed)}")

        if len(allowed) <= max_samples:
            chosen_subsets = allowed
        else:
            chosen_subsets = random.sample(allowed, max_samples)

    else:
        print(f"  Число мономов велико ({num_monoms}), используется случайная выборка.")

        k_min = max(1, n)
        k_max = min(num_monoms, 100)

        seen: set[tuple[int, ...]] = set()
        max_attempts = max_samples * 50

        for _ in range(max_attempts):
            if len(chosen_subsets) >= max_samples:
                break
            k = random.randint(k_min, k_max)
            print(k)
            indices = tuple(sorted(random.sample(range(num_monoms), k)))
            if indices in seen:
                continue
            if covers_all_vars_by_indices(indices):
                chosen_subsets.append(list(indices))
                seen.add(indices)

        if len(chosen_subsets) < max_samples:
            print(f"  Предупреждение: удалось сгенерировать только "
                  f"{len(chosen_subsets)} полиномов за {max_attempts} попыток.")

    polys = [
        generator.poly_to_str([generator.monom_to_str(monoms[i]) for i in indices])
        for indices in chosen_subsets
    ]

    total_display = (
        str((1 << num_monoms) - 1)
        if num_monoms <= FULL_ENUM_THRESHOLD
        else f"2^{num_monoms} - 1 (огромное)"
    )
    return polys, total_display, len(polys)


def collect_metrics(n_values, quality=5, timeout_sec=30.0,
                    output_csv="time_on_zer_polinomials.csv"):
    """
    Для каждого n генерирует нулевые обобщённые полиномы
    (все, если их <=100, иначе 100 случайных).
    """
    data = defaultdict(lambda: defaultdict(lambda: {"times": [], "successes": 0}))
    global_total = 0
    global_success = 0

    with open(output_csv, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(['n', 'complexity_k', 'actual_l', 'initial_cover',
                         'minimized_cover', 'status', 'time_sec'])

        for n in n_values:
            polys, total_possible, limit = generate_polys_for_n(n, max_samples=100)
            print(f"\nn={n}: всего нулевых мономов {len(generator.all_zero_monomials(n))}, "
                  f"максимально возможных полиномов {total_possible}, "
                  f"тестируется {limit}")
            local_successes = 0

            for expr in polys:
                try:
                    expanded = expand(expr)
                except Exception as e:
                    print(f"  Ошибка раскрытия полинома: {e}")
                    continue

                if expanded == "0" or not expanded:
                    actual_l = 0
                else:
                    actual_l = len(expanded.split(' + '))

                k = expr.count('+') + 1

                start = time.time()
                try:
                    minimized = minimize_expression(expanded, quality=quality)
                    elapsed = time.time() - start
                    success = (minimized == "0" or minimized == "")
                except Exception as e:
                    elapsed = time.time() - start
                    minimized = f"ERROR: {e}"
                    success = False

                data[n][actual_l]["times"].append(elapsed)
                global_total += 1
                if success:
                    data[n][actual_l]["successes"] += 1
                    local_successes += 1
                    global_success += 1

                writer.writerow([n, k, actual_l, expanded, minimized,
                                 "SUCCESS" if success else "FAIL", f"{elapsed:.6f}"])
                csvfile.flush()

            print(f"  Успешно сведено к 0: {local_successes} из {limit}")

    return data, global_total, global_success


def plot_time_vs_l(data, n_values, output_file="experiment_1_time_vs_l.png"):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(10,6))
    colors = ['#1f77b4','#ff7f0e','#2ca02c','#d62728','#9467bd','#8c564b']
    for idx, n in enumerate(n_values):
        if n not in data: continue
        xs = sorted(data[n].keys())
        ys = [sum(data[n][l]["times"])/len(data[n][l]["times"]) for l in xs]
        if xs:
            ax.plot(xs, ys, 'o-', color=colors[idx%len(colors)], linewidth=2, markersize=6, label=f'n={n}')
    ax.set_xlabel('Фактическое число кубов (l)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Среднее время минимизации (сек)', fontsize=12, fontweight='bold')
    ax.set_title('Зависимость времени от длины полинома (l)', fontsize=14, fontweight='bold')
    ax.legend()
    ax.grid(alpha=0.3, linestyle='--')
    plt.tight_layout()
    plt.savefig(output_file, dpi=150)
    plt.close()
    print(f"График (Время от l) сохранён: {output_file}")

def plot_time_vs_n(data, n_values, output_file="experiment_1_time_vs_n.png"):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8,6))
    xs, ys = [], []
    for n in n_values:
        if n not in data: continue
        all_times = []
        for l in data[n].values():
            all_times.extend(l["times"])
        if all_times:
            xs.append(n)
            ys.append(sum(all_times)/len(all_times))
    if xs:
        ax.plot(xs, ys, 's-', color='#d62728', linewidth=2.5, markersize=8)
        for i, txt in enumerate(ys):
            ax.annotate(f"{txt:.4f}", (xs[i], ys[i]), textcoords="offset points", xytext=(0,10), ha='center')
    ax.set_xlabel('Число переменных (n)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Общее среднее время (сек)', fontsize=12, fontweight='bold')
    ax.set_title('Зависимость времени минимизации от числа переменных (n)', fontsize=14, fontweight='bold')
    ax.set_xticks(xs)
    ax.grid(alpha=0.3, linestyle='--')
    plt.tight_layout()
    plt.savefig(output_file, dpi=150)
    plt.close()
    print(f"График (Время от n) сохранён: {output_file}")

def print_table(data, n_values):
    print("\n" + "="*80)
    print("ДЕТАЛИЗИРОВАННАЯ ТАБЛИЦА РЕЗУЛЬТАТОВ")
    print("="*80)
    header = f"{'n':<5} | {'Факт. l':<10} | {'Ср. время (с)':<15} | {'Успех / Всего':<15}"
    print(header)
    print("-"*len(header))
    for n in n_values:
        if n not in data: continue
        for l in sorted(data[n].keys()):
            times = data[n][l]["times"]
            avg_time = sum(times)/len(times)
            successes = data[n][l]["successes"]
            total = len(times)
            print(f"{n:<5} | {l:<10} | {avg_time:<15.4f} | {successes}/{total:<13}")

def save_summary_csv(data, n_values, csv_file="experiment_1_summary.csv"):
    with open(csv_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['n','actual_l','avg_time','min_time','max_time','successes','total_tests','success_rate'])
        for n in n_values:
            if n not in data: continue
            for l in sorted(data[n].keys()):
                times = data[n][l]["times"]
                avg = sum(times)/len(times)
                min_t = min(times)
                max_t = max(times)
                s = data[n][l]["successes"]
                total = len(times)
                rate = s/total if total>0 else 0
                writer.writerow([n, l, f"{avg:.6f}", f"{min_t:.6f}", f"{max_t:.6f}", s, total, f"{rate:.4f}"])
    print(f"Сводка сохранена в {csv_file}")

def main():
    print("="*80)
    print("ЭКСПЕРИМЕНТ 1 (обновлённый)")
    print("Зависимость времени минимизации от n и фактического числа кубов l")
    print("(нулевые обобщённые полиномы)")
    print("="*80)

    n_values = [1, 2, 4, 6, 8, 10, 12]
    quality = 5
    timeout_sec = 30.0

    print("\n--- Сбор метрик ---")
    data, global_total, global_success = collect_metrics(
        n_values, quality=quality, timeout_sec=timeout_sec
    )

    print_table(data, n_values)
    save_summary_csv(data, n_values)

    print("\n--- Построение графиков ---")
    try:
        plot_time_vs_l(data, n_values)
        plot_time_vs_n(data, n_values)
    except Exception as e:
        print(f"Графики не построены (ошибка или отсутствие matplotlib): {e}")

    print("\n" + "="*80)
    print("ИТОГОВАЯ СТАТИСТИКА ПРИВЕДЕНИЯ К 0")
    print("="*80)
    print(f"Всего проведено тестов: {global_total}")
    print(f"Успешно сведено к 0:   {global_success}")
    if global_total > 0:
        rate = global_success / global_total * 100
        print(f"Процент успешной аннуляции: {rate:.2f}%")
    else:
        print("Тестов не проведено.")
    print("="*80)

if __name__ == "__main__":
    main()
