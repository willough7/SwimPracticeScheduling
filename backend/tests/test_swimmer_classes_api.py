"""Tests for GET /swimmers/{swimmer_id}/classes?week=YYYY-MM-DD.

This is what the calendar uses to draw a swimmer's classes next to their
practices when the schedule is filtered to that one swimmer. The parsing is
tested in test_ics_parser.py (class_events_for_week); these tests check the
HTTP side: the response shape, the day numbers, and the 404/422 errors.

sample_schedule.ics, week of Mon 2026-11-09 (see test_ics_parser.py):
    Mon  CS 101            9:00-9:50
    Tue  MATH 210          13:00-14:15
    Wed  CS 101            9:00-9:50
    Thu  MATH 210          13:00-14:15
    Thu  Advising Meeting  15:00-15:30
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import Swimmer, WeightsGroup

client = TestClient(app)

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_ICS = (FIXTURES / "sample_schedule.ics").read_bytes()
EMPTY_ICS = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//test//EN\r\nEND:VCALENDAR\r\n"

VALID_SWIMMER = {
    "first_name": "Austin",
    "last_name": "Willoughby",
    "weights_group": "FOUR_DAY",
    "tags": ["100s", "Sprint"],
}

SAMPLE_WEEK_CLASSES = [
    {"day": 1, "start_time": "09:00:00", "end_time": "09:50:00", "name": "CS 101"},
    {"day": 2, "start_time": "13:00:00", "end_time": "14:15:00", "name": "MATH 210"},
    {"day": 3, "start_time": "09:00:00", "end_time": "09:50:00", "name": "CS 101"},
    {"day": 4, "start_time": "13:00:00", "end_time": "14:15:00", "name": "MATH 210"},
    {"day": 4, "start_time": "15:00:00", "end_time": "15:30:00", "name": "Advising Meeting"},
]

def create_swimmer(**overrides) -> dict:
    """POST a valid swimmer, with any fields overridden, and return the response body."""
    response = client.post("/swimmers", json={**VALID_SWIMMER, **overrides})
    assert response.status_code == 201
    return response.json()

def upload_schedule(swimmer_id: int, data: bytes):
    response = client.put(
        f"/swimmers/{swimmer_id}/schedule",
        files={"file": ("schedule.ics", data, "text/calendar")},
    )
    assert response.status_code == 200

def get_classes(swimmer_id: int, week: str):
    return client.get(f"/swimmers/{swimmer_id}/classes", params={"week": week})

def test_classes_returns_the_weeks_classes_by_day():
    swimmer_id = create_swimmer()["swimmer_id"]
    upload_schedule(swimmer_id, SAMPLE_ICS)

    response = get_classes(swimmer_id, "2026-11-09")

    assert response.status_code == 200
    assert response.json() == SAMPLE_WEEK_CLASSES

def test_classes_midweek_date_gives_the_same_week():
    # Any date in the week works, like the conflicts endpoint: it's rounded back to Monday
    swimmer_id = create_swimmer()["swimmer_id"]
    upload_schedule(swimmer_id, SAMPLE_ICS)

    response = get_classes(swimmer_id, "2026-11-12")   # a Thursday

    assert response.status_code == 200
    assert response.json() == SAMPLE_WEEK_CLASSES

def test_classes_sunday_belongs_to_the_week_before():
    swimmer_id = create_swimmer()["swimmer_id"]
    upload_schedule(swimmer_id, SAMPLE_ICS)

    response = get_classes(swimmer_id, "2026-11-15")   # Sunday

    assert response.json() == SAMPLE_WEEK_CLASSES

def test_classes_only_include_that_week():
    # Week of Nov 16: CS 101 MWF, MATH 210 TU/TH, plus Friday's Exam Review.
    # No Advising Meeting (that was a one-off on Nov 12).
    swimmer_id = create_swimmer()["swimmer_id"]
    upload_schedule(swimmer_id, SAMPLE_ICS)

    body = get_classes(swimmer_id, "2026-11-16").json()

    names = [c["name"] for c in body]
    assert "Advising Meeting" not in names
    assert {"day": 5, "start_time": "18:00:00", "end_time": "19:00:00",
            "name": "Exam Review"} in body

def test_classes_for_swimmer_without_a_schedule_is_empty():
    # No calendar uploaded: nothing to draw. The frontend tells "no calendar"
    # apart from "no classes" with the swimmer's has_schedule field.
    swimmer_id = create_swimmer()["swimmer_id"]

    response = get_classes(swimmer_id, "2026-11-09")

    assert response.status_code == 200
    assert response.json() == []

def test_classes_for_empty_calendar_is_empty():
    swimmer_id = create_swimmer()["swimmer_id"]
    upload_schedule(swimmer_id, EMPTY_ICS)

    response = get_classes(swimmer_id, "2026-11-09")

    assert response.status_code == 200
    assert response.json() == []

def test_classes_are_only_that_swimmers():
    with_schedule = create_swimmer(first_name="Has")["swimmer_id"]
    without = create_swimmer(first_name="None")["swimmer_id"]
    upload_schedule(with_schedule, SAMPLE_ICS)

    assert get_classes(without, "2026-11-09").json() == []

@pytest.mark.real_login
def test_classes_work_without_logging_in(db):
    # Swimmers look up their own classes without an admin account. With the
    # real login check on, POST /swimmers would be refused, so the swimmer
    # goes straight into the database instead.
    swimmer = Swimmer(first_name="Austin", last_name="Willoughby",
                      weights_group=WeightsGroup.FOUR_DAY, tags=[], ics_data=SAMPLE_ICS)
    db.add(swimmer)
    db.commit()

    response = get_classes(swimmer.swimmer_id, "2026-11-09")

    assert response.status_code == 200
    assert response.json() == SAMPLE_WEEK_CLASSES

def test_classes_for_missing_swimmer_returns_404():
    response = get_classes(999, "2026-11-09")

    assert response.status_code == 404
    assert response.json()["detail"] == "Swimmer not found"

def test_classes_without_week_returns_422():
    swimmer_id = create_swimmer()["swimmer_id"]

    response = client.get(f"/swimmers/{swimmer_id}/classes")

    assert response.status_code == 422

def test_classes_with_invalid_week_returns_422():
    swimmer_id = create_swimmer()["swimmer_id"]

    response = get_classes(swimmer_id, "banana")

    assert response.status_code == 422
