import itertools
import re
import sys
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, Iterator, List, Optional, Set, Tuple
from enum import Enum
from dd import bdd
 

@dataclass
class RunStats:
    pairs_considered: Dict[int, int] = None
    groups_tested: Dict[int, int] = None
    groups_accepted: Dict[int, int] = None

    def __post_init__(self):
        if self.pairs_considered is None:
            self.pairs_considered = {2: 0, 3: 0, 4: 0, 5: 0}
        if self.groups_tested is None:
            self.groups_tested = {2: 0, 3: 0, 4: 0, 5: 0}
        if self.groups_accepted is None:
            self.groups_accepted = {2: 0, 3: 0, 4: 0, 5: 0}


@lru_cache(maxsize=500_000)
def _distance_sig(sig1: Tuple[Tuple[int, int], ...], sig2: Tuple[Tuple[int, int], ...]) -> int:
    """Cached cube distance"""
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
        if not self.vars:
            return "1"
        return "".join(
            f"x{idx}" if pol == 0 else f"x{idx}'"
            for idx, pol in sorted(self.vars.items())
        )
 
    def distance_to(self, other: "Cube") -> int:
        return _distance_sig(self.signature, other.signature)
 
    def __hash__(self) -> int:
        if self._hash is None:
            self._hash = hash(frozenset(self.vars.items()))
        return self._hash
 
    def __eq__(self, other: object) -> bool:
        return isinstance(other, Cube) and self.vars == other.vars
 
    @property
    def signature(self) -> Tuple[Tuple[int, int], ...]:
        if self._signature is None:
            self._signature = tuple(sorted(self.vars.items()))
        return self._signature


def _state(c: Cube, v: int):
    return c.vars.get(v)


def _distance1_exorlink(c1: Cube, c2: Cube) -> Cube:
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
    c = Cube()
    c.vars = dict(src.vars)
    if target_state is None:
        c.vars.pop(var, None)
    else:
        c.vars[var] = target_state
    return c
 
def exorlink_groups(c1: Cube, c2: Cube, dist: int) -> Iterator[List[Cube]]:
    """k in {2,3,4,5}"""
    if dist in (2, 3, 4, 5):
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
    seq = list(cover)
    cur: List[Cube] = []
    sig_to_idx: Dict[Tuple[Tuple[int, int], ...], int] = {}
 
    def _remove_at(idx: int) -> None:
        old = cur.pop(idx)
        sig_to_idx.pop(old.signature, None)
        for i in range(idx, len(cur)):
            sig_to_idx[cur[i].signature] = i
 
    for cube0 in seq:
        cube = cube0
        while True:
            sig = cube.signature
 
            if sig in sig_to_idx:
                _remove_at(sig_to_idx[sig])
                cube = None
                break
 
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
 
            sig_to_idx[sig] = len(cur)
            cur.append(cube)
            break
 
        if cube is None:
            continue
 
    return cur


@dataclass(frozen=True)
class Pair:
    id1: int
    id2: int


class CoverManager:
 
    def __init__(self, initial_cover: List[Cube]):
        self.cover_dict: Dict[int, Cube] = {}
        self.next_id = 0
        self.free_ids: List[int] = []
        self.queues: Dict[int, deque] = {2: deque(), 3: deque(), 4: deque(), 5: deque()}
        self.sig_to_id: Dict[Tuple[Tuple[int, int], ...], int] = {}
        self.pair_sig_seen: Dict[int, set] = {2: set(), 3: set(), 4: set(), 5: set()}
        self.set_cover(initial_cover)
 
    def set_cover(self, cubes: List[Cube]) -> None:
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
        return [self.cover_dict[i] for i in sorted(self.cover_dict.keys())]
 
    def reset_cube_pairs(self) -> None:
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
                if d in (2, 3, 4, 5):
                    psig = (
                        (c1.signature, c2.signature)
                        if c1.signature <= c2.signature
                        else (c2.signature, c1.signature)
                    )
                    if psig not in self.pair_sig_seen[d]:
                        self.pair_sig_seen[d].add(psig)
                        self.queues[d].append(Pair(id1, id2))
 
    def reset_dist4_pairs(self) -> None:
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
    
    def reset_dist5_pairs(self) -> None:
        self.queues[5].clear()
        self.pair_sig_seen[5].clear()
        ids = sorted(self.cover_dict.keys())
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                id1, id2 = ids[i], ids[j]
                c1 = self.cover_dict[id1]
                c2 = self.cover_dict[id2]
                if c1.distance_to(c2) == 5:
                    psig = (
                        (c1.signature, c2.signature)
                        if c1.signature <= c2.signature
                        else (c2.signature, c1.signature)
                    )
                    if psig not in self.pair_sig_seen[5]:
                        self.pair_sig_seen[5].add(psig)
                        self.queues[5].append(Pair(id1, id2))
 
    def is_valid_pair(self, p: Pair) -> bool:
        return p.id1 in self.cover_dict and p.id2 in self.cover_dict
 
    def _remove_id(self, cid: int) -> None:
        c = self.cover_dict.pop(cid, None)
        if c is None:
            return
        if self.sig_to_id.get(c.signature) == cid:
            self.sig_to_id.pop(c.signature, None)
        self.free_ids.append(cid)
 
    def _enqueue_pairs_for_new_id(self, new_id: int) -> None:
        c = self.cover_dict[new_id]
        for oid in sorted(self.cover_dict.keys()):
            if oid == new_id:
                continue
            other = self.cover_dict[oid]
            d = c.distance_to(other)
            if d in (2, 3, 4, 5):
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
        cube = cube0
        while True:
            sig = cube.signature
 
            existing_id = self.sig_to_id.get(sig)
            if existing_id is not None and existing_id in self.cover_dict:
                self._remove_id(existing_id)
                return
 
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
        self._remove_id(p.id1)
        self._remove_id(p.id2)
        for c in group:
            self._insert_cube_reduced(c)


def _cube_and_literal_counts(cover: List[Cube]) -> Tuple[int, int]:
    return (len(cover), sum(len(c.vars) for c in cover))


def _accept_by_table1(
    old_cover: List[Cube],
    new_cover: List[Cube],
    *,
    strategy: str,
    dist: int,
    last_gasp: bool = False,
) -> bool:
    old_cubes, old_lits = _cube_and_literal_counts(old_cover)
    new_cubes, new_lits = _cube_and_literal_counts(new_cover)
 
    if strategy == "aggressive":
        if dist == 2:
            return new_cubes < old_cubes
        if dist in (3, 4, 5):
            ok = new_cubes <= old_cubes
            if last_gasp and ok:
                ok = new_cubes <= old_cubes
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
    stats: Optional[RunStats] = None,
) -> Optional[List[Cube]]:
    if not manager.is_valid_pair(p):
        return None
 
    c1 = manager.cover_dict[p.id1]
    c2 = manager.cover_dict[p.id2]
    old_cover = manager.current_cover()
    base = [c for cid, c in sorted(manager.cover_dict.items())
            if cid not in (p.id1, p.id2)]
 
    if stats is not None and dist in stats.pairs_considered:
        stats.pairs_considered[dist] += 1
 
    for group in exorlink_groups(c1, c2, dist):
        if stats is not None and dist in stats.groups_tested:
            stats.groups_tested[dist] += 1
        candidate = simplify_cover(base + group)
        if _accept_by_table1(
            old_cover,
            candidate,
            strategy=strategy,
            dist=dist,
            last_gasp=last_gasp,
        ):
            if stats is not None and dist in stats.groups_accepted:
                stats.groups_accepted[dist] += 1
            return group
    return None

 
def aggressive_minimization(
    manager: CoverManager,
    max_distance: int = 4,
    stats: Optional[RunStats] = None,
    *,
    verbose: bool = False,
) -> bool:
    reduced_cubes = False

    if max_distance >= 2:
        q = manager.queues[2]
        while q:
            p = q.popleft()
            if not manager.is_valid_pair(p):
                continue
            group = try_first_success(manager, p, 2, "aggressive", stats=stats)
            if group is None:
                continue
            old_count = len(manager.cover_dict)
            manager.apply_exorlink_group(p, group)
            if len(manager.cover_dict) < old_count:
                reduced_cubes = True

    for dist in range(3, max_distance + 1):
        q = manager.queues[dist]
        initial_count = len(q)
        for _ in range(initial_count):
            if not q:
                break
            p = q.popleft()
            if not manager.is_valid_pair(p):
                continue
            group = try_first_success(manager, p, dist, "aggressive", stats=stats)
            if group is None:
                continue
            old_count = len(manager.cover_dict)
            manager.apply_exorlink_group(p, group)
            if len(manager.cover_dict) < old_count:
                reduced_cubes = True
 
    return reduced_cubes


def last_gasp_minimization(
    manager: CoverManager,
    use_d5: bool = False,
    stats: Optional[RunStats] = None,
    *,
    verbose: bool = False,
) -> bool:
    dist = 5 if use_d5 else 4

    if use_d5:
        manager.reset_dist5_pairs()
    else:
        manager.reset_dist4_pairs()
 
    any_transform_applied = False
    q = manager.queues[dist]
 
    initial_count = len(q)
 
    for _ in range(initial_count):
        if not q:
            break
        p = q.popleft()
        if not manager.is_valid_pair(p):
            continue
        group = try_first_success(
            manager, p, dist, "aggressive", last_gasp=True, stats=stats
        )
        if group is None:
            continue
 
        manager.apply_exorlink_group(p, group)
        any_transform_applied = True
 
    return any_transform_applied
 
def refinement_minimization(manager: CoverManager) -> None:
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
 
                manager.apply_exorlink_group(p, group)
                changed_this_round = True
                break
            if changed_this_round:
                break
        if not changed_this_round:
            return

 
def esop_minimize(
    initial_cover: List[Cube],
    quality: int = 5,
    max_distance: int = 4,
    use_d5_in_last_gasp: bool = False,
    do_refinement: bool = True,
    stats: Optional[RunStats] = None,
) -> Tuple[List[Cube], List[Cube]]:
    manager = CoverManager(simplify_cover(initial_cover))
    initial_simplified = manager.current_cover()
 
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
                improved_inner = aggressive_minimization(
                    manager,
                    max_distance=max_distance,
                    stats=stats,
                )
 
            improved_outer = last_gasp_minimization(
                manager,
                use_d5=use_d5_in_last_gasp,
                stats=stats,
            )
 
        Q -= 1
 
    if do_refinement:
        manager.reset_cube_pairs()
        refinement_minimization(manager)
 
    final_cover = simplify_cover(manager.current_cover())
    return initial_simplified, final_cover

 
class ExpType(Enum):
    SHANNON = 1
    PDAVIO = 2
    NDAVIO = 3
 
class VarValue(Enum):
    ABSENT = 0
    POSITIVE = 1
    NEGATIVE = 2
 
class PSDKROMinimizer:
 
    def __init__(self):
        self.bdd = bdd.BDD()
        self.bdd.configure(reordering=False)
        self.cache: Dict[int, Tuple[ExpType, int]] = {}
        self.vars: Dict[str, int] = {}
        self.var_indices: Dict[int, str] = {}
        self.next_var_index = 0
 
    def get_var(self, var_name: str) -> None:
        if var_name not in self.vars:
            self.vars[var_name] = self.next_var_index
            self.var_indices[self.next_var_index] = var_name
            self.bdd.add_var(var_name)
            self.next_var_index += 1
 
    def build_literal(self, var_name: str, neg: bool) -> int:
        if neg:
            return ~self.bdd.var(var_name)
        else:
            return self.bdd.var(var_name)
 
    def build_term(self, term: str) -> int:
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
 
        # Shannon: f = x'*f0 + x*f1  → cost c0+c1
        # pDavio:  f = f1  XOR x*fx   → cost c1+cx
        # nDavio:  f = f0  XOR x'*fx  → cost c0+cx
        costs = {
            ExpType.SHANNON: c0 + c1,
            ExpType.PDAVIO:  c1 + cx,
            ExpType.NDAVIO:  c0 + cx,
        }
        best_type = min(costs, key=lambda t: (costs[t], t == ExpType.SHANNON))
        result = (best_type, costs[best_type])
        self.cache[f] = result
        return result
 
    def generate_cubes(
        self, f: int, values: Dict[int, VarValue], cubes: List[Dict[int, VarValue]]
    ):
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
            cube_list.append(c)
        return cube_list

 
def minimize_expression(expr: str, quality: int = 5) -> str:
    expr = re.sub(r"\s+", "", expr)
    if expr in ("", "0"):
        return "0"
 
    # Starting cover: use PSDKRO if BDD package available, else parse directly.
    # psdkro = PSDKROMinimizer()
    # cubes = psdkro.get_initial_cover(expr)
    terms = expr.split("+")
    cubes = [Cube(t) for t in terms if t and t != "0"]
 
    _, final = esop_minimize(cubes, quality=quality)
    return " + ".join(c.to_string() for c in final) if final else "0"


def main() -> None:
    print("ESOP minimizer (EXORCISM-4 heuristic core)")
    print("Enter ESOP (example: x1x2 + x1x2'):")
    line = sys.stdin.readline().strip()
    if not line:
        return
    out = minimize_expression(line, quality=5)
    print(out)


if __name__ == "__main__":
    main()
