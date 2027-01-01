"""Greedy constructive scheduling baseline."""

from __future__ import annotations

from collections import defaultdict

from algorithms.base_solver import BaseSolver
from core.constraints import analyze_infeasibility, compute_valid_domains, expand_sessions
from core.models import (
    ProblemDataset,
    ScheduleAssignment,
    SoftConstraintWeights,
    SolverMetrics,
    TimetableSolution,
)


class GreedySolver(BaseSolver):
    """Fast constructive baseline that assigns sessions to the lowest-penalty available slot."""

    name = "Greedy"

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
            domains = compute_valid_domains(problem, sessions)
            reasons = analyze_infeasibility(problem, sessions, domains)
            teachers = problem.teacher_map()
            tc = problem.time_config
            teaching_periods = tc.teaching_periods()
            first_p = teaching_periods[0] if teaching_periods else 0
            last_p = teaching_periods[-1] if teaching_periods else tc.periods_per_day - 1

            # Order: fixed first, then longest duration, then smallest domain (MRV-like)
            ordered = sorted(
                sessions,
                key=lambda s: (
                    0 if s.fixed_slot is not None else 1,
                    -s.duration,
                    len(domains[s.session_id]),
                ),
            )

            used_teacher: set[tuple[str, int, int]] = set()
            used_group: set[tuple[str, int, int]] = set()
            used_room: set[tuple[str, int, int]] = set()
            group_day_subjects: dict[tuple[str, str, int], int] = defaultdict(int)
            group_day_counts: dict[tuple[str, int], int] = defaultdict(int)

            assignments: list[ScheduleAssignment] = []
            unscheduled: list[str] = []
            nodes = 0

            for s in ordered:
                teacher = teachers.get(s.teacher_id)
                pref_slots = set(teacher.preferred_slots) if teacher else set()
                pref_rooms = set(teacher.preferred_rooms) if teacher else set()

                best_choice = None
                best_score = float("inf")

                for day, start_p, room_id in domains[s.session_id]:
                    nodes += 1
                    occ = range(start_p, start_p + s.duration)
                    if any((s.teacher_id, day, p) in used_teacher for p in occ):
                        continue
                    if any((s.group_id, day, p) in used_group for p in occ):
                        continue
                    if any((room_id, day, p) in used_room for p in occ):
                        continue

                    # Local greedy soft-cost heuristic
                    score = 0.0
                    score += weights.distribute_subjects * group_day_subjects[(s.group_id, s.subject_id, day)]
                    score += weights.balance_daily_workload * group_day_counts[(s.group_id, day)] * 0.25
                    if start_p == first_p:
                        score += weights.avoid_early_lectures
                    if start_p + s.duration - 1 == last_p:
                        score += weights.avoid_late_lectures
                    if pref_slots and any((day, p) not in pref_slots for p in occ):
                        score += weights.respect_preferred_slots
                    if pref_rooms and room_id not in pref_rooms:
                        score += weights.respect_preferred_slots

                    if score < best_score:
                        best_score = score
                        best_choice = (day, start_p, room_id)

                if best_choice is None:
                    unscheduled.append(s.session_id)
                    continue

                day, start_p, room_id = best_choice
                for p in range(start_p, start_p + s.duration):
                    used_teacher.add((s.teacher_id, day, p))
                    used_group.add((s.group_id, day, p))
                    used_room.add((room_id, day, p))
                group_day_subjects[(s.group_id, s.subject_id, day)] += 1
                group_day_counts[(s.group_id, day)] += s.duration

                assignments.append(
                    ScheduleAssignment(
                        session_id=s.session_id,
                        assignment_id=s.assignment_id,
                        teacher_id=s.teacher_id,
                        subject_id=s.subject_id,
                        group_id=s.group_id,
                        day=day,
                        start_period=start_p,
                        duration=s.duration,
                        room_id=room_id,
                    )
                )

            status = "FEASIBLE" if not unscheduled else ("INFEASIBLE" if reasons else "PARTIAL")
            return TimetableSolution(
                assignments=assignments,
                unscheduled_sessions=unscheduled,
                metrics=SolverMetrics(
                    algorithm=self.name,
                    status=status,
                    execution_time_s=0.0,
                    nodes_explored=nodes,
                    backtracks=0,
                ),
                infeasibility_reasons=reasons,
            )

        sol, elapsed, peak_kb = self._measure(_run)
        sol.metrics.execution_time_s = elapsed
        sol.metrics.peak_memory_kb = peak_kb
        return sol
