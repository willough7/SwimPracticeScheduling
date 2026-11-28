"""Tests for lane titles: GET and PUT /practices/{practice_id}/lane-titles.

A title labels one lane or several lanes side by side (first_lane to
last_lane, both included), like a merged cell. PUT replaces all of a
practice's titles at once.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from sqlalchemy import select

from app.models import LaneTitle

client = TestClient(app)

VALID_PRACTICE = {
    "day": 2,
    "start_time": "06:00:00",
    "end_time": "07:30:00",
    "practice_title": "Morning Swim",
}

def create_practice() -> int:
    response = client.post("/practices", json=VALID_PRACTICE)
    assert response.status_code == 201
    return response.json()["practice_id"]

def title(first: int, last: int, text: str) -> dict:
    return {"first_lane": first, "last_lane": last, "title": text}

def put_titles(practice_id: int, titles: list[dict]):
    return client.put(f"/practices/{practice_id}/lane-titles", json=titles)

def get_titles(practice_id: int) -> list[dict]:
    response = client.get(f"/practices/{practice_id}/lane-titles")
    assert response.status_code == 200
    return response.json()


def test_titles_start_empty():
    assert get_titles(create_practice()) == []

def test_put_saves_titles_sorted_by_first_lane():
    practice_id = create_practice()

    response = put_titles(practice_id, [title(6, 8, "Distance"), title(1, 2, "Sprint")])

    assert response.status_code == 200
    expected = [title(1, 2, "Sprint"), title(6, 8, "Distance")]
    assert response.json() == expected
    assert get_titles(practice_id) == expected

def test_put_replaces_the_old_titles():
    practice_id = create_practice()
    put_titles(practice_id, [title(1, 8, "Everyone")])

    put_titles(practice_id, [title(3, 3, "IM")])

    assert get_titles(practice_id) == [title(3, 3, "IM")]

def test_empty_list_removes_all_titles():
    practice_id = create_practice()
    put_titles(practice_id, [title(1, 4, "Sprint")])

    assert put_titles(practice_id, []).status_code == 200
    assert get_titles(practice_id) == []

def test_titles_are_trimmed():
    practice_id = create_practice()

    put_titles(practice_id, [title(1, 1, "  Kick  ")])

    assert get_titles(practice_id) == [title(1, 1, "Kick")]

def test_titles_side_by_side_are_fine():
    practice_id = create_practice()

    response = put_titles(practice_id, [title(1, 4, "Sprint"), title(5, 8, "Distance")])

    assert response.status_code == 200

def test_overlapping_titles_are_422_error():
    practice_id = create_practice()
    put_titles(practice_id, [title(1, 1, "Kept")])

    response = put_titles(practice_id, [title(1, 4, "Sprint"), title(4, 8, "Distance")])

    assert response.status_code == 422
    assert response.json() == {"detail": "Lane titles can't overlap"}
    assert get_titles(practice_id) == [title(1, 1, "Kept")]   # nothing changed

@pytest.mark.parametrize("bad", [
    title(0, 2, "Sprint"),        # no lane 0
    title(7, 9, "Distance"),      # no lane 9
    title(5, 3, "Backwards"),     # first after last
    title(1, 2, ""),              # empty
    title(1, 2, "   "),           # empty once trimmed
    title(1, 2, "x" * 61),        # too long
])
def test_invalid_title_is_422_error(bad):
    practice_id = create_practice()

    assert put_titles(practice_id, [bad]).status_code == 422
    assert get_titles(practice_id) == []

def test_titles_only_belong_to_their_practice():
    first, second = create_practice(), create_practice()

    put_titles(first, [title(1, 8, "Everyone")])

    assert get_titles(second) == []

def test_missing_practice_is_404_error():
    assert client.get("/practices/1/lane-titles").status_code == 404
    assert put_titles(1, []).status_code == 404

def test_deleting_practice_removes_its_titles(db):
    practice_id = create_practice()
    put_titles(practice_id, [title(1, 8, "Everyone")])

    client.delete(f"/practices/{practice_id}")

    assert db.scalars(select(LaneTitle)).all() == []
