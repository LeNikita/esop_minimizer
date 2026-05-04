#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Эксперимент 1: Зависимость времени минимизации от n и фактического числа кубов l 
после раскрытия скобок для нулевых полиномов.
"""

import sys
import os
import time
import csv
from collections import defaultdict

# Добавляем текущую папку в путь для импорта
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


# Если expand находится в другом файле (например, input.py), оставьте этот импорт.
# Если он в файле run.py, замените "input" на "run"
try:
    from input import expand
except ImportError:
    # Запасной вариант на случай проблем с импортом, если expand лежит в файле со статистикой
    from run import expand


# ==================== СБОР МЕТРИК ====================

def collect_metrics(n_values, tests_per_point=20, quality=5, timeout_sec=30.0,
                    output_csv="time_on_zer_polinomials.csv"):
    """
    n_values – список n.
    Для каждого n генерируется tests_per_point нулевых полиномов со случайным
    числом мономов k в диапазоне [3, 70] (через generator.random_poly).
    """
    import random
    data = defaultdict(lambda: defaultdict(lambda: {"times": [], "successes": 0}))
    global_total = 0
    global_success = 0

    with open(output_csv, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(['n', 'complexity_k', 'actual_l', 'initial_cover',
                         'minimized_cover', 'status', 'time_sec'])

        for n in n_values:
            monoms = generator.all_zero_monomials(n)
            max_k = len(monoms)
            local_successes = 0

            for test_idx in range(tests_per_point):
                # случайная сложность k
                k = random.randint(3, 70)
                if k > max_k:
                    k = max_k
                poly = generator.random_poly(n, k)        # список мономов
                expr = generator.poly_to_str(poly)        # строка полинома

                try:
                    expanded = expand(expr)
                except Exception as e:
                    continue

                if expanded == "0" or not expanded:
                    actual_l = 0
                else:
                    actual_l = len(expanded.split(' + '))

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

            print(f"  n={n}: {tests_per_point} тестов, успешно {local_successes}")

    return data, global_total, global_success


# ==================== ПОСТРОЕНИЕ ГРАФИКОВ ====================

def plot_time_vs_l(data, n_values, output_file="experiment_1_time_vs_l.png"):
    """Строит график зависимости времени от числа кубов (l) для разных n."""
    import matplotlib.pyplot as plt
    
    fig, ax = plt.subplots(figsize=(10, 6))
    colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b']
    
    for idx, n in enumerate(n_values):
        if n not in data: continue
        
        xs = sorted(data[n].keys())
        ys = [sum(data[n][l]["times"]) / len(data[n][l]["times"]) for l in xs]
            
        if xs:
            ax.plot(xs, ys, 'o-', color=colors[idx % len(colors)], linewidth=2, markersize=6, label=f'n={n}')

    ax.set_xlabel('Фактическое число кубов (l)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Среднее время минимизации (сек)', fontsize=12, fontweight='bold')
    ax.set_title('Зависимость времени от длины полинома (l)', fontsize=14, fontweight='bold')
    ax.legend(fontsize=10, loc='upper left')
    ax.grid(True, alpha=0.3, linestyle='--')
    
    plt.tight_layout()
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"График (Время от l) сохранён: {output_file}")
    plt.close() # Закрываем фигуру, чтобы не было наложения


def plot_time_vs_n(data, n_values, output_file="experiment_1_time_vs_n.png"):
    """Строит график зависимости среднего времени от числа переменных (n)."""
    import matplotlib.pyplot as plt
    
    fig, ax = plt.subplots(figsize=(8, 6))
    
    xs = []
    ys = []
    
    # Собираем общее среднее время для каждого n по всем сгенерированным полиномам
    for n in n_values:
        if n not in data: continue
        all_times = []
        for l in data[n].values():
            all_times.extend(l["times"])
        
        if all_times:
            xs.append(n)
            ys.append(sum(all_times) / len(all_times))
            
    if xs:
        ax.plot(xs, ys, 's-', color='#d62728', linewidth=2.5, markersize=8)
        
        # Добавляем текстовые подписи значений над точками
        for i, txt in enumerate(ys):
            ax.annotate(f"{txt:.4f}", (xs[i], ys[i]), textcoords="offset points", xytext=(0,10), ha='center')

    ax.set_xlabel('Число переменных (n)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Общее среднее время (сек)', fontsize=12, fontweight='bold')
    ax.set_title('Зависимость времени минимизации от числа переменных (n)', fontsize=14, fontweight='bold')
    
    # Чтобы ось X показывала только целые числа (n)
    ax.set_xticks(xs)
    ax.grid(True, alpha=0.3, linestyle='--')
    
    plt.tight_layout()
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"График (Время от n) сохранён: {output_file}")
    plt.close()


# ==================== ТАБЛИЦА РЕЗУЛЬТАТОВ ====================

def print_table(data, n_values):
    print("\n" + "=" * 80)
    print("ДЕТАЛИЗИРОВАННАЯ ТАБЛИЦА РЕЗУЛЬТАТОВ")
    print("=" * 80)
    
    header = f"{'n':<5} | {'Факт. l':<10} | {'Ср. время (с)':<15} | {'Успех / Всего':<15}"
    print(header)
    print("-" * len(header))
    
    for n in n_values:
        if n not in data: continue
        for l in sorted(data[n].keys()):
            times = data[n][l]["times"]
            avg_time = sum(times) / len(times)
            successes = data[n][l]["successes"]
            total = len(times)
            print(f"{n:<5} | {l:<10} | {avg_time:<15.4f} | {successes}/{total:<13}")


# ==================== СОХРАНЕНИЕ СТАТИСТИКИ В CSV ====================

def save_summary_csv(data, n_values, csv_file="experiment_1_summary.csv"):
    with open(csv_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['n', 'actual_l', 'avg_time', 'min_time', 'max_time', 'successes', 'total_tests', 'success_rate'])
        
        for n in n_values:
            if n not in data: continue
            for l in sorted(data[n].keys()):
                times = data[n][l]["times"]
                avg = sum(times) / len(times)
                min_t = min(times)
                max_t = max(times)
                s = data[n][l]["successes"]
                total = len(times)
                rate = s / total if total > 0 else 0
                writer.writerow([n, l, f"{avg:.6f}", f"{min_t:.6f}", f"{max_t:.6f}", s, total, f"{rate:.4f}"])
    print(f"Сводка сохранена в {csv_file}")


# ==================== ГЛАВНАЯ ФУНКЦИЯ ====================

def main():
    print("=" * 80)
    print("ЭКСПЕРИМЕНТ 1")
    print("Зависимость времени минимизации от n и фактического числа кубов l")
    print("(нулевые обобщённые полиномы)")
    print("=" * 80)
    
    n_values = [3, 4, 5, 6, 7, 8, 10, 12]
    # k_values теперь контролирует генератор, l будет вычислено динамически
    #k_values = [3, 5, 7, 10, 15, 20, 30, 50, 70, 100]
    tests_per_point = 100
    quality = 5
    timeout_sec = 30.0

    print(f"\nПараметры запуска:")
    print(f"  n: {n_values}")
    print(f"  k (исх. множителей)")
    print(f"  тестов на точку: {tests_per_point}")
    
    print("\n--- Сбор метрик ---")
    data, global_total, global_success = collect_metrics(n_values, tests_per_point,
                                                         quality, timeout_sec)
    
    print_table(data, n_values)
    save_summary_csv(data, n_values)
    
    print("\n--- Построение графиков ---")
    try:
        plot_time_vs_l(data, n_values)
        plot_time_vs_n(data, n_values)
    except Exception as e:
        print(f"Графики не построены (ошибка или отсутствие matplotlib): {e}")
        
    # ИТОГОВАЯ СТАТИСТИКА
    print("\n" + "=" * 80)
    print("ИТОГОВАЯ СТАТИСТИКА ПРИВЕДЕНИЯ К 0")
    print("=" * 80)
    print(f"Всего проведено тестов (после генерации): {global_total}")
    print(f"Успешно сведено к 0 (нулевому покрытию):  {global_success}")
    if global_total > 0:
        rate = (global_success / global_total) * 100
        print(f"Процент успешной аннуляции:               {rate:.2f}%")
    else:
        print("Тестов не проведено.")
    print("=" * 80)

if __name__ == "__main__":
    main()
