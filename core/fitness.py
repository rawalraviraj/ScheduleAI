"""Soft constraint evaluation and weighted penalty calculation."""

from __future__ import annotations

from collections import defaultdict

from core.models import (
    ProblemDataset,
    ScheduleAssignment,
    SoftConstraintWeights,
)


def _count_idle_gaps(
    occupied_by_day: dict[int, list[int]],
    break_periods: set[int],
) -> int:
    """Count non-break idle periods between the first and last lecture of each day."""
    gaps = 0
    for periods in occupied_by_day.values():
        if len(periods) <= 1:
            continue
        sorted_p = sorted(set(periods))
        occ_set = set(sorted_p)
        for p in range(sorted_p[0], sorted_p[-1] + 1):
            if p not in occ_set and p not in break_periods:
                gaps += 1
    return gaps


def evaluate_soft_constraints(
    problem: ProblemDataset,
    assignments: list[ScheduleAssignment],
    weights: SoftConstraintWeights,
) -> tuple[dict[str, float], float, int, int]:
    """Compute raw violations S_i, weighted penalty P = sum(w_i * S_i), and idle counts.

    Returns:
        (soft_breakdown, total_penalty, student_idle_periods, professor_idle_periods)
    """
    tc = problem.time_config
    break_set = set(tc.break_periods)
    teaching_periods = tc.teaching_periods()
    first_teaching_p = teaching_periods[0] if teaching_periods else 0
    last_teaching_p = teaching_periods[-1] if teaching_periods else tc.periods_per_day - 1
    teachers = problem.teacher_map()

    group_day_periods: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    teacher_day_periods: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    group_day_rooms: dict[str, dict[int, list[tuple[int, str]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    group_subject_day_counts: dict[tuple[str, str, int], int] = defaultdict(int)

    early_count = 0
    late_count = 0
    pref_violations = 0

    for a in assignments:
        occ = a.occupied_periods()
        for p in occ:
            group_day_periods[a.group_id][a.day].append(p)
            teacher_day_periods[a.teacher_id][a.day].append(p)
        group_day_rooms[a.group_id][a.day].append((a.start_period, a.room_id))
        group_subject_day_counts[(a.group_id, a.subject_id, a.day)] += 1

        if a.start_period == first_teaching_p:
            early_count += 1
        if occ and occ[-1] == last_teaching_p:
            late_count += 1

        teacher = teachers.get(a.teacher_id)
        if teacher is not None:
            if teacher.preferred_slots:
                pref_set = set(teacher.preferred_slots)
                if any((a.day, p) not in pref_set for p in occ):
                    pref_violations += 1
            if teacher.preferred_rooms and a.room_id not in teacher.preferred_rooms:
                pref_violations += 1

    student_gaps = sum(
        _count_idle_gaps(day_map, break_set) for day_map in group_day_periods.values()
    )
    professor_gaps = sum(
        _count_idle_gaps(day_map, break_set) for day_map in teacher_day_periods.values()
    )

    # Daily workload imbalance: sum across groups of (max_daily_periods - min_daily_periods)
    workload_imbalance = 0
    num_days = len(tc.days)
    for g in problem.student_groups:
        day_map = group_day_periods.get(g.id, {})
        counts = [len(day_map.get(d, [])) for d in range(num_days)]
        if any(counts):
            workload_imbalance += max(counts) - min(counts)

    # Subject distribution: extra sessions of the same subject on the same day
    same_day_subject_excess = sum(
        max(0, cnt - 1) for cnt in group_subject_day_counts.values()
    )

    # Room changes: consecutive sessions for a group on the same day in different rooms
    room_changes = 0
    for day_map in group_day_rooms.values():
        for entries in day_map.values():
            if len(entries) <= 1:
                continue
            ordered = sorted(entries, key=lambda x: x[0])
            for i in range(1, len(ordered)):
                if ordered[i][1] != ordered[i - 1][1]:
                    room_changes += 1

    raw_counts = {
        "minimize_student_gaps": float(student_gaps),
        "minimize_professor_gaps": float(professor_gaps),
        "balance_daily_workload": float(workload_imbalance),
        "avoid_early_lectures": float(early_count),
        "avoid_late_lectures": float(late_count),
        "distribute_subjects": float(same_day_subject_excess),
        "minimize_room_changes": float(room_changes),
        "respect_preferred_slots": float(pref_violations),
    }

    weighted_breakdown = {
        k: round(raw_counts[k] * float(getattr(weights, k)), 4) for k in raw_counts
    }
    total_penalty = round(sum(weighted_breakdown.values()), 4)
    return weighted_breakdown, total_penalty, student_gaps, professor_gaps
