#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Генератор нулевых обобщённых полиномов для тестирования минимизатора.
Формат: сумма по модулю 2 мономов.
Каждый моном — произведение множителей вида:
  - x_i
  - (1 + x_i + x_i')
Порядок переменных — по возрастанию индекса.
Множитель "1" (т.е. отсутствие переменной) не выводится.
"""

import sys
import random
import itertools
from math import comb

# ----------------------------------------------------------------------
# Вспомогательные функции
# ----------------------------------------------------------------------

def factor_to_str(var_index, factor_type):
    """
    Преобразует тип множителя в строку.
    factor_type: 0 -> не выводится (единица)
                 1 -> f"x{var_index}"
                 2 -> f"(1 + x{var_index} + x{var_index}')"
    """
    if factor_type == 1:
        return f"x{var_index}"
    elif factor_type == 2:
        return f"(1 + x{var_index} + x{var_index}')"
    else:
        return ""  # factor_type == 0 -> не выводим


def monom_to_str(monom):
    """
    Преобразует моном (список типов множителей для переменных 1..n) в строку,
    пропуская множители типа 0.
    """
    parts = []
    for idx, t in enumerate(monom, start=1):
        s = factor_to_str(idx, t)
        if s:
            parts.append(s)
    return "".join(parts) if parts else "1"  # если все множители 0, то это константа 1


def poly_to_str(poly):
    """Преобразует полином (список мономов) в строку, разделяя мономы знаком '+'."""
    return " + ".join(poly)


def all_zero_monomials(n):
    """
    Генерирует все возможные нулевые обобщённые мономы для n переменных.
    Каждый моном — список из n типов (0,1,2) в порядке переменных.
    Нулевой моном содержит хотя бы один множитель типа 2.
    """
    all_combos = list(itertools.product([0,1,2], repeat=n))
    zero = [list(combo) for combo in all_combos if 2 in combo]
    return zero


def random_poly(n, k):
    """Генерирует случайный полином из k различных нулевых мономов."""
    monoms = all_zero_monomials(n)
    if k > len(monoms):
        k = len(monoms)
    chosen = random.sample(monoms, k)
    return [monom_to_str(m) for m in chosen]


def all_polys_for_n(n):
    """Генерирует все непустые полиномы для заданного n (строки)."""
    monoms = all_zero_monomials(n)
    n_monoms = len(monoms)
    for _ in range(100):
        mask = random.randint(1, (1 << n_monoms) - 1)
        poly = []
        for i in range(n_monoms):
            if mask & (1 << i):
                poly.append(monom_to_str(monoms[i]))
        yield poly_to_str(poly)


# ----------------------------------------------------------------------
# Режимы работы
# ----------------------------------------------------------------------

def mode_manual():
    """Режим 1: пользователь вводит полином вручную."""
    print("Введите полином (Enter для завершения):", file=sys.stderr)
    line = sys.stdin.readline().strip()
    if line:
        print(line)
    else:
        print("0", file=sys.stderr)


def mode_random():
    """Режим 2: генерирует один случайный полином по заданным n и k."""
    try:
        n = int(input("Введите количество переменных n: ").strip())
        k = int(input("Введите количество мономов k: ").strip())
    except Exception:
        print("Некорректный ввод.", file=sys.stderr)
        return
    poly = random_poly(n, k)
    print(poly_to_str(poly))


def mode_exhaustive():
    """Режим 3: полный перебор для n от 1 до n_max."""
    try:
        n = int(input("Введите максимальное n (1..3): ").strip())
    except Exception:
        print("Некорректный ввод.", file=sys.stderr)
        return
    if n > 3:
        print("Предупреждение: для n>3 количество комбинаций может быть огромным.", file=sys.stderr)
        answer = input("Продолжить? (y/n): ").strip().lower()
        if answer != 'y':
            return

    print(f"\n# n={n}", file=sys.stderr)
    monoms = all_zero_monomials(n)
    print(f"Всего нулевых мономов: {len(monoms)}", file=sys.stderr)
    count = 0
    for poly_str in all_polys_for_n(n):
        print(poly_str)
        count += 1
        if count % 10000 == 0:
            print(f"... {count} полиномов выведено", file=sys.stderr)
    print(f"Всего полиномов для n={n}: {count}", file=sys.stderr)


# ----------------------------------------------------------------------
# Основное меню
# ----------------------------------------------------------------------

def main():
    print("="*60, file=sys.stderr)
    print("ГЕНЕРАТОР НУЛЕВЫХ ОБОБЩЁННЫХ ПОЛИНОМОВ", file=sys.stderr)
    print("="*60, file=sys.stderr)
    print("Формат: сумма по модулю 2 мономов.", file=sys.stderr)
    print("Моном — произведение множителей вида: x_i, (1 + x_i + x_i')", file=sys.stderr)
    print("Пример: x1x2(1 + x3 + x3') + x1(1 + x2 + x2')", file=sys.stderr)
    print("="*60, file=sys.stderr)

    while True:
        print("\nВыберите режим:", file=sys.stderr)
        print("1. Ввести полином вручную", file=sys.stderr)
        print("2. Сгенерировать случайный полином (задать n и k)", file=sys.stderr)
        print("3. Сгенерировать все полиномы для n=1..N (полный перебор)", file=sys.stderr)
        print("4. Выход", file=sys.stderr)

        choice = input("Введите номер: ").strip()
        if choice == '1':
            mode_manual()
        elif choice == '2':
            mode_random()
        elif choice == '3':
            mode_exhaustive()
        elif choice == '4':
            print("Выход.", file=sys.stderr)
            break
        else:
            print("Неверный выбор.", file=sys.stderr)


import random

def random_cube(n_vars, prob_present=0.6, prob_neg=0.5):
    """
    Генерирует случайный куб от n переменных.
    prob_present – вероятность, что переменная вообще войдёт в куб.
    prob_neg – вероятность, что вошедшая переменная будет с отрицанием (при условии присутствия).
    """
    literals = []
    for i in range(1, n_vars + 1):
        if random.random() < prob_present:
            if random.random() < prob_neg:
                literals.append(f"x{i}'")
            else:
                literals.append(f"x{i}")
    if not literals:
        return "1"
    return "".join(literals)


def random_nonzero_poly(n_vars, n_cubes):
    """
    Генерирует случайный ненулевой ESOP-полином (XOR кубов).
    n_vars – число переменных,
    n_cubes – число кубов в полиноме.
    """
    cubes = [random_cube(n_vars) for _ in range(n_cubes)]
    return " + ".join(cubes)


def random_nonzero_poly_varied(n_vars, min_cubes=3, max_cubes=8):
    """
    Генерирует случайный ненулевой полином с числом кубов от min_cubes до max_cubes.
    """
    n_cubes = random.randint(min_cubes, max_cubes)
    return random_nonzero_poly(n_vars, n_cubes)


def generate_hard_zero(n, complexity=None):
    """
    Генерирует нулевой полином, который алгоритм минимизации 
    не может легко свести к 0.

    Идея: x * f + x' * f + f = 0, 
    но кубы внутри f имеют сложную структуру.
    """
    import random

    if complexity is None:
        complexity = max(3, n // 2)  # число кубов в подфункции f

    # 1. Выбираем контрольную переменную
    xi = random.randint(1, n)
    remaining_vars = [v for v in range(1, n+1) if v != xi]

    # 2. Генерируем случайную подфункцию f из complexity кубов
    def random_cube(vars_list):
        literals = []
        for v in vars_list:
            if random.random() < 0.7:          # переменная присутствует
                if random.random() < 0.5:      # отрицание?
                    literals.append(f"x{v}'")
                else:
                    literals.append(f"x{v}")
        return "".join(literals) if literals else "1"

    f_cubes = [random_cube(remaining_vars) for _ in range(complexity)]
    f_str = " + ".join(f_cubes)

    # 3. Формируем итоговый полином
    # xi * f + xi' * f + f
    term1 = f"x{xi}({f_str})"
    term2 = f"x{xi}'({f_str})"
    term3 = f_str
    return f"{term1} + {term2} + {term3}"


if __name__ == "__main__":
    main()
