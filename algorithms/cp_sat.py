"""Production-grade Google OR-Tools CP-SAT scheduling solver using IntervalVar & NoOverlap."""

from __future__ import annotations

import os
from collections import defaultdict

from ortools.sat.python import cp_model

from algorithms.base_solver import BaseSolver
from core.constraints import analyze_infeasibility, compute_valid_domains, expand_sessions
from core.models import (
    DomainValue,
    ProblemDataset,
    ScheduleAssignment,
    SoftConstraintWeights,
    SolverMetrics,
    SolverStatus,
    TimetableSolution,
)


class CpSatSolver(BaseSolver):
    """Constraint Programming & Optimization solver powered by Google OR-Tools CP-SAT."""

    name = "OR-Tools CP-SAT"

    def solve(
        self,
        problem: ProblemDataset,
        weights: SoftConstraintWeights | None = None,
        time_limit_s: float = 15.0,
        seed: int = 42,
        reference_assignments: dict[str, DomainValue] | None = None,
        change_penalty_lambda: int = 0,
    ) -> TimetableSolution:
        if weights is None:
            weights = SoftConstraintWeights()

        def _run() -> TimetableSolution:
            sessions = expand_sessions(problem)
            domains = compute_valid_domains(problem, sessions)
            reasons = analyze_infeasibility(problem, sessions, domains)

            if reasons:
                return TimetableSolution(
                    assignments=[],
                    unscheduled_sessions=[s.session_id for s in sessions],
                    metrics=SolverMetrics(
                        algorithm=self.name,
                        status="INFEASIBLE",
                        execution_time_s=0.0,
                    ),
                    infeasibility_reasons=reasons,
                )

            model = cp_model.CpModel()
            tc = problem.time_config
            num_days = len(tc.days)
            ppd = tc.periods_per_day
            teaching_periods = tc.teaching_periods()
            first_p = teaching_periods[0] if teaching_periods else 0
            last_p = teaching_periods[-1] if teaching_periods else ppd - 1
            teachers = problem.teacher_map()

            # Map (day, period) <-> linear time index (day * ppd + period)
            def to_idx(d: int, p: int) -> int:
                return d * ppd + p

            start_vars: dict[str, cp_model.IntVar] = {}
            room_choice_vars: dict[str, dict[str, cp_model.BoolVar]] = {}
            slot_choice_vars: dict[tuple[str, int, int], cp_model.BoolVar] = {}

            teacher_intervals: dict[str, list[cp_model.IntervalVar]] = defaultdict(list)
            group_intervals: dict[str, list[cp_model.IntervalVar]] = defaultdict(list)
            room_intervals: dict[str, list[cp_model.IntervalVar]] = defaultdict(list)

            teacher_occ: dict[tuple[str, int, int], list[cp_model.BoolVar]] = defaultdict(list)
            group_occ: dict[tuple[str, int, int], list[cp_model.BoolVar]] = defaultdict(list)
            group_subj_day: dict[tuple[str, str, int], list[cp_model.BoolVar]] = defaultdict(list)
            group_day_load: dict[tuple[str, int], list[tuple[int, cp_model.BoolVar]]] = defaultdict(list)

            objective_terms: list[cp_model.LinearExpr] = []

            for s in sessions:
                valid_vals = domains[s.session_id]
                valid_time_indices = sorted({to_idx(d, p) for d, p, _ in valid_vals})
                valid_rooms = sorted({r for _, _, r in valid_vals})
                valid_dp = sorted({(d, p) for d, p, _ in valid_vals})

                start_var = model.NewIntVarFromDomain(
                    cp_model.Domain.FromValues(valid_time_indices),
                    f"start_{s.session_id}",
                )
                end_var = model.NewIntVar(
                    valid_time_indices[0] + s.duration,
                    valid_time_indices[-1] + s.duration,
                    f"end_{s.session_id}",
                )
                model.Add(end_var == start_var + s.duration)
                interval = model.NewIntervalVar(start_var, s.duration, end_var, f"iv_{s.session_id}")

                start_vars[s.session_id] = start_var
                teacher_intervals[s.teacher_id].append(interval)
                group_intervals[s.group_id].append(interval)

                # Room choice booleans + optional intervals for room NoOverlap
                r_bools: dict[str, cp_model.BoolVar] = {}
                for rid in valid_rooms:
                    rb = model.NewBoolVar(f"room_{s.session_id}_{rid}")
                    r_bools[rid] = rb
                    opt_iv = model.NewOptionalIntervalVar(
                        start_var, s.duration, end_var, rb, f"riv_{s.session_id}_{rid}"
                    )
                    room_intervals[rid].append(opt_iv)
                model.AddExactlyOne(list(r_bools.values()))
                room_choice_vars[s.session_id] = r_bools

                # Slot booleans for soft constraints & fixed/rescheduling preferences
                teacher = teachers.get(s.teacher_id)
                pref_slots = set(teacher.preferred_slots) if teacher else set()
                pref_rooms = set(teacher.preferred_rooms) if teacher else set()

                dp_bools: list[cp_model.BoolVar] = []
                for d, p in valid_dp:
                    sb = model.NewBoolVar(f"slot_{s.session_id}_{d}_{p}")
                    slot_choice_vars[(s.session_id, d, p)] = sb
                    dp_bools.append(sb)
                    model.Add(start_var == to_idx(d, p)).OnlyEnforceIf(sb)

                    group_subj_day[(s.group_id, s.subject_id, d)].append(sb)
                    group_day_load[(s.group_id, d)].append((s.duration, sb))
                    for occ_p in range(p, p + s.duration):
                        teacher_occ[(s.teacher_id, d, occ_p)].append(sb)
                        group_occ[(s.group_id, d, occ_p)].append(sb)

                    if weights.avoid_early_lectures > 0 and p == first_p:
                        objective_terms.append(weights.avoid_early_lectures * sb)
                    if weights.avoid_late_lectures > 0 and p + s.duration - 1 == last_p:
                        objective_terms.append(weights.avoid_late_lectures * sb)
                    if weights.respect_preferred_slots > 0 and pref_slots:
                        if any((d, occ_p) not in pref_slots for occ_p in range(p, p + s.duration)):
                            objective_terms.append(weights.respect_preferred_slots * sb)

                model.AddExactlyOne(dp_bools)

                if weights.respect_preferred_slots > 0 and pref_rooms:
                    for rid, rb in r_bools.items():
                        if rid not in pref_rooms:
                            objective_terms.append(weights.respect_preferred_slots * rb)

                # Emergency rescheduling perturbation penalty
                if (
                    reference_assignments is not None
                    and change_penalty_lambda > 0
                    and s.session_id in reference_assignments
                ):
                    ref_d, ref_p, ref_r = reference_assignments[s.session_id]
                    ref_sb = slot_choice_vars.get((s.session_id, ref_d, ref_p))
                    ref_rb = r_bools.get(ref_r)
                    if ref_sb is not None and ref_rb is not None:
                        kept = model.NewBoolVar(f"kept_{s.session_id}")
                        model.AddBoolAnd([ref_sb, ref_rb]).OnlyEnforceIf(kept)
                        model.AddBoolOr([ref_sb.Not(), ref_rb.Not()]).OnlyEnforceIf(kept.Not())
                        objective_terms.append(change_penalty_lambda * (1 - kept))
                    else:
                        # Reference slot/room is no longer valid -> counts as 1 forced change
                        objective_terms.append(change_penalty_lambda)

            # Hard constraints: NoOverlap per teacher, group, and room
            for ivs in teacher_intervals.values():
                if len(ivs) > 1:
                    model.AddNoOverlap(ivs)
            for ivs in group_intervals.values():
                if len(ivs) > 1:
                    model.AddNoOverlap(ivs)
            for ivs in room_intervals.values():
                if len(ivs) > 1:
                    model.AddNoOverlap(ivs)

            # Symmetry breaking: order unfixed sessions of the same teaching assignment
            sessions_by_assign: dict[str, list[str]] = defaultdict(list)
            for s in sessions:
                if s.fixed_slot is None:
                    sessions_by_assign[s.assignment_id].append(s.session_id)
            for sids in sessions_by_assign.values():
                for i in range(len(sids) - 1):
                    model.Add(start_vars[sids[i]] < start_vars[sids[i + 1]])

            # Soft: distribute subjects across days
            if weights.distribute_subjects > 0:
                for (gid, sid, d), vlist in group_subj_day.items():
                    if len(vlist) > 1:
                        excess = model.NewIntVar(0, len(vlist) - 1, f"subj_ex_{gid}_{sid}_{d}")
                        model.Add(excess >= sum(vlist) - 1)
                        objective_terms.append(weights.distribute_subjects * excess)

            # Soft: balance daily workload per group
            if weights.balance_daily_workload > 0:
                max_p = len(teaching_periods)
                for g in problem.student_groups:
                    day_loads = []
                    for d in range(num_days):
                        terms = group_day_load.get((g.id, d), [])
                        ld = model.NewIntVar(0, max_p, f"load_{g.id}_{d}")
                        model.Add(ld == sum(dur * v for dur, v in terms))
                        day_loads.append(ld)
                    if day_loads:
                        mx = model.NewIntVar(0, max_p, f"max_load_{g.id}")
                        mn = model.NewIntVar(0, max_p, f"min_load_{g.id}")
                        model.AddMaxEquality(mx, day_loads)
                        model.AddMinEquality(mn, day_loads)
                        objective_terms.append(weights.balance_daily_workload * (mx - mn))

            # Soft: minimize student & professor idle gaps
            def _add_gap_penalties(
                occ_map: dict[tuple[str, int, int], list[cp_model.BoolVar]],
                entity_ids: list[str],
                weight: int,
                prefix: str,
            ) -> None:
                if weight <= 0 or len(teaching_periods) <= 2:
                    return
                for eid in entity_ids:
                    for d in range(num_days):
                        occ_vars = []
                        for p in teaching_periods:
                            v = model.NewBoolVar(f"{prefix}_occ_{eid}_{d}_{p}")
                            src = occ_map.get((eid, d, p), [])
                            if src:
                                model.Add(v == sum(src))
                            else:
                                model.Add(v == 0)
                            occ_vars.append(v)

                        n_tp = len(teaching_periods)
                        has_before = [model.NewBoolVar(f"{prefix}_hb_{eid}_{d}_{i}") for i in range(n_tp)]
                        has_after = [model.NewBoolVar(f"{prefix}_ha_{eid}_{d}_{i}") for i in range(n_tp)]

                        model.Add(has_before[0] == occ_vars[0])
                        for i in range(1, n_tp):
                            model.AddMaxEquality(has_before[i], [has_before[i - 1], occ_vars[i]])

                        model.Add(has_after[-1] == occ_vars[-1])
                        for i in range(n_tp - 2, -1, -1):
                            model.AddMaxEquality(has_after[i], [has_after[i + 1], occ_vars[i]])

                        for i in range(1, n_tp - 1):
                            gap = model.NewBoolVar(f"{prefix}_gap_{eid}_{d}_{i}")
                            model.Add(gap >= has_before[i - 1] + has_after[i + 1] - occ_vars[i] - 1)
                            objective_terms.append(weight * gap)

            _add_gap_penalties(
                group_occ,
                [g.id for g in problem.student_groups],
                weights.minimize_student_gaps,
                "g",
            )
            _add_gap_penalties(
                teacher_occ,
                [t.id for t in problem.teachers],
                weights.minimize_professor_gaps,
                "t",
            )

            if objective_terms:
                model.Minimize(sum(objective_terms))

            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = float(time_limit_s)
            solver.parameters.random_seed = int(seed)
            solver.parameters.num_search_workers = min(4, os.cpu_count() or 2)

            raw_status = solver.Solve(model)
            status_map: dict[int, SolverStatus] = {
                cp_model.OPTIMAL: "OPTIMAL",
                cp_model.FEASIBLE: "FEASIBLE",
                cp_model.INFEASIBLE: "INFEASIBLE",
                cp_model.MODEL_INVALID: "TIMEOUT",
                cp_model.UNKNOWN: "TIMEOUT",
            }
            status = status_map.get(raw_status, "TIMEOUT")

            assignments: list[ScheduleAssignment] = []
            unscheduled: list[str] = []
            if status in ("OPTIMAL", "FEASIBLE"):
                for s in sessions:
                    idx = solver.Value(start_vars[s.session_id])
                    day, start_p = divmod(idx, ppd)
                    chosen_room = next(
                        rid for rid, rb in room_choice_vars[s.session_id].items() if solver.BooleanValue(rb)
                    )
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
                            room_id=chosen_room,
                        )
                    )
            else:
                unscheduled = [s.session_id for s in sessions]

            gap: float | None = None
            if status == "OPTIMAL":
                gap = 0.0
            elif status == "FEASIBLE" and objective_terms:
                obj = solver.ObjectiveValue()
                bound = solver.BestObjectiveBound()
                if obj > 0:
                    gap = round(max(0.0, (obj - bound) / obj) * 100.0, 2)
                else:
                    gap = 0.0

            return TimetableSolution(
                assignments=assignments,
                unscheduled_sessions=unscheduled,
                metrics=SolverMetrics(
                    algorithm=self.name,
                    status=status,
                    execution_time_s=0.0,
                    nodes_explored=int(solver.NumBranches()),
                    backtracks=int(solver.NumConflicts()),
                    optimality_gap=gap,
                    solver_info={
                        "cp_sat_status": solver.StatusName(raw_status),
                        "wall_time_s": round(solver.WallTime(), 4),
                        "objective_value": solver.ObjectiveValue()
                        if status in ("OPTIMAL", "FEASIBLE")
                        else None,
                        "best_bound": solver.BestObjectiveBound()
                        if status in ("OPTIMAL", "FEASIBLE")
                        else None,
                    },
                ),
                infeasibility_reasons=reasons,
            )

        sol, elapsed, peak_kb = self._measure(_run)
        sol.metrics.execution_time_s = elapsed
        sol.metrics.peak_memory_kb = peak_kb
        return sol
