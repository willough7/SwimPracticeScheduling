"""Tests for the database tables in app/models.py.

These save rows straight through a session (the `db` fixture from conftest),
without the API, to check the rules the database itself enforces: ids,
defaults, foreign keys, cascades, and CHECK constraints.
"""

from datetime import date, time, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Assignment, Day, LaneTitle, Practice, Swimmer, WeightsGroup


# ---------- helpers ----------

def add_swimmer(db, **overrides) -> Swimmer:
    """Save a valid Swimmer, so each test only spells out what it cares about."""
    values = dict(first_name="Test", last_name="Swimmer", weights_group=WeightsGroup.THREE_DAY_A)
    values.update(overrides)
    swimmer = Swimmer(**values)
    db.add(swimmer)
    db.commit()
    return swimmer

def add_practice(db, **overrides) -> Practice:
    """Save a valid Practice (Tuesday 6:00-8:00) unless a test overrides a field."""
    values = dict(day=Day.TUESDAY, start_time=time(6, 0), end_time=time(8, 0))
    values.update(overrides)
    practice = Practice(**values)
    db.add(practice)
    db.commit()
    return practice

def count(db, table) -> int:
    return len(db.scalars(select(table)).all())


# ---------- Day ----------

@pytest.mark.parametrize("offset", range(7))
def test_day_values_match_isoweekday(offset):
    # 2026-11-09 is a Monday; walk through the whole week.
    # The conflict check relies on Day(d.isoweekday()) giving the right day.
    d = date(2026, 11, 9) + timedelta(days=offset)
    assert Day(d.isoweekday()).name == d.strftime("%A").upper()


# ---------- Swimmer ----------

def test_saved_swimmers_get_increasing_ids(db):
    first = add_swimmer(db)
    second = add_swimmer(db)

    assert first.swimmer_id == 1
    assert second.swimmer_id == 2

def test_swimmer_defaults(db):
    swimmer = add_swimmer(db)

    assert swimmer.tags == []
    assert swimmer.ics_data is None

def test_unsaved_swimmer_already_has_empty_tags():
    # Code like the conflict check works with swimmers that were never saved
    swimmer = Swimmer(first_name="Test", last_name="Swimmer", weights_group=WeightsGroup.FOUR_DAY)

    assert swimmer.tags == []

def test_swimmers_do_not_share_a_tags_list(db):
    # default=list (not default=[]) gives each new swimmer its own empty list
    a = add_swimmer(db)
    b = add_swimmer(db)
    a.tags = ["Distance"]
    db.commit()

    assert b.tags == []

def test_tags_and_calendar_round_trip(db):
    swimmer = add_swimmer(db, tags=["IM", "Breast"], ics_data=b"BEGIN:VCALENDAR")
    db.expire_all()   # forget what's in memory, so the next read comes from the database

    loaded = db.get(Swimmer, swimmer.swimmer_id)
    assert loaded.tags == ["IM", "Breast"]
    assert loaded.ics_data == b"BEGIN:VCALENDAR"

def test_enums_come_back_as_enums(db):
    swimmer = add_swimmer(db, weights_group=WeightsGroup.FOUR_DAY)
    practice = add_practice(db, day=Day.SATURDAY)
    db.expire_all()

    assert db.get(Swimmer, swimmer.swimmer_id).weights_group is WeightsGroup.FOUR_DAY
    assert db.get(Practice, practice.practice_id).day is Day.SATURDAY


# ---------- Practice ----------

def test_practice_title_defaults_to_na(db):
    assert add_practice(db).practice_title == "N/A"

@pytest.mark.parametrize("start, end", [
    (time(8, 0), time(6, 0)),   # ends before it starts
    (time(6, 0), time(6, 0)),   # zero length
])
def test_practice_must_start_before_it_ends(db, start, end):
    with pytest.raises(IntegrityError):
        add_practice(db, start_time=start, end_time=end)


# ---------- Assignment ----------

def test_assignment_links_swimmer_and_practice_both_ways(db):
    swimmer = add_swimmer(db)
    practice = add_practice(db)
    db.add(Assignment(swimmer_id=swimmer.swimmer_id, practice_id=practice.practice_id))
    db.commit()

    assert [a.swimmer for a in practice.assignments] == [swimmer]
    assert [a.practice for a in swimmer.assignments] == [practice]

def test_assignment_starts_with_no_lane(db):
    swimmer, practice = add_swimmer(db), add_practice(db)
    assignment = Assignment(swimmer_id=swimmer.swimmer_id, practice_id=practice.practice_id)
    db.add(assignment)
    db.commit()

    assert assignment.lane is None

def test_same_assignment_twice_is_refused(db):
    # The two-column primary key: each (swimmer, practice) pair exists once
    swimmer, practice = add_swimmer(db), add_practice(db)
    db.add(Assignment(swimmer_id=swimmer.swimmer_id, practice_id=practice.practice_id))
    db.commit()

    db.add(Assignment(swimmer_id=swimmer.swimmer_id, practice_id=practice.practice_id))
    with pytest.raises(IntegrityError):
        db.commit()

def test_assignment_to_missing_practice_is_refused(db):
    # The foreign key (SQLite only checks it with the PRAGMA from db.make_engine)
    swimmer = add_swimmer(db)

    db.add(Assignment(swimmer_id=swimmer.swimmer_id, practice_id=99))
    with pytest.raises(IntegrityError):
        db.commit()

@pytest.mark.parametrize("lane", [0, 9])
def test_lane_must_be_in_the_pool(db, lane):
    swimmer, practice = add_swimmer(db), add_practice(db)

    db.add(Assignment(swimmer_id=swimmer.swimmer_id, practice_id=practice.practice_id, lane=lane))
    with pytest.raises(IntegrityError):
        db.commit()


# ---------- Cascades: deleting cleans up after itself ----------

def test_deleting_swimmer_deletes_their_assignments(db):
    swimmer, practice = add_swimmer(db), add_practice(db)
    db.add(Assignment(swimmer_id=swimmer.swimmer_id, practice_id=practice.practice_id, lane=3))
    db.commit()

    db.delete(swimmer)
    db.commit()

    assert count(db, Assignment) == 0
    assert count(db, Practice) == 1   # the practice itself stays

def test_deleting_practice_deletes_its_assignments_and_lane_titles(db):
    swimmer, practice = add_swimmer(db), add_practice(db)
    db.add(Assignment(swimmer_id=swimmer.swimmer_id, practice_id=practice.practice_id))
    db.add(LaneTitle(practice_id=practice.practice_id, first_lane=1, last_lane=4, title="Sprint"))
    db.commit()

    db.delete(practice)
    db.commit()

    assert count(db, Assignment) == 0
    assert count(db, LaneTitle) == 0
    assert count(db, Swimmer) == 1   # the swimmer stays


# ---------- LaneTitle ----------

def test_practice_lane_titles_come_sorted_by_first_lane(db):
    practice = add_practice(db)
    db.add(LaneTitle(practice_id=practice.practice_id, first_lane=6, last_lane=8, title="Distance"))
    db.add(LaneTitle(practice_id=practice.practice_id, first_lane=1, last_lane=2, title="Sprint"))
    db.commit()
    db.expire_all()

    titles = db.get(Practice, practice.practice_id).lane_titles
    assert [t.title for t in titles] == ["Sprint", "Distance"]

@pytest.mark.parametrize("first, last", [(0, 2), (7, 9), (5, 3)])
def test_lane_title_lanes_must_make_sense(db, first, last):
    practice = add_practice(db)

    db.add(LaneTitle(practice_id=practice.practice_id, first_lane=first, last_lane=last, title="X"))
    with pytest.raises(IntegrityError):
        db.commit()
