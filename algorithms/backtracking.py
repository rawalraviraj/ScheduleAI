"""Custom CSP Backtracking solver with MRV, LCV, Forward Checking, and search trace."""

from __future__ import annotations

import time
from collections import defaultdict

from algorithms.base_solver import BaseSolver
from core.constraints import analyze_infeasibility, compute_valid_domains, expand_sessions
from core.models import (
    DomainValue,
    ProblemDataset,
    ScheduleAssignment,
    SearchTraceEvent,
    SessionVariable,
    SoftConstraintWeights,
    SolverMetrics,
    SolverStatus,
    TimetableSolution,
)


def _periods_overlap(p1_start: int, d1: int, p2_start: int, d2: int) -> bool:
    return p1_start < p2_start + d2 and p2_start < p1_start + d1


class BacktrackingCSPSolver(BaseSolver):
    """Classical AI CSP Backtracking solver with MRV, LCV, and Forward Checking."""

    name = "Backtracking CSP (MRV+LCV+FC)"

    def __init__(self, max_trace_events: int = 250) -> None:
        self.max_trace_events = max_trace_events

    def solve(
        self,
        problem: ProblemDataset,
        weights: SoftConstraintWeights | None = None,
        time_limit_s: float = 10.0,
        seed: int = 42,
    ) -> TimetableSolution:
        if weights is None:
            weights = SoftConstraintWeights()

        def _run() -> TimetableSolution:
            sessions = expand_sessions(problem)
            initial_domains = compute_valid_domains(problem, sessions)
            reasons = analyze_infeasibility(problem, sessions, initial_domains)
            tc = problem.time_config
            teaching_periods = tc.teaching_periods()
            first_p = teaching_periods[0] if teaching_periods else 0
            last_p = teaching_periods[-1] if teaching_periods else tc.periods_per_day - 1
            teachers = problem.teacher_map()

            trace: list[SearchTraceEvent] = []
            step_counter = 0

            def log_event(
                action: str,
                session_id: str = "",
                detail: str = "",
                domain_size: int | None = None,
                pruned_count: int = 0,
            ) -> None:
                nonlocal step_counter
                if len(trace) >= self.max_trace_events:
                    return
                step_counter += 1
                trace.append(
                    SearchTraceEvent(
                        step=step_counter,
                        action=action,
                        session_id=session_id,
                        detail=detail,
                        domain_size=domain_size,
                        pruned_count=pruned_count,
                    )
                )

            log_event(
                "INIT",
                detail=f"Initialized {len(sessions)} session variables; total domain values = {sum(len(v) for v in initial_domains.values())}.",
            )

            if reasons:
                log_event("INFEASIBLE", detail=reasons[0])
                return TimetableSolution(
                    assignments=[],
                    unscheduled_sessions=[s.session_id for s in sessions],
                    metrics=SolverMetrics(
                        algorithm=self.name,
                        status="INFEASIBLE",
                        execution_time_s=0.0,
                        search_trace=trace,
                    ),
                    infeasibility_reasons=reasons,
                )

            session_map: dict[str, SessionVariable] = {s.session_id: s for s in sessions}
            # Build conflict adjacency graph (shared teacher, student group, or eligible room type)
            neighbors: dict[str, list[str]] = defaultdict(list)
            for i, s1 in enumerate(sessions):
                for s2 in sessions[i + 1 :]:
                    if (
                        s1.teacher_id == s2.teacher_id
                        or s1.group_id == s2.group_id
                        or s1.room_type == s2.room_type
                    ):
                        neighbors[s1.session_id].append(s2.session_id)
                        neighbors[s2.session_id].append(s1.session_id)

            domains: dict[str, list[DomainValue]] = {
                sid: list(vals) for sid, vals in initial_domains.items()
            }
            assignment: dict[str, DomainValue] = {}
            start_time = time.perf_counter()
            nodes_explored = 0
            backtracks = 0
            timed_out = False

            def is_consistent_pair(
                s1: SessionVariable, v1: DomainValue, s2: SessionVariable, v2: DomainValue
            ) -> bool:
                d1, p1, r1 = v1
                d2, p2, r2 = v2
                if d1 != d2 or not _periods_overlap(p1, s1.duration, p2, s2.duration):
                    return True
                if s1.teacher_id == s2.teacher_id:
                    return False
                if s1.group_id == s2.group_id:
                    return False
                if r1 == r2:
                    return False
                return True

            def select_mrv_variable() -> str:
                unassigned = [sid for sid in session_map if sid not in assignment]
                # MRV: smallest domain size; tie-break by highest degree among unassigned neighbors
                return min(
                    unassigned,
                    key=lambda sid: (
                        len(domains[sid]),
                        -sum(1 for n in neighbors[sid] if n not in assignment),
                    ),
                )

            def soft_tiebreak(s: SessionVariable, val: DomainValue) -> float:
                day, start_p, room_id = val
                score = 0.0
                if start_p == first_p:
                    score += weights.avoid_early_lectures
                if start_p + s.duration - 1 == last_p:
                    score += weights.avoid_late_lectures
                t = teachers.get(s.teacher_id)
                if t and t.preferred_slots:
                    occ = range(start_p, start_p + s.duration)
                    if any((day, p) not in t.preferred_slots for p in occ):
                        score += weights.respect_preferred_slots
                if t and t.preferred_rooms and room_id not in t.preferred_rooms:
                    score += weights.respect_preferred_slots
                return score

            def order_lcv_values(sid: str) -> list[DomainValue]:
                s = session_map[sid]
                unassigned_nbrs = [n for n in neighbors[sid] if n not in assignment]
                if len(domains[sid]) <= 1:
                    return list(domains[sid])

                def eliminated_count(val: DomainValue) -> tuple[int, float]:
                    elim = 0
                    for nbr_id in unassigned_nbrs:
                        nbr_s = session_map[nbr_id]
                        for nbr_val in domains[nbr_id]:
                            if not is_consistent_pair(s, val, nbr_s, nbr_val):
                                elim += 1
                    return (elim, soft_tiebreak(s, val))

                return sorted(domains[sid], key=eliminated_count)

            def forward_check(
                sid: str, val: DomainValue
            ) -> tuple[bool, list[tuple[str, list[DomainValue]]], int]:
                s = session_map[sid]
                pruned: list[tuple[str, list[DomainValue]]] = []
                total_pruned = 0

                for nbr_id in neighbors[sid]:
                    if nbr_id in assignment:
                        continue
                    nbr_s = session_map[nbr_id]
                    removed = [
                        nv
                        for nv in domains[nbr_id]
                        if not is_consistent_pair(s, val, nbr_s, nv)
                    ]
                    if removed:
                        removed_set = set(removed)
                        domains[nbr_id] = [nv for nv in domains[nbr_id] if nv not in removed_set]
                        pruned.append((nbr_id, removed))
                        total_pruned += len(removed)
                        if not domains[nbr_id]:
                            return False, pruned, total_pruned
                return True, pruned, total_pruned

            def restore_domains(pruned: list[tuple[str, list[DomainValue]]]) -> None:
                for nbr_id, removed in pruned:
                    domains[nbr_id].extend(removed)

            def backtrack() -> bool:
                nonlocal nodes_explored, backtracks, timed_out
                if time.perf_counter() - start_time > time_limit_s:
                    timed_out = True
                    return False

                if len(assignment) == len(session_map):
                    return True

                sid = select_mrv_variable()
                log_event(
                    "SELECT_MRV",
                    session_id=sid,
                    detail=f"Selected {sid} via MRV (domain size = {len(domains[sid])}).",
                    domain_size=len(domains[sid]),
                )

                for val in order_lcv_values(sid):
                    if time.perf_counter() - start_time > time_limit_s:
                        timed_out = True
                        return False

                    nodes_explored += 1
                    day, start_p, room_id = val
                    day_name = tc.days[day] if day < len(tc.days) else str(day)
                    log_event(
                        "TRY_VALUE",
                        session_id=sid,
                        detail=f"Trying {day_name} P{start_p + 1} in {room_id}.",
                    )

                    assignment[sid] = val
                    ok, pruned, pruned_cnt = forward_check(sid, val)
                    if ok:
                        log_event(
                            "FORWARD_CHECK",
                            session_id=sid,
                            detail=f"Valid assignment; forward checking pruned {pruned_cnt} incompatible values.",
                            pruned_count=pruned_cnt,
                        )
                        if backtrack():
                            return True
                    else:
                        log_event(
                            "PRUNE_EMPTY",
                            session_id=sid,
                            detail="Forward checking emptied a neighbor's domain; pruning branch.",
                            pruned_count=pruned_cnt,
                        )

                    restore_domains(pruned)
                    del assignment[sid]
                    backtracks += 1
                    log_event(
                        "BACKTRACK",
                        session_id=sid,
                        detail=f"Backtracking from {day_name} P{start_p + 1} in {room_id}.",
                    )

                    if timed_out:
                        return False

                return False

            solved = backtrack()
            if solved:
                log_event(
                    "SOLVED",
                    detail=f"Complete conflict-free schedule found in {nodes_explored} nodes and {backtracks} backtracks.",
                )

            schedule_assignments = [
                ScheduleAssignment(
                    session_id=sid,
                    assignment_id=session_map[sid].assignment_id,
                    teacher_id=session_map[sid].teacher_id,
                    subject_id=session_map[sid].subject_id,
                    group_id=session_map[sid].group_id,
                    day=val[0],
                    start_period=val[1],
                    duration=session_map[sid].duration,
                    room_id=val[2],
                )
                for sid, val in assignment.items()
            ]
            unscheduled = [sid for sid in session_map if sid not in assignment]

            status: SolverStatus
            if solved:
                status = "FEASIBLE"
            elif timed_out:
                status = "TIMEOUT"
            else:
                status = "INFEASIBLE"

            return TimetableSolution(
                assignments=schedule_assignments,
                unscheduled_sessions=unscheduled,
                metrics=SolverMetrics(
                    algorithm=self.name,
                    status=status,
                    execution_time_s=0.0,
                    nodes_explored=nodes_explored,
                    backtracks=backtracks,
                    search_trace=trace,
                ),
                infeasibility_reasons=reasons,
            )

        sol, elapsed, peak_kb = self._measure(_run)
        sol.metrics.execution_time_s = elapsed
        sol.metrics.peak_memory_kb = peak_kb
        return sol
