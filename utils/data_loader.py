"""Dataset loading, JSON preset management, and CSV import/validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from core.models import (
    Classroom,
    ProblemDataset,
    StudentGroup,
    Subject,
    Teacher,
    TeachingAssignment,
    TimeSlotConfig,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

PRESET_FILES = {
    "Small": DATA_DIR / "small_demo.json",
    "Medium": DATA_DIR / "medium_demo.json",
    "Large": DATA_DIR / "large_demo.json",
}


def load_preset_dataset(size: str) -> ProblemDataset:
    """Load one of the built-in synthetic university datasets ('Small', 'Medium', 'Large')."""
    if size not in PRESET_FILES:
        raise ValueError(f"Unknown preset '{size}'. Choose from {list(PRESET_FILES.keys())}.")
    path = PRESET_FILES[size]
    raw = json.loads(path.read_text(encoding="utf-8"))
    return ProblemDataset.model_validate(raw)


def parse_slot_list(raw_val: Any) -> list[tuple[int, int]]:
    """Parse semicolon-separated 'day:period' strings such as '0:0;0:1' into tuples."""
    if raw_val is None or (isinstance(raw_val, float) and pd.isna(raw_val)):
        return []
    text = str(raw_val).strip()
    if not text:
        return []
    result: list[tuple[int, int]] = []
    for token in text.split(";"):
        token = token.strip()
        if not token:
            continue
        parts = token.split(":")
        if len(parts) != 2:
            raise ValueError(f"Invalid slot token '{token}'. Expected 'day_idx:period_idx'.")
        result.append((int(parts[0]), int(parts[1])))
    return result


def parse_fixed_slots(raw_val: Any) -> list[tuple[int, int, str]]:
    """Parse semicolon-separated 'day:period:room_id' strings into tuples."""
    if raw_val is None or (isinstance(raw_val, float) and pd.isna(raw_val)):
        return []
    text = str(raw_val).strip()
    if not text:
        return []
    result: list[tuple[int, int, str]] = []
    for token in text.split(";"):
        token = token.strip()
        if not token:
            continue
        parts = token.split(":")
        if len(parts) != 3:
            raise ValueError(
                f"Invalid fixed slot '{token}'. Expected 'day_idx:period_idx:room_id' (e.g. '0:0:R101')."
            )
        result.append((int(parts[0]), int(parts[1]), parts[2].strip()))
    return result


def load_from_csv_frames(
    teachers_df: pd.DataFrame,
    classrooms_df: pd.DataFrame,
    groups_df: pd.DataFrame,
    subjects_df: pd.DataFrame,
    assignments_df: pd.DataFrame,
    time_config: TimeSlotConfig | None = None,
    name: str = "Custom CSV Dataset",
) -> ProblemDataset:
    """Validate and construct a ProblemDataset from uploaded CSV DataFrames."""
    required_cols = {
        "teachers": {"id", "name"},
        "classrooms": {"id", "name", "capacity", "room_type"},
        "groups": {"id", "name", "student_count"},
        "subjects": {"id", "name", "weekly_sessions", "session_duration", "room_type"},
        "assignments": {"id", "teacher_id", "subject_id", "group_id"},
    }
    for label, df, req in [
        ("teachers", teachers_df, required_cols["teachers"]),
        ("classrooms", classrooms_df, required_cols["classrooms"]),
        ("student_groups", groups_df, required_cols["groups"]),
        ("subjects", subjects_df, required_cols["subjects"]),
        ("assignments", assignments_df, required_cols["assignments"]),
    ]:
        missing = req - set(df.columns)
        if missing:
            raise ValueError(f"CSV '{label}' is missing required columns: {sorted(missing)}")

    teachers = [
        Teacher(
            id=str(row["id"]).strip(),
            name=str(row["name"]).strip(),
            department=str(row.get("department", "General")).strip(),
            unavailable_slots=parse_slot_list(row.get("unavailable_slots", "")),
            preferred_slots=parse_slot_list(row.get("preferred_slots", "")),
        )
        for _, row in teachers_df.iterrows()
    ]
    classrooms = [
        Classroom(
            id=str(row["id"]).strip(),
            name=str(row["name"]).strip(),
            capacity=int(row["capacity"]),
            room_type=str(row["room_type"]).strip(),
        )
        for _, row in classrooms_df.iterrows()
    ]
    groups = [
        StudentGroup(
            id=str(row["id"]).strip(),
            name=str(row["name"]).strip(),
            department=str(row.get("department", "General")).strip(),
            semester=int(row.get("semester", 1)),
            student_count=int(row["student_count"]),
        )
        for _, row in groups_df.iterrows()
    ]
    subjects = [
        Subject(
            id=str(row["id"]).strip(),
            name=str(row["name"]).strip(),
            department=str(row.get("department", "General")).strip(),
            weekly_sessions=int(row["weekly_sessions"]),
            session_duration=int(row["session_duration"]),
            room_type=str(row["room_type"]).strip(),
        )
        for _, row in subjects_df.iterrows()
    ]
    assignments = [
        TeachingAssignment(
            id=str(row["id"]).strip(),
            teacher_id=str(row["teacher_id"]).strip(),
            subject_id=str(row["subject_id"]).strip(),
            group_id=str(row["group_id"]).strip(),
        )
        for _, row in assignments_df.iterrows()
    ]

    return ProblemDataset(
        name=name,
        time_config=time_config or TimeSlotConfig(),
        teachers=teachers,
        classrooms=classrooms,
        student_groups=groups,
        subjects=subjects,
        assignments=assignments,
    )
