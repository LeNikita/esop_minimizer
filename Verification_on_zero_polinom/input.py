import sys
import importlib.util
import os
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from esop_2 import minimize_expression
    HAS_ESOP = True
except ImportError:
    HAS_ESOP = False
    print("Модуль esop_minimizer не найден. Работаем без минимизации.")

try:
    import generator
    HAS_GEN = True
except ImportError:
    HAS_GEN = False
    print("Модуль generator не найден. Генерация полиномов недоступна.")


# ========== СТАТИСТИКА ==========
class Statistics:
    def __init__(self, filename="statistics.txt"):
        self.filename = filename
        self.total = 0
        self.success = 0
        self.fail = 0
        self.timeout = 0
        self.start_time = None
        self._init_file()

    def _init_file(self):
        with open(self.filename, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("СТАТИСТИКА ТЕСТИРОВАНИЯ МИНИМИЗАЦИИ НУЛЕВЫХ ПОЛИНОМОВ\n")
            f.write("="*80 + "\n")
            f.write(f"Начало: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"ESOP минимизатор: {'Доступен' if HAS_ESOP else 'НЕ ДОСТУПЕН'}\n")
            f.write("="*80 + "\n\n")

    def log_test(self, expr, expanded, initial_cover_str, minimized, success, time_taken, error_msg=None, is_timeout=False):
        self.total += 1
        if success:
            self.success += 1
        else:
            self.fail += 1
            if is_timeout:
                self.timeout += 1

        with open(self.filename, 'a', encoding='utf-8') as f:
            f.write(f"\n{'='*60}\n")
            f.write(f"Тест #{self.total}\n")
            f.write(f"Время: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Исходный полином: {expr}\n")
            f.write(f"После раскрытия: {expanded}\n")
            f.write(f"Начальное покрытие: {initial_cover_str}\n")
            f.write(f"После минимизации: {minimized if minimized else 'None'}\n")
            f.write(f"Статус: {'УСПЕШНО' if success else 'НЕУСПЕШНО'}\n")
            if not success:
                if is_timeout:
                    f.write("Причина: ТАЙМАУТ (превышено время выполнения)\n")
                elif error_msg:
                    f.write(f"Причина: {error_msg}\n")
                else:
                    f.write("Причина: выражение не сведено к 0\n")
            f.write(f"Время выполнения: {time_taken:.3f} сек\n")

            if success:
                f.write("ВЫВОД: выражение успешно сведено к 0\n")
            else:
                if minimized and minimized != "0":
                    cube_count = len(minimized.split(' + ')) if minimized else 0
                    f.write(f"Осталось кубов после минимизации: {cube_count}\n")
            f.write(f"{'='*60}\n")

    def log_batch_start(self, batch_name):
        with open(self.filename, 'a', encoding='utf-8') as f:
            f.write(f"\n\n{'#'*80}\n")
            f.write(f"НАЧАЛО ПАРТИИ: {batch_name}\n")
            f.write(f"Время: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'#'*80}\n")

    def log_batch_end(self, batch_name):
        with open(self.filename, 'a', encoding='utf-8') as f:
            f.write(f"\n{'#'*80}\n")
            f.write(f"ОКОНЧАНИЕ ПАРТИИ: {batch_name}\n")
            f.write(f"Всего тестов: {self.total}\n")
            f.write(f"Успешно: {self.success}\n")
            f.write(f"Неудачно: {self.fail}\n")
            f.write(f"Таймаутов: {self.timeout}\n")
            f.write(f"Успешность: {self.success/self.total*100:.1f}%\n" if self.total > 0 else "0%\n")
            f.write(f"{'#'*80}\n")

    def close(self):
        with open(self.filename, 'a', encoding='utf-8') as f:
            f.write(f"\n\n{'='*80}\n")
            f.write(f"ИТОГОВАЯ СТАТИСТИКА\n")
            f.write(f"Всего тестов: {self.total}\n")
            f.write(f"Успешно: {self.success}\n")
            f.write(f"Неудачно: {self.fail}\n")
            f.write(f"Таймаутов: {self.timeout}\n")
            f.write(f"Успешность: {self.success/self.total*100:.1f}%\n" if self.total > 0 else "0%\n")
            f.write(f"Завершение: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("="*80 + "\n")


stats = Statistics()

DEFAULT_TIMEOUT = 30


def parse_product(s):
    factors = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == '1':
            factors.append('1')
            i += 1
        elif ch == 'x':
            j = i + 1
            while j < n and s[j].isdigit():
                j += 1
            num = int(s[i+1:j])
            neg = False
            if j < n and s[j] == "'":
                neg = True
                j += 1
            factors.append(('x', num, neg))
            i = j
        elif ch == '(':
            j = i + 1
            level = 1
            while j < n:
                if s[j] == '(': level += 1
                elif s[j] == ')':
                    level -= 1
                    if level == 0: break
                j += 1
            
            inner = s[i+1:j]
            # Вместо простого сплита, мы рекурсивно парсим ESOP внутри скобок
            # Для простоты: представим сумму мономов как список списков факторов
            sum_of_monoms = []
            for t_str in inner.split('+'):
                if not t_str: continue
                # Каждый терм внутри — это моном (произведение факторов)
                monom_factors = parse_product(t_str) 
                sum_of_monoms.append(monom_factors)
            
            factors.append(sum_of_monoms)
            i = j + 1
        else:
            raise ValueError(f"Неожиданный символ: {ch}")
    return factors


def multiply_monom_by_factor(monom, factor):
    """
    Умножает один моном (frozenset) на множитель factor.
    Возвращает список мономов-результатов (может быть пустым, если получился 0).
    """
    if factor == '1':
        return [monom]
    if isinstance(factor, tuple) and factor[0] == 'x':
        idx, neg = factor[1], factor[2]
        # ищем переменную с таким индексом в мономе
        for (i, n) in monom:
            if i == idx:
                if n == neg:
                    # идемпотентность: оставляем тот же моном
                    return [monom]
                # противоречие: x * x' = 0
                return []
        # переменной нет, добавляем
        new_monom = monom.union({(idx, neg)})
        return [new_monom]
    if isinstance(factor, list):
        results = []
        for sub_monom_factors in factor:
            # sub_monom_factors теперь — это список (напр. [x1, x3])
            current_results = [monom]
            for f in sub_monom_factors:
                new_gen = []
                for m in current_results:
                    new_gen.extend(multiply_monom_by_factor(m, f))
                current_results = new_gen
            results.extend(current_results)
        return results
    raise ValueError(f"Неизвестный множитель: {factor}")


def multiply_dict(monoms_dict, factor):
    """
    Умножает словарь мономов (с четностью) на множитель.
    Возвращает новый словарь с четностью по модулю 2.
    """
    new_dict = {}
    for monom, cnt in monoms_dict.items():
        if cnt % 2 == 0:
            continue
        results = multiply_monom_by_factor(monom, factor)
        for res in results:
            new_dict[res] = new_dict.get(res, 0) ^ 1
    return new_dict


def monom_to_str(monom):
    """Преобразует моном (frozenset пар (индекс, отрицание)) в строку."""
    if not monom:
        return "1"
    items = sorted(monom, key=lambda x: x[0])  # сортируем по индексу
    s = ""
    for idx, neg in items:
        s += f"x{idx}"
        if neg:
            s += "'"
    return s


def expand(expression):
    s = expression.replace(" ", "")
    # разбиваем на слагаемые по '+' вне скобок
    terms = []
    start = 0
    level = 0
    for i, ch in enumerate(s):
        if ch == '(':
            level += 1
        elif ch == ')':
            level -= 1
        elif ch == '+' and level == 0:
            terms.append(s[start:i])
            start = i + 1
    terms.append(s[start:])

    # общий результат
    result = {}
    for term in terms:
        if not term:
            continue
        factors = parse_product(term)
        # вычисляем мономы для этого слагаемого
        monoms = {frozenset(): 1}
        for f in factors:
            monoms = multiply_dict(monoms, f)
        # добавляем в общий результат с XOR
        for m, cnt in monoms.items():
            if cnt % 2:
                result[m] = result.get(m, 0) ^ 1

    # формируем вывод
    output = []
    for m, cnt in result.items():
        if cnt:
            output.append(monom_to_str(m))
    if not output:
        return "0"
    output.sort()  # лексикографическая сортировка
    return " + ".join(output)


def get_expression_from_user():
    """Получить выражение от пользователя (вручную)."""
    print("Введите полином (Enter для завершения):")
    line = sys.stdin.readline().strip()
    return line


def get_expression_from_generator():
    """Получить случайно сгенерированный полином."""
    if not HAS_GEN:
        print("Генератор недоступен.")
        return None
    try:
        n = int(input("Введите количество переменных n: ").strip())
        k = int(input("Введите количество мономов k: ").strip())
    except Exception:
        print("Некорректный ввод.")
        return None
    poly = generator.random_poly(n, k)
    return generator.poly_to_str(poly)


def get_nonzero_expression_from_generator():
    """Получить случайный ненулевой полином."""
    if not HAS_GEN:
        print("Генератор недоступен.")
        return None
    try:
        n = int(input("Введите количество переменных n: ").strip())
        k = int(input("Введите количество кубов k: ").strip())
    except Exception:
        print("Некорректный ввод.")
        return None
    expr = generator.random_nonzero_poly(n, k)
    return expr


def get_all_polys_from_generator():
    """Генератор всех полиномов для n=1..N (полный перебор)."""
    if not HAS_GEN:
        print("Генератор недоступен.")
        return
    try:
        n = int(input("Введите максимальное n (1..3): ").strip())
    except Exception:
        print("Некорректный ввод.")
        return
    if n > 3:
        print("Предупреждение: для n>3 количество комбинаций может быть огромным.")
        ans = input("Продолжить? (y/n): ").strip().lower()
        if ans != 'y':
            return

    print(f"\n# n={n}")
    monoms = generator.all_zero_monomials(n)
    print(f"Всего нулевых мономов: {len(monoms)}")
    count = 0
    for poly_str in generator.all_polys_for_n(n):
        yield poly_str
        count += 1
        if count % 10000 == 0:
            print(f"... {count} полиномов выведено")
    print(f"Всего полиномов для n={n}: {count}")


def process_expression(expr, timeout_sec):
    """Обработать выражение: раскрыть скобки и минимизировать с таймаутом."""
    if not expr:
        return

    # Время раскрытия скобок НЕ учитывается в таймауте
    error_msg = None
    success = False
    minimized = None
    is_timeout = False
    expanded = None
    initial_cover_str = None

    try:
        expanded = expand(expr)
    except Exception as e:
        error_msg = f"Ошибка раскрытия: {e}"
        expanded = "ОШИБКА"
        minimized = "ОШИБКА"
        success = False
        time_taken = 0
        
        stats.log_test(expr, expanded, initial_cover_str, minimized, success, time_taken, error_msg, is_timeout)
        
        print(f"После раскрытия скобок: {expanded}")
        print(f"✗ НЕУСПЕШНО - {error_msg if error_msg else 'не сведено к 0'}")
        return success

    if HAS_ESOP:
        try:
            # Засекаем время ТОЛЬКО перед минимизацией
            minimization_start = time.time()
            
            minimized = minimize_expression(
                expanded, 
                quality=5, 
                #timeout_sec=timeout_sec,
                #global_start_time=minimization_start  # передаём точку отсчёта
            )
            
            # Проверяем таймаут
            elapsed = time.time() - minimization_start
            if timeout_sec is not None and elapsed > timeout_sec:
                is_timeout = True
                error_msg = f"Превышен таймаут ({timeout_sec} сек)"
                success = False
            else:
                # Проверяем, сведено ли выражение к 0
                is_zero = (minimized == "0" or minimized == "")
                success = is_zero
                if not is_zero:
                    error_msg = "Выражение не сведено к 0"
                    
        except Exception as e:
            elapsed = time.time() - minimization_start if 'minimization_start' in locals() else 0
            if timeout_sec is not None and elapsed > timeout_sec:
                is_timeout = True
                error_msg = f"Превышен таймаут ({timeout_sec} сек)"
            else:
                error_msg = str(e)
            success = False
            minimized = expanded
    else:
        # Без минимизатора проверяем, был ли исходный полином нулевым
        is_zero_original = (expanded == "0")
        success = is_zero_original
        minimized = expanded
        if not is_zero_original:
            error_msg = "Минимизатор недоступен, исходное выражение не равно 0"
        elapsed = 0

    time_taken = elapsed if 'elapsed' in locals() else time.time() - minimization_start if 'minimization_start' in locals() else 0

    # Логируем в файл
    stats.log_test(expr, expanded, initial_cover_str, minimized, success, time_taken, error_msg, is_timeout)

    if HAS_ESOP:
        if is_timeout:
            print(f"! Таймаут ({timeout_sec} сек) при минимизации - НЕУСПЕШНО")
        elif success:
            print(f"После минимизации: {minimized}")
            print("✓ УСПЕШНО - выражение сведено к 0!")
        else:
            print(f"После минимизации: {minimized}")
            print(f"✗ НЕУСПЕШНО - {error_msg if error_msg else 'не сведено к 0'}")
    else:
        if success:
            print(f"{expanded} - УСПЕШНО (исходный полином = 0)")
        else:
            print(f"{expanded} - НЕУСПЕШНО (не равен 0)")

    return success


def main():
    print("="*60)
    print("РАСКРЫТИЕ СКОБОК И МИНИМИЗАЦИЯ ОБОБЩЁННЫХ ПОЛИНОМОВ")
    print("="*60)
    print(f"Статистика сохраняется в файл: {stats.filename}")

    timeout_sec = DEFAULT_TIMEOUT
    print(f"Таймаут по умолчанию: {timeout_sec} сек. Можно изменить в настройках.")

    while True:
        print("\nВыберите источник полинома:")
        print("1. Ввести полином вручную")
        if HAS_GEN:
            print("2. Сгенерировать случайный полином (задать n и k)")
            print("3. Сгенерировать все полиномы для n=1..N (полный перебор)")
        print("4. Показать статистику")
        print("5. Настроить таймаут")
        print("6. График зависимостей")
        print("7. Выход")
        print("8. Ненулевые")

        choice = input("Введите номер: ").strip()

        if choice == '1':
            expr = get_expression_from_user()
            if expr:
                process_expression(expr, timeout_sec)

        elif choice == '2' and HAS_GEN:
            expr = get_expression_from_generator()
            if expr:
                process_expression(expr, timeout_sec)

        elif choice == '3' and HAS_GEN:
            stats.log_batch_start("ПОЛНЫЙ ПЕРЕБОР")
            print("Генерация всех полиномов...")
            for expr in get_all_polys_from_generator():
                print(f"\n--- Полином: {expr}")
                process_expression(expr, timeout_sec)
                print("-"*60)
            stats.log_batch_end("ПОЛНЫЙ ПЕРЕБОР")

        elif choice == '4':
            print(f"\nСтатистика:")
            print(f"  Всего тестов: {stats.total}")
            print(f"  Успешно: {stats.success}")
            print(f"  Неудачно: {stats.fail}")
            print(f"  Таймаутов: {stats.timeout}")
            if stats.total > 0:
                print(f"  Успешность: {stats.success/stats.total*100:.1f}%")
            print(f"  Файл статистики: {stats.filename}")

        elif choice == '5':
            try:
                new_timeout = float(input("Введите таймаут в секундах (0 = без таймаута): ").strip())
                if new_timeout < 0:
                    print("Таймаут не может быть отрицательным.")
                else:
                    timeout_sec = new_timeout if new_timeout > 0 else None
                    print(f"Таймаут установлен: {timeout_sec if timeout_sec else 'без лимита'}")
            except ValueError:
                print("Некорректный ввод.")

        elif choice == '6':
            print("Сбор метрик для эксперимента 1...")
            results = batch_test_for_experiment_1()
            print("Готово. Данные в experiment_1_data.csv")

        elif choice == '7':
            stats.close()
            print("Выход.")
            break
            
        elif choice == '8' and HAS_GEN:   # или '3', если перенумеруете
            expr = get_nonzero_expression_from_generator()
            if expr:
                process_expression(expr, timeout_sec)

        else:
            print("Неверный выбор.")


if __name__ == "__main__":
    main()
