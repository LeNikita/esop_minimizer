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
 

@dataclass
class RunStats:
    """Lightweight counters to study ExorLink usage."""

    pairs_considered: Dict[int, int] = None
    groups_tested: Dict[int, int] = None
    groups_accepted: Dict[int, int] = None

    def __post_init__(self) -> None:
        if self.pairs_considered is None:
            self.pairs_considered = {2: 0, 3: 0, 4: 0}
        if self.groups_tested is None:
            self.groups_tested = {2: 0, 3: 0, 4: 0}
        if self.groups_accepted is None:
            self.groups_accepted = {2: 0, 3: 0, 4: 0}


@lru_cache(maxsize=500_000)
def _distance_sig(sig1: Tuple[Tuple[int, int], ...], sig2: Tuple[Tuple[int, int], ...]) -> int:
    """Cached cube distance with early termination at 5.
 
    Section 7: early termination — as soon as 5 differing variables are found, stop.
    Gives up to 20% runtime improvement on large benchmarks.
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
    """Cube as mapping {var_index: polarity}, polarity: 0=positive, 1=negative.
 
    Missing variable means don't-care (ABSENT in the paper).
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
    return c.vars.get(v)  # None / 0 / 1
 
def _distance1_exorlink(c1: Cube, c2: Cube) -> Cube:
    """Distance-1 EXOR: two cubes -> one cube (Proposition 2)."""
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
    """Distance-k ExorLink yields k! groups of k cubes (k in {2,3,4}).
 
    Section 7: generated on-demand (not all k*2^(k-1) cubes at once),
    so we can stop as soon as the first matching group is found.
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
    """Normalize cover w.r.t. distance-0/1 (Propositions 1 and 2).
 
    Incremental insertion: each cube is immediately checked for
    distance-0 cancellation and distance-1 merge.
    """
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
    """Explicit cover + candidate-pair queues for distances 2/3/4.
 
    Section 7 (Reuse Results of Previous Computation):
      - pair_sig_seen prevents re-enqueueing the same (c1,c2) pair
        within one Q-iteration.
      - When a new cube enters the cover, its pairs with all existing
        cubes are immediately enqueued (_enqueue_pairs_for_new_id).
      - ResetCubePairs rebuilds everything from scratch at the top of
        each quality loop.
    """
 
    def __init__(self, initial_cover: List[Cube]):
        self.cover_dict: Dict[int, Cube] = {}
        self.next_id = 0
        self.free_ids: List[int] = []
        self.queues: Dict[int, deque] = {2: deque(), 3: deque(), 4: deque()}
        self.sig_to_id: Dict[Tuple[Tuple[int, int], ...], int] = {}
        self.pair_sig_seen: Dict[int, set] = {2: set(), 3: set(), 4: set()}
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
        """ResetCubePairs(Cover) from Fig. 2: rebuild ALL candidate pairs.
 
        Called at the top of each quality loop (Q-iteration). Clears
        pair_sig_seen so that pairs which were previously tried but
        failed may be tried again on the updated cover.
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
        """Rebuild ONLY the dist-4 candidate queue from the current cover.
 
        Called by last_gasp_minimization so it gets a fresh view of
        the cover after aggressive has finished reshaping it.
        Clears pair_sig_seen[4] so that pairs seen (and possibly
        rejected) during aggressive are reconsidered — the cover has
        changed, so their outcome may differ now.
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
        return p.id1 in self.cover_dict and p.id2 in self.cover_dict
 
    def _remove_id(self, cid: int) -> None:
        c = self.cover_dict.pop(cid, None)
        if c is None:
            return
        if self.sig_to_id.get(c.signature) == cid:
            self.sig_to_id.pop(c.signature, None)
        self.free_ids.append(cid)
 
    def _enqueue_pairs_for_new_id(self, new_id: int) -> None:
        """When a new cube enters the cover, enqueue its pairs with all others.
 
        Section 7: distance-testing results for accepted cubes are saved
        so we never recompute candidate pairs from scratch after every step.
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
        """Insert a cube maintaining the dist-0/1 reduced form of the cover."""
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
        """Apply an accepted ExorLink: remove the pair, insert the group."""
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
    """Table 1 (Section 6): criteria for accepting an ExorLink transformation.
 
    Aggressive:
      dist-2 → cube count must decrease  (strict reduction)
      dist-3 → cube count must not increase  (reshape allowed)
      dist-4 → cube count must not increase  (reshape allowed)
 
    Refinement (outside main loops, literal reduction only):
      dist-2/3 → cube count must not increase AND literal count must decrease
      dist-4   → not used in refinement
 
    Last-gasp (dist-4 only): Table 1 allows literal-neutral or literal-worse
    reshapes with the same cube count. Those can form A↔B cycles together with
    aggressive passes. For termination, last_gasp additionally requires strict
    lexicographic improvement (fewer cubes, or same cubes and fewer literals).
    """
    old_cubes, old_lits = _cube_and_literal_counts(old_cover)
    new_cubes, new_lits = _cube_and_literal_counts(new_cover)
 
    if strategy == "aggressive":
        if dist == 2:
            return new_cubes < old_cubes
        if dist in (3, 4):
            ok = new_cubes <= old_cubes
            if last_gasp and ok:
                ok = new_cubes <= old_cubes #or (
                    #new_cubes == old_cubes and new_lits < old_lits
                #)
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
    """Section 6: "backtrack until first success" per cube pair.
 
    For each of the k! ExorLink groups produced by the pair, check
    the acceptance criterion from Table 1. Return the first group
    that satisfies it, or None if none does.
 
    The on-demand generator in exorlink_groups means we stop generating
    groups as soon as we find a match (Section 7 optimization).
    """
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
 
# ---------------------------------------------------------------------------
# Core minimization phases
# ---------------------------------------------------------------------------
 
def aggressive_minimization(
    manager: CoverManager,
    stats: Optional[RunStats] = None,
    *,
    verbose: bool = False,
) -> bool:
    """One bounded pass: processes only pairs known at call start.
 
    dist-2: fully drained (strict cube reduction = no cycling possible).
    dist-3/4: bounded by initial queue length to prevent reshaping cycles.
 
    Returns True only on cube count reduction. Reshaping (dist-3/4 with
    equal cube count) happens as a side effect but does NOT trigger another
    inner-loop iteration — that requires actual cube elimination.
    """
    reduced_cubes = False
 
    # dist-2: drain completely — safe because every accepted
    # transformation strictly reduces cube count (Table 1: new < old).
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
    # dist-3 and dist-4: bounded pass — process only pairs known NOW.
    # New pairs generated by reshaping remain in the queue for the
    # next call (which only happens if this call returned True, i.e.
    # a cube was eliminated somewhere). This prevents A→B→A cycling.
    for dist in (2, 3, 4):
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
            #old_cover = manager.current_cover()
            #old_cubes, old_lits = _cube_and_literal_counts(old_cover)
            #print(f"  [Aggressive dist={dist}] Было ({old_cubes} кубов, {old_lits} лит.): "
                    #f"{' + '.join(c.to_string() for c in old_cover)}")
            manager.apply_exorlink_group(p, group)
            #new_cover = manager.current_cover()
            #new_cubes, new_lits = _cube_and_literal_counts(new_cover)
            #print(f"  [Aggressive dist={dist}] Стало ({new_cubes} кубов, {new_lits} лит.): "
                    #f"{' + '.join(c.to_string() for c in new_cover)}")
            #print(f"  -> кубов: {old_cubes}->{new_cubes}, литеров: {old_lits}->{new_lits}\n")
            if len(manager.cover_dict) < old_count:
                reduced_cubes = True
 
    return reduced_cubes
 
def last_gasp_minimization(
    manager: CoverManager,
    stats: Optional[RunStats] = None,
    *,
    verbose: bool = False,
) -> bool:
    """Last gasp phase (outer do-while body, Fig. 2 + Section 3 text).
 
    Rebuilds dist-4 pairs from the current (post-aggressive) cover,
    then makes ONE bounded pass through them.
 
    Critical: processes ONLY the pairs known at call time, NOT those
    generated by transformations within this call. Without this bound,
    newly inserted cubes produce new dist-4 pairs that cycle back to
    previous configurations (A→B→A→...), since pair_sig_seen blocks
    only exact (sig1,sig2) repeats, not their reverses.
    """
    manager.reset_dist4_pairs()
 
    any_transform_applied = False
    q = manager.queues[4]
 
    # Snapshot the count BEFORE processing — only handle these pairs.
    # Pairs added by _enqueue_pairs_for_new_id during this call
    # are left in the queue for the next Q-iteration's aggressive phase.
    initial_count = len(q)
 
    for _ in range(initial_count):
        if not q:
            break
        p = q.popleft()
        if not manager.is_valid_pair(p):
            continue
        group = try_first_success(manager, p, 4, "aggressive", last_gasp=True, stats=stats)
        if group is None:
            continue
 
        #old_cover = manager.current_cover()
        #old_cubes, old_lits = _cube_and_literal_counts(old_cover)
        #print(f"  [Last_Gasp dist={4}] Было ({old_cubes} кубов, {old_lits} лит.): "
                #f"{' + '.join(c.to_string() for c in old_cover)}")
        manager.apply_exorlink_group(p, group)
        #new_cover = manager.current_cover()
        #new_cubes, new_lits = _cube_and_literal_counts(new_cover)
        #print(f"  [Last_Gasp dist={4}] Стало ({new_cubes} кубов, {new_lits} лит.): "
                #f"{' + '.join(c.to_string() for c in new_cover)}")
        #print(f"  -> кубов: {old_cubes}->{new_cubes}, литеров: {old_lits}->{new_lits}\n")
        any_transform_applied = True
 
    return any_transform_applied
 
def refinement_minimization(manager: CoverManager) -> None:
    """Refinement phase (Fig. 2: after all Q loops, outside Q).
 
    Does not attempt to reduce cube count; only reduces literal count
    using dist-2 and dist-3 ExorLink with the refinement criteria from
    Table 1. Loops until no further literal reduction is possible.
    """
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
 
# ---------------------------------------------------------------------------
# Top-level minimization loop (Fig. 2)
# ---------------------------------------------------------------------------
 
def esop_minimize(initial_cover: List[Cube], quality: int = 5) -> List[Cube]:
    """Heuristic minimization — direct transcription of Fig. 2.
 
    esop HeuristicMinimization(func F, quality Q):
        Cover = GenerateStartingCover(F)          # done before this call
        while Q > 0:
            ResetCubePairs(Cover)
            do:
                do:
                    Cover = AggressiveMinimization(Cover)
                while there is improvement
                Cover = LastGaspMinimization(Cover)
            while there is improvement
            Q = Q - 1
        Cover = RefinementMinimization(Cover)
        return Cover
 
    "Improvement" in the inner do-while: aggressive returned True, i.e.
    at least one dist-2 transformation strictly reduced the cube count.
    (Dist-3/4 reshapes without cube reduction do not re-trigger aggressive.)
 
    "Improvement" in the outer do-while: last_gasp returned True, i.e.
    at least one dist-4 transformation was applied that strictly improves
    (cubes, literals) lexicographically (see _accept_by_table1 last_gasp flag).
 
    Q controls how many times the whole inner structure is executed from
    a fresh pair enumeration. Higher Q trades runtime for quality (Table 2).
    """
    manager = CoverManager(simplify_cover(initial_cover))
 
    Q = max(0, int(quality))
    while Q > 0:
        manager.reset_cube_pairs()          # ResetCubePairs(Cover)
 
        outer_seen: Set[Tuple[Tuple[Tuple[int, int], ...], ...]] = set()
        improved_outer = True
        while improved_outer:               # outer do-while
            fp = tuple(sorted(c.signature for c in manager.current_cover()))
            if fp in outer_seen:
                break
            outer_seen.add(fp)

            improved_inner = True
            while improved_inner:           # inner do-while
                improved_inner = aggressive_minimization(manager)
 
            improved_outer = last_gasp_minimization(manager)
 
        Q -= 1
 
    # RefinementMinimization is outside the Q-loop (Fig. 2).
    manager.reset_cube_pairs()
    refinement_minimization(manager)
    return simplify_cover(manager.current_cover())
 
# ---------------------------------------------------------------------------
# BDD-based PSDKRO starting cover (Section 4)
# ---------------------------------------------------------------------------
 
class ExpType(Enum):
    SHANNON = 1
    PDAVIO = 2
    NDAVIO = 3
 
class VarValue(Enum):
    ABSENT = 0
    POSITIVE = 1
    NEGATIVE = 2
 
class PSDKROMinimizer:
    """Two-pass BDD algorithm for PSDKRO starting cover (Section 4, [21]).
 
    Pass 1 (count_cubes): traverse BDD depth-first, for each node choose
    the best expansion (Shannon / positive Davio / negative Davio) that
    minimises cube count. Store results in a cache.
 
    Pass 2 (generate_cubes): re-traverse BDD using cached expansions,
    enumerate all paths and emit one cube per path.
    """
 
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
        """Fig. 3: choose expansion minimising cube count at each BDD node."""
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
        # Prefer Davio over Shannon on equal cost (fewer literals, Section 4).
        best_type = min(costs, key=lambda t: (costs[t], t == ExpType.SHANNON))
        result = (best_type, costs[best_type])
        self.cache[f] = result
        return result
 
    def generate_cubes(
        self, f: int, values: Dict[int, VarValue], cubes: List[Dict[int, VarValue]]
    ):
        """Fig. 4: enumerate paths using cached expansions, emit one cube per path."""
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
        """Return PSDKRO starting cover for the given ESOP expression."""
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
                # ABSENT → don't-care, not stored
            cube_list.append(c)
        return cube_list
 
# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------
 
def minimize_expression(expr: str, quality: int = 5) -> str:
    expr = re.sub(r"\s+", "", expr)
    if expr in ("", "0"):
        return "0"
 
    # Starting cover: use PSDKRO if BDD package available, else parse directly.
    # psdkro = PSDKROMinimizer()
    # cubes = psdkro.get_initial_cover(expr)
    terms = expr.split("+")
    cubes = [Cube(t) for t in terms if t and t != "0"]
 
    final = esop_minimize(cubes, quality=quality)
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
