"""Timetable grid builders and visualization helpers."""

from __future__ import annotations

import pandas as pd

from core.models import ProblemDataset, ScheduleAssignment, TimetableSolution


def solution_to_dataframe(problem: ProblemDataset, solution: TimetableSolution) -> pd.DataFrame:
    """Convert a TimetableSolution into a human-readable flat DataFrame."""
    teachers = problem.teacher_map()
    subjects = problem.subject_map()
    groups = problem.group_map()
    rooms = problem.room_map()
    tc = problem.time_config

    rows = []
    for a in sorted(solution.assignments, key=lambda x: (x.day, x.start_period, x.group_id)):
        subj = subjects.get(a.subject_id)
        teacher = teachers.get(a.teacher_id)
        grp = groups.get(a.group_id)
        room = rooms.get(a.room_id)
        day_label = tc.days[a.day] if a.day < len(tc.days) else str(a.day)
        end_p = a.start_period + a.duration - 1
        start_str = tc.period_labels[a.start_period] if a.start_period < len(tc.period_labels) else f"P{a.start_period + 1}"
        end_str = tc.period_labels[end_p] if end_p < len(tc.period_labels) else f"P{end_p + 1}"
        time_range = start_str if a.duration == 1 else f"{start_str.split('-')[0]}-{end_str.split('-')[-1]}"

        rows.append(
            {
                "Session ID": a.session_id,
                "Day": day_label,
                "Period": f"P{a.start_period + 1}" if a.duration == 1 else f"P{a.start_period + 1}-P{end_p + 1}",
                "Time": time_range,
                "Subject": subj.name if subj else a.subject_id,
                "Department": subj.department if subj else "",
                "Student Group": grp.name if grp else a.group_id,
                "Professor": teacher.name if teacher else a.teacher_id,
                "Classroom": room.name if room else a.room_id,
                "Room Type": room.room_type if room else "",
                "Duration": a.duration,
            }
        )
    return pd.DataFrame(rows)


def filter_assignments(
    problem: ProblemDataset,
    solution: TimetableSolution,
    view_mode: str,
    entity_id: str,
) -> list[ScheduleAssignment]:
    """Filter ScheduleAssignment list by view mode and entity ID/name."""
    subjects = problem.subject_map()
    if view_mode == "Student Group":
        return [a for a in solution.assignments if a.group_id == entity_id]
    if view_mode == "Professor":
        return [a for a in solution.assignments if a.teacher_id == entity_id]
    if view_mode == "Classroom":
        return [a for a in solution.assignments if a.room_id == entity_id]
    if view_mode == "Department":
        return [
            a
            for a in solution.assignments
            if subjects.get(a.subject_id) and subjects[a.subject_id].department == entity_id
        ]
    return list(solution.assignments)


def build_timetable_grid(
    problem: ProblemDataset,
    solution: TimetableSolution,
    view_mode: str,
    entity_id: str,
) -> pd.DataFrame:
    """Build a weekly (period x day) DataFrame grid for a given view and entity."""
    tc = problem.time_config
    subjects = problem.subject_map()
    teachers = problem.teacher_map()
    groups = problem.group_map()
    rooms = problem.room_map()
    breaks = set(tc.break_periods)

    grid: dict[str, list[str]] = {day: [] for day in tc.days}
    for p_idx in range(tc.periods_per_day):
        default_val = "Lunch / Break" if p_idx in breaks else "Free"
        for day in tc.days:
            grid[day].append(default_val)

    filtered = filter_assignments(problem, solution, view_mode, entity_id)
    for a in filtered:
        if a.day >= len(tc.days):
            continue
        day_name = tc.days[a.day]
        subj_name = subjects[a.subject_id].name if a.subject_id in subjects else a.subject_id
        teacher_name = teachers[a.teacher_id].name if a.teacher_id in teachers else a.teacher_id
        grp_name = groups[a.group_id].name if a.group_id in groups else a.group_id
        room_name = rooms[a.room_id].name if a.room_id in rooms else a.room_id

        if view_mode == "Student Group":
            cell = f"{subj_name} ({room_name})"
        elif view_mode == "Professor":
            cell = f"{subj_name} [{grp_name} | {room_name}]"
        elif view_mode == "Classroom":
            cell = f"{subj_name} [{grp_name} | {teacher_name}]"
        else:
            cell = f"{subj_name} [{grp_name}]"

        for p in a.occupied_periods():
            if 0 <= p < tc.periods_per_day:
                existing = grid[day_name][p]
                if existing in ("Free", "Lunch / Break"):
                    grid[day_name][p] = cell
                else:
                    grid[day_name][p] = f"{existing} / {cell}"

    index_labels = [
        tc.period_labels[p] if p < len(tc.period_labels) else f"P{p + 1}"
        for p in range(tc.periods_per_day)
    ]
    return pd.DataFrame(grid, index=index_labels)
