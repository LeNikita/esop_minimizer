#!/usr/bin/env python3
# -*- coding: utf-8 -*-
 
import itertools
import re
import sys
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, Iterator, List, Optional, Set, Tuple
from enum import Enum
#from dd import bdd
 
@lru_cache(maxsize=500_000)
def _distance_sig(sig1: Tuple[Tuple[int, int], ...], sig2: Tuple[Tuple[int, int], ...]) -> int:
    """Кэшированное вычисление расстояния между кубами с ранней остановкой при 5.
    """
    if sig1 == sig2:
        return 0
    d1 = dict(sig1)
    d2 = dict(sig2)
    all_vars = set(d1) | set(d2)
    dist = 0
    for v in all_vars:
        if d1.get(v) != d2.get(v):
            dist += 1
            if dist >= 5:
                return 5
    return dist
 
class Cube:
    """Куб как словарь {индекс_переменной: полярность}.
    Полярность: 0 — положительная, 1 — отрицательная.
    """
 
    __slots__ = ("vars", "_hash", "_signature")
 
    def __init__(self, literals: Optional[str] = None):
        self.vars: Dict[int, int] = {}
        self._hash: Optional[int] = None
        self._signature: Optional[Tuple[Tuple[int, int], ...]] = None
        if literals and literals != "1":
            i = 0
            n = len(literals)
            while i < n:
                if literals[i] in ("x", "X"):
                    i += 1
                    num_str = ""
                    while i < n and literals[i].isdigit():
                        num_str += literals[i]
                        i += 1
                    if not num_str:
                        continue
                    var_idx = int(num_str)
                    neg = False
                    if i < n and literals[i] == "'":
                        neg = True
                        i += 1
                    self.vars[var_idx] = 1 if neg else 0
                else:
                    i += 1
 
    def to_string(self) -> str:
        """Преобразует куб обратно в строку вида 'x1x2'x3'."""
        if not self.vars:
            return "1"
        return "".join(
            f"x{idx}" if pol == 0 else f"x{idx}'"
            for idx, pol in sorted(self.vars.items())
        )
 
    def distance_to(self, other: "Cube") -> int:
        """Вычисляет расстояние между кубами через кэшированную функцию."""
        return _distance_sig(self.signature, other.signature)
 
    def __hash__(self) -> int:
        """Хэш куба для использования в множествах и словарях."""
        if self._hash is None:
            self._hash = hash(frozenset(self.vars.items()))
        return self._hash
 
    def __eq__(self, other: object) -> bool:
        """Два куба равны, если их словари переменных совпадают."""
        return isinstance(other, Cube) and self.vars == other.vars
 
    @property
    def signature(self) -> Tuple[Tuple[int, int], ...]:
        """Каноническое представление куба для кэширования."""
        if self._signature is None:
            self._signature = tuple(sorted(self.vars.items()))
        return self._signature
 
def _state(c: Cube, v: int):
    """Возвращает состояние переменной v в кубе c: None (отсутствует), 0 или 1."""
    return c.vars.get(v)  # None / 0 / 1
 
def _distance1_exorlink(c1: Cube, c2: Cube) -> Cube:
    """ExorLink для расстояния 1: два куба → один куб (Предложение 2)."""
    new_vars: Dict[int, int] = {}
    common = set(c1.vars) & set(c2.vars)
    for v in common:
        if c1.vars[v] == c2.vars[v]:
            new_vars[v] = c1.vars[v]
    diff_vars = set(c1.vars) ^ set(c2.vars)
    for v in diff_vars:
        if v in c1.vars:
            new_vars[v] = 1 - c1.vars[v]
        else:
            new_vars[v] = 1 - c2.vars[v]
    res = Cube()
    res.vars = new_vars
    return res
 
def _cube_with_state_change(src: Cube, var: int, target_state):
    """Создаёт копию куба src, в которой переменная var получает состояние target_state.
    target_state: None (удалить переменную), 0 или 1.
    """
    c = Cube()
    c.vars = dict(src.vars)
    if target_state is None:
        c.vars.pop(var, None)
    else:
        c.vars[var] = target_state
    return c
 
def exorlink_groups(c1: Cube, c2: Cube, dist: int) -> Iterator[List[Cube]]:
    """Генератор групп ExorLink
    """
    if dist in (2, 3, 4):
        all_vars = sorted(set(c1.vars) | set(c2.vars))
        diff_vars = [v for v in all_vars if _state(c1, v) != _state(c2, v)]
        k = len(diff_vars)
        if k != dist:
            return
 
        for perm in itertools.permutations(diff_vars):
            path = [c1]
            cur = c1
            for v in perm:
                cur = _cube_with_state_change(cur, v, _state(c2, v))
                path.append(cur)
 
            group: List[Cube] = []
            ok = True
            for i in range(k):
                a, b = path[i], path[i + 1]
                if a.distance_to(b) != 1:
                    ok = False
                    break
                group.append(_distance1_exorlink(a, b))
 
            if ok:
                yield group
 
def simplify_cover(cover: List[Cube]) -> List[Cube]:
    """Приводит покрытие к минимальной форме относительно расстояний 0 и 1
    (Предложения 1 и 2).
 
    Инкрементальная вставка: каждый куб немедленно проверяется на
    аннуляцию (расстояние 0) и слияние (расстояние 1).
    """
    seq = list(cover)
    cur: List[Cube] = []
    sig_to_idx: Dict[Tuple[Tuple[int, int], ...], int] = {}
 
    def _remove_at(idx: int) -> None:
        """Удаляет куб по индексу и обновляет обратный словарь."""
        old = cur.pop(idx)
        sig_to_idx.pop(old.signature, None)
        for i in range(idx, len(cur)):
            sig_to_idx[cur[i].signature] = i
 
    for cube0 in seq:
        cube = cube0
        while True:
            sig = cube.signature
 
            # Проверка на аннуляцию: если куб с такой сигнатурой уже есть — удаляем оба
            if sig in sig_to_idx:
                _remove_at(sig_to_idx[sig])
                cube = None
                break

            # Проверка на слияние: ищем первый куб на расстоянии 1
            merge_idx = None
            for i, existing in enumerate(cur):
                if cube.distance_to(existing) == 1:
                    merge_idx = i
                    break
            if merge_idx is not None:
                other = cur[merge_idx]
                _remove_at(merge_idx)
                cube = _distance1_exorlink(cube, other)
                continue
 
            # Если ни аннуляции, ни слияния — добавляем куб
            sig_to_idx[sig] = len(cur)
            cur.append(cube)
            break
 
        if cube is None:
            continue
 
    return cur
 
@dataclass(frozen=True)
class Pair:
    """Пара кубов-кандидатов для ExorLink-преобразования."""
    id1: int
    id2: int
 
class CoverManager:
    """Менеджер покрытия и очередей пар-кандидатов для расстояний 2/3/4.
    """
 
    def __init__(self, initial_cover: List[Cube]):
        self.cover_dict: Dict[int, Cube] = {}          # id → куб
        self.next_id = 0                                # следующий свободный id
        self.free_ids: List[int] = []                   # освободившиеся id
        self.queues: Dict[int, deque] = {2: deque(), 3: deque(), 4: deque()}  # очереди пар
        self.sig_to_id: Dict[Tuple[Tuple[int, int], ...], int] = {}  # сигнатура → id
        self.pair_sig_seen: Dict[int, set] = {2: set(), 3: set(), 4: set()}  # фильтр дубликатов
        self.set_cover(initial_cover)
 
    def set_cover(self, cubes: List[Cube]) -> None:
        """Полная перезагрузка покрытия."""
        self.cover_dict.clear()
        self.sig_to_id.clear()
        self.next_id = 0
        self.free_ids.clear()
        for q in self.queues.values():
            q.clear()
        for s in self.pair_sig_seen.values():
            s.clear()
        for c in simplify_cover(cubes):
            self.cover_dict[self.next_id] = c
            self.sig_to_id[c.signature] = self.next_id
            self.next_id += 1
 
    def current_cover(self) -> List[Cube]:
        """Возвращает все кубы покрытия в порядке возрастания id."""
        return [self.cover_dict[i] for i in sorted(self.cover_dict.keys())]
 
    def reset_cube_pairs(self) -> None:
        """ResetCubePairs(Cover) из Fig. 2: перестраивает ВСЕ очереди пар.
        """
        for q in self.queues.values():
            q.clear()
        for s in self.pair_sig_seen.values():
            s.clear()
        ids = sorted(self.cover_dict.keys())
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                id1, id2 = ids[i], ids[j]
                c1 = self.cover_dict[id1]
                c2 = self.cover_dict[id2]
                d = c1.distance_to(c2)
                if d in (2, 3, 4):
                    psig = (
                        (c1.signature, c2.signature)
                        if c1.signature <= c2.signature
                        else (c2.signature, c1.signature)
                    )
                    if psig not in self.pair_sig_seen[d]:
                        self.pair_sig_seen[d].add(psig)
                        self.queues[d].append(Pair(id1, id2))
 
    def reset_dist4_pairs(self) -> None:
        """Перестраивает ТОЛЬКО очередь пар расстояния 4 из текущего покрытия.
 
        Вызывается функцией last_gasp_minimization, чтобы получить свежий
        взгляд на покрытие после агрессивной фазы. Очищает pair_sig_seen[4],
        чтобы пары, отклонённые в агрессивной фазе, были пересмотрены —
        покрытие изменилось, и их результат теперь может быть другим.
        """
        self.queues[4].clear()
        self.pair_sig_seen[4].clear()
        ids = sorted(self.cover_dict.keys())
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                id1, id2 = ids[i], ids[j]
                c1 = self.cover_dict[id1]
                c2 = self.cover_dict[id2]
                if c1.distance_to(c2) == 4:
                    psig = (
                        (c1.signature, c2.signature)
                        if c1.signature <= c2.signature
                        else (c2.signature, c1.signature)
                    )
                    if psig not in self.pair_sig_seen[4]:
                        self.pair_sig_seen[4].add(psig)
                        self.queues[4].append(Pair(id1, id2))
 
    def is_valid_pair(self, p: Pair) -> bool:
        """Проверяет, что оба куба пары всё ещё существуют в покрытии."""
        return p.id1 in self.cover_dict and p.id2 in self.cover_dict
 
    def _remove_id(self, cid: int) -> None:
        """Удаляет куб с заданным id из покрытия."""
        c = self.cover_dict.pop(cid, None)
        if c is None:
            return
        if self.sig_to_id.get(c.signature) == cid:
            self.sig_to_id.pop(c.signature, None)
        self.free_ids.append(cid)
 
    def _enqueue_pairs_for_new_id(self, new_id: int) -> None:
        """Добавляет в очереди все пары нового куба с существующими.
 
        Раздел 7: результаты тестирования расстояний для принятых кубов
        сохраняются, чтобы не пересчитывать всё с нуля после каждого шага.
        """
        c = self.cover_dict[new_id]
        for oid in sorted(self.cover_dict.keys()):
            if oid == new_id:
                continue
            other = self.cover_dict[oid]
            d = c.distance_to(other)
            if d in (2, 3, 4):
                a, b = (oid, new_id) if oid < new_id else (new_id, oid)
                psig = (
                    (c.signature, other.signature)
                    if c.signature <= other.signature
                    else (other.signature, c.signature)
                )
                if psig in self.pair_sig_seen[d]:
                    continue
                self.pair_sig_seen[d].add(psig)
                self.queues[d].append(Pair(a, b))
 
    def _insert_cube_reduced(self, cube0: Cube) -> None:
        """Вставляет куб, поддерживая приведённую форму покрытия (расстояния 0 и 1)."""
        cube = cube0
        while True:
            sig = cube.signature
 
            # Аннуляция: куб с такой сигнатурой уже есть — удаляем оба
            existing_id = self.sig_to_id.get(sig)
            if existing_id is not None and existing_id in self.cover_dict:
                self._remove_id(existing_id)
                return
 
            # Слияние: ищем куб на расстоянии 1 (первый найденный по id)
            merge_id = None
            for oid in sorted(self.cover_dict.keys()):
                if cube.distance_to(self.cover_dict[oid]) == 1:
                    merge_id = oid
                    break
            if merge_id is not None:
                other = self.cover_dict[merge_id]
                self._remove_id(merge_id)
                cube = _distance1_exorlink(cube, other)
                continue
 
            # Добавляем куб
            if self.free_ids:
                new_id = self.free_ids.pop()
            else:
                new_id = self.next_id
                self.next_id += 1
            self.cover_dict[new_id] = cube
            self.sig_to_id[sig] = new_id
            self._enqueue_pairs_for_new_id(new_id)
            return
 
    def apply_exorlink_group(self, p: Pair, group: List[Cube]) -> None:
        """Применяет принятое ExorLink-преобразование: удаляет пару и вставляет группу."""
        self._remove_id(p.id1)
        self._remove_id(p.id2)
        for c in group:
            self._insert_cube_reduced(c)
 
def _cube_and_literal_counts(cover: List[Cube]) -> Tuple[int, int]:
    """Возвращает (число кубов, суммарное число литералов) для покрытия."""
    return (len(cover), sum(len(c.vars) for c in cover))
 
def _accept_by_table1(
    old_cover: List[Cube],
    new_cover: List[Cube],
    *,
    strategy: str,
    dist: int,
    last_gasp: bool = False,
) -> bool:
    """Таблица 1 (Раздел 6): критерии принятия ExorLink-преобразования.
 
    Последний рывок (dist-4): Таблица 1 разрешает решейпинг с тем же числом
    кубов. Это может вызывать циклы A↔B вместе с агрессивными проходами.
    Для завершимости last_gasp дополнительно требует лексикографического
    улучшения (меньше кубов, или столько же кубов, но меньше литералов).
    """
    old_cubes, old_lits = _cube_and_literal_counts(old_cover)
    new_cubes, new_lits = _cube_and_literal_counts(new_cover)
 
    if strategy == "aggressive":
        if dist == 2:
            return new_cubes < old_cubes
        if dist in (3, 4):
            ok = new_cubes <= old_cubes
            if last_gasp and ok:
                ok = new_cubes < old_cubes or (
                    new_cubes == old_cubes and new_lits < old_lits
                )
            return ok
        return False
 
    if strategy == "refinement":
        if dist in (2, 3):
            return new_cubes <= old_cubes and new_lits < old_lits
        return False
 
    return False
 
def try_first_success(
    manager: CoverManager,
    p: Pair,
    dist: int,
    strategy: str,
    *,
    last_gasp: bool = False,
) -> Optional[List[Cube]]:
    """Раздел 6: "возврат до первого успеха" для пары кубов.
 
    Для каждой из k! групп ExorLink, порождённых парой, проверяет
    критерий принятия из Таблицы 1. Возвращает первую подходящую
    группу или None.
 
    Генератор exorlink_groups работает по требованию — группы генерируются,
    пока не будет найдена подходящая (оптимизация из Раздела 7).
    """
    if not manager.is_valid_pair(p):
        return None
 
    c1 = manager.cover_dict[p.id1]
    c2 = manager.cover_dict[p.id2]
    old_cover = manager.current_cover()
    base = [c for cid, c in sorted(manager.cover_dict.items())
            if cid not in (p.id1, p.id2)]
 
    for group in exorlink_groups(c1, c2, dist):
        candidate = simplify_cover(base + group)
        if _accept_by_table1(
            old_cover,
            candidate,
            strategy=strategy,
            dist=dist,
            last_gasp=last_gasp,
        ):
            return group
    return None

 
def aggressive_minimization(manager: CoverManager) -> bool:
    """Один ограниченный проход: обрабатывает только пары, известные на момент вызова.
 
    dist-2: полное опустошение очереди (строгое сокращение кубов — циклы невозможны).
    dist-3/4: ограниченный проход по снимку очереди для предотвращения циклов решейпинга.
    """
    reduced_cubes = False

    q = manager.queues[2]
    while q:
        p = q.popleft()
        if not manager.is_valid_pair(p):
            continue
        group = try_first_success(manager, p, 2, "aggressive")
        if group is None:
            continue

        old_cover = manager.current_cover()
        old_cubes = len(old_cover)
        old_lits = sum(len(c.vars) for c in old_cover)
        old_str = " + ".join(c.to_string() for c in old_cover)
        
        old_count = len(manager.cover_dict)
        manager.apply_exorlink_group(p, group)
        
        # --- ПОСЛЕ замены ---
        new_cover = manager.current_cover()
        new_cubes = len(new_cover)
        new_lits = sum(len(c.vars) for c in new_cover)
        new_str = " + ".join(c.to_string() for c in new_cover)
        
        #print(f"[Aggressive dist=2]")
        #print(f"  Было  ({old_cubes} кубов, {old_lits} лит.): {old_str}")
        #print(f"  Стало ({new_cubes} кубов, {new_lits} лит.): {new_str}")
        #print()

        if len(manager.cover_dict) < old_count:
            reduced_cubes = True

    for dist in (3, 4):
        q = manager.queues[dist]
        initial_count = len(q)
        for _ in range(initial_count):
            if not q:
                break
            p = q.popleft()
            if not manager.is_valid_pair(p):
                continue
            group = try_first_success(manager, p, dist, "aggressive")
            if group is None:
                continue
            # --- ДО замены ---
            old_cover = manager.current_cover()
            old_cubes = len(old_cover)
            old_lits = sum(len(c.vars) for c in old_cover)
            old_str = " + ".join(c.to_string() for c in old_cover)
            
            old_count = len(manager.cover_dict)
            manager.apply_exorlink_group(p, group)
            
            # --- ПОСЛЕ замены ---
            new_cover = manager.current_cover()
            new_cubes = len(new_cover)
            new_lits = sum(len(c.vars) for c in new_cover)
            new_str = " + ".join(c.to_string() for c in new_cover)
            
            #print(f"[Aggressive dist={dist}]")
            #print(f"  Было  ({old_cubes} кубов, {old_lits} лит.): {old_str}")
            #print(f"  Стало ({new_cubes} кубов, {new_lits} лит.): {new_str}")
            #print()
            if len(manager.cover_dict) < old_count:
                reduced_cubes = True
 
    return reduced_cubes
 
def last_gasp_minimization(manager: CoverManager) -> bool:
    """Фаза «последнего рывка» (внешнее тело do-while, Fig. 2 + Раздел 3)"""
    manager.reset_dist4_pairs()
 
    any_transform_applied = False
    q = manager.queues[4]

    initial_count = len(q)
 
    for _ in range(initial_count):
        if not q:
            break
        p = q.popleft()
        if not manager.is_valid_pair(p):
            continue
        group = try_first_success(manager, p, 4, "aggressive", last_gasp=True)
        if group is None:
            continue
        
        # --- ДО замены ---
        old_cover = manager.current_cover()
        old_cubes = len(old_cover)
        old_lits = sum(len(c.vars) for c in old_cover)
        old_str = " + ".join(c.to_string() for c in old_cover)
        
        manager.apply_exorlink_group(p, group)
        
        # --- ПОСЛЕ замены ---
        new_cover = manager.current_cover()
        new_cubes = len(new_cover)
        new_lits = sum(len(c.vars) for c in new_cover)
        new_str = " + ".join(c.to_string() for c in new_cover)
        
        #print(f"[Last Gasp dist=4]")
        #print(f"  Было  ({old_cubes} кубов, {old_lits} лит.): {old_str}")
        #print(f"  Стало ({new_cubes} кубов, {new_lits} лит.): {new_str}")
        #print()
        any_transform_applied = True
 
    return any_transform_applied
 
def refinement_minimization(manager: CoverManager) -> None:
    """Фаза уточнения (Fig. 2: после всех циклов Q, вне Q)."""
    while True:
        changed_this_round = False
        for dist in (2, 3):
            q = manager.queues[dist]
            initial_len = len(q)
            for _ in range(initial_len):
                p = q.popleft()
                if not manager.is_valid_pair(p):
                    continue
                group = try_first_success(manager, p, dist, "refinement")
                if group is None:
                    continue
 
                # --- ДО замены ---
                old_cover = manager.current_cover()
                old_cubes = len(old_cover)
                old_lits = sum(len(c.vars) for c in old_cover)
                old_str = " + ".join(c.to_string() for c in old_cover)
                
                manager.apply_exorlink_group(p, group)
                
                # --- ПОСЛЕ замены ---
                new_cover = manager.current_cover()
                new_cubes = len(new_cover)
                new_lits = sum(len(c.vars) for c in new_cover)
                new_str = " + ".join(c.to_string() for c in new_cover)
                
                #print(f"[Refinement dist={dist}]")
                #print(f"  Было  ({old_cubes} кубов, {old_lits} лит.): {old_str}")
                #print(f"  Стало ({new_cubes} кубов, {new_lits} лит.): {new_str}")
                #print()
                changed_this_round = True
                break
            if changed_this_round:
                break
        if not changed_this_round:
            return

 
def esop_minimize(initial_cover: List[Cube], quality: int = 5) -> List[Cube]:

    manager = CoverManager(simplify_cover(initial_cover))
    #init_cubes = len(manager.current_cover())
    #init_lits = sum(len(c.vars) for c in manager.current_cover())
    #init_str = " + ".join(c.to_string() for c in manager.current_cover())
    #print(f"=== НАЧАЛЬНОЕ ПОКРЫТИЕ ({init_cubes} кубов, {init_lits} лит.) ===")
    #print(f"{init_str}")
    #print()

    Q = max(0, int(quality))
    while Q > 0:
        manager.reset_cube_pairs()
 
        outer_seen: Set[Tuple[Tuple[Tuple[int, int], ...], ...]] = set()
        improved_outer = True
        while improved_outer:
            fp = tuple(sorted(c.signature for c in manager.current_cover()))
            if fp in outer_seen:
                break
            outer_seen.add(fp)
 
            improved_inner = True
            while improved_inner:
                improved_inner = aggressive_minimization(manager)
 
            improved_outer = last_gasp_minimization(manager)
 
        Q -= 1
 
    manager.reset_cube_pairs()
    refinement_minimization(manager)
    return simplify_cover(manager.current_cover())

 
class ExpType(Enum):
    SHANNON = 1    # Разложение Шеннона
    PDAVIO = 2     # Положительное Давио
    NDAVIO = 3     # Отрицательное Давио
 
class VarValue(Enum):
    ABSENT = 0     # Переменная отсутствует (don't-care)
    POSITIVE = 1   # Прямая полярность
    NEGATIVE = 2   # Инверсная полярность
 
class PSDKROMinimizer:
    """Двухпроходный BDD-алгоритм для начального PSDKRO-покрытия (Раздел 4, [21]).
 
    Проход 1 (count_cubes): обход BDD в глубину, для каждого узла выбирается
    лучшее разложение (Шеннона / положительное Давио / отрицательное Давио),
    минимизирующее число кубов. Результаты сохраняются в кэше.
 
    Проход 2 (generate_cubes): повторный обход BDD с использованием
    кэшированных разложений, перечисление всех путей и генерация
    одного куба на каждый путь.
    """
 
    def __init__(self):
        self.bdd = bdd.BDD()
        self.bdd.configure(reordering=False)
        self.cache: Dict[int, Tuple[ExpType, int]] = {}
        self.vars: Dict[str, int] = {}
        self.var_indices: Dict[int, str] = {}
        self.next_var_index = 0
 
    def get_var(self, var_name: str) -> None:
        """Регистрирует переменную в BDD-менеджере."""
        if var_name not in self.vars:
            self.vars[var_name] = self.next_var_index
            self.var_indices[self.next_var_index] = var_name
            self.bdd.add_var(var_name)
            self.next_var_index += 1
 
    def build_literal(self, var_name: str, neg: bool) -> int:
        """Строит BDD-литерал: переменная или её отрицание."""
        if neg:
            return ~self.bdd.var(var_name)
        else:
            return self.bdd.var(var_name)
 
    def build_term(self, term: str) -> int:
        """Строит BDD для куба (AND литералов)."""
        if term == "1":
            return self.bdd.true
        res = self.bdd.true
        i = 0
        n = len(term)
        while i < n:
            if term[i] in ('x', 'X'):
                i += 1
                num = ''
                while i < n and term[i].isdigit():
                    num += term[i]
                    i += 1
                var_name = f"x{num}"
                neg = False
                if i < n and term[i] == "'":
                    neg = True
                    i += 1
                self.get_var(var_name)
                lit = self.build_literal(var_name, neg)
                res = res & lit
            else:
                i += 1
        return res
 
    def parse_esop(self, expr: str) -> int:
        """Парсит ESOP-строку в BDD (XOR кубов)."""
        expr = re.sub(r'\s+', '', expr)
        if expr == "0":
            return self.bdd.false
        if expr == "1":
            return self.bdd.true
        terms = expr.split('+')
        result = self.bdd.false
        for t in terms:
            if not t:
                continue
            term_bdd = self.build_term(t)
            result = (result & ~term_bdd) | (~result & term_bdd)
        return result
 
    def count_cubes(self, f: int) -> Tuple[ExpType, int]:
        """Fig. 3: выбирает разложение, минимизирующее число кубов в каждом узле BDD."""
        if f == self.bdd.false:
            return (ExpType.PDAVIO, 0)
        if f == self.bdd.true:
            return (ExpType.PDAVIO, 1)
        if f in self.cache:
            return self.cache[f]
 
        sup = self.bdd.support(f)
        if not sup:
            return (ExpType.PDAVIO, 1 if f == self.bdd.true else 0)
 
        top_var = next(iter(sup))
        f0 = self.bdd.let({top_var: False}, f)
        f1 = self.bdd.let({top_var: True},  f)
        fx = (f0 & ~f1) | (~f0 & f1)
 
        _, c0 = self.count_cubes(f0)
        _, c1 = self.count_cubes(f1)
        _, cx = self.count_cubes(fx)
 
        # Шеннон:    f = x'*f0 + x*f1    → стоимость c0+c1
        # pДавио:    f = f1  XOR x*fx    → стоимость c1+cx
        # nДавио:    f = f0  XOR x'*fx   → стоимость c0+cx
        costs = {
            ExpType.SHANNON: c0 + c1,
            ExpType.PDAVIO:  c1 + cx,
            ExpType.NDAVIO:  c0 + cx,
        }
        # При равной стоимости предпочитаем Давио (меньше литералов, Раздел 4).
        best_type = min(costs, key=lambda t: (costs[t], t == ExpType.SHANNON))
        result = (best_type, costs[best_type])
        self.cache[f] = result
        return result
 
    def generate_cubes(
        self, f: int, values: Dict[int, VarValue], cubes: List[Dict[int, VarValue]]
    ):
        """Fig. 4: перечисляет пути, используя кэшированные разложения, создаёт по кубу на путь."""
        if f == self.bdd.false:
            return
        if f == self.bdd.true:
            cubes.append(values.copy())
            return
 
        sup = self.bdd.support(f)
        if not sup:
            if f == self.bdd.true:
                cubes.append(values.copy())
            return
 
        top_var = next(iter(sup))
        top_idx = self.vars[top_var]
 
        f0 = self.bdd.let({top_var: False}, f)
        f1 = self.bdd.let({top_var: True},  f)
        fx = (f0 & ~f1) | (~f0 & f1)
 
        exp_type, _ = self.cache[f]
 
        if exp_type == ExpType.SHANNON:
            values[top_idx] = VarValue.NEGATIVE
            self.generate_cubes(f0, values, cubes)
            values[top_idx] = VarValue.POSITIVE
            self.generate_cubes(f1, values, cubes)
        elif exp_type == ExpType.PDAVIO:
            self.generate_cubes(f1, values, cubes)
            values[top_idx] = VarValue.POSITIVE
            self.generate_cubes(fx, values, cubes)
        elif exp_type == ExpType.NDAVIO:
            self.generate_cubes(f0, values, cubes)
            values[top_idx] = VarValue.NEGATIVE
            self.generate_cubes(fx, values, cubes)
 
        if top_idx in values:
            del values[top_idx]
 
    def get_initial_cover(self, expr: str) -> List[Cube]:
        """Возвращает начальное PSDKRO-покрытие для заданного ESOP-выражения."""
        root = self.parse_esop(expr)
        self.count_cubes(root)
        raw_cubes: List[Dict[int, VarValue]] = []
        self.generate_cubes(root, {}, raw_cubes)
 
        cube_list = []
        for vdict in raw_cubes:
            c = Cube()
            for idx, val in vdict.items():
                if val == VarValue.POSITIVE:
                    c.vars[idx + 1] = 0
                elif val == VarValue.NEGATIVE:
                    c.vars[idx + 1] = 1
                # ABSENT → don't-care, не сохраняется
            cube_list.append(c)
        return cube_list

 
def minimize_expression(expr: str, quality: int = 5) -> str:
    """Минимизирует ESOP-выражение и возвращает строку результата."""
    #print(expr)
    expr = re.sub(r"\s+", "", expr)
    if expr in ("", "0"):
        return "0"
 
    # Начальное покрытие: использовать PSDKRO, если доступен BDD, иначе прямой парсинг.
    #psdkro = PSDKROMinimizer()
    #cubes = psdkro.get_initial_cover(expr)
    terms = expr.split("+")
    cubes = [Cube(t) for t in terms if t and t != "0"]
 
    final = esop_minimize(cubes, quality=quality)
    return " + ".join(c.to_string() for c in final) if final else "0"
 
def main() -> None:
    """Точка входа: читает ESOP из stdin и печатает минимизированную форму."""
    print("ESOP minimizer (EXORCISM-4 heuristic core)")
    print("Enter ESOP (example: x1x2 + x1x2'):")
    line = sys.stdin.readline().strip()
    if not line:
        return
    out = minimize_expression(line, quality=5)
    print(out)
 
if __name__ == "__main__":
    main()