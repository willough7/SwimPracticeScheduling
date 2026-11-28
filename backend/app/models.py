"""The database tables, as SQLAlchemy classes.

Each class is one table and each instance one row. `Mapped[...]` says the
Python type of a column, and SQLAlchemy picks the matching database type
(`| None` makes the column nullable). `mapped_column(...)` adds anything
else: primary keys, foreign keys, defaults, lengths.

The attribute names match the old dataclasses (swimmer_id, ics_data, ...),
so code that reads them, like conflicts.py, keeps working.
"""

from dataclasses import dataclass
from datetime import time
from enum import Enum, IntEnum

from sqlalchemy import JSON, CheckConstraint, ForeignKey, String
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

LANE_COUNT = 8


#day lines up with isoweekday()
class Day(IntEnum):
    MONDAY = 1
    TUESDAY = 2
    WEDNESDAY = 3
    THURSDAY = 4
    FRIDAY = 5
    SATURDAY = 6
    SUNDAY = 7

class WeightsGroup(Enum):
    THREE_DAY_A = "THREE_DAY_A"
    THREE_DAY_B = "THREE_DAY_B"
    FOUR_DAY = "FOUR_DAY"


# Enums are stored as plain text ("MONDAY", "FOUR_DAY"). native_enum=False
# avoids Postgres's own ENUM type, which is awkward to change later (adding a
# weights group would need a special migration); a text column just works.
def enum_column(enum_class):
    return SqlEnum(enum_class, native_enum=False, length=20)


class Swimmer(Base):
    __tablename__ = "swimmers"

    swimmer_id: Mapped[int] = mapped_column(primary_key=True)   # the database numbers new rows
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    weights_group: Mapped[WeightsGroup] = mapped_column(enum_column(WeightsGroup))
    # The tags as one JSON list (["100s", "Free"]). The backend never searches
    # by tag (the frontend filters), so a whole table for them isn't needed.
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    ics_data: Mapped[bytes | None]   # the uploaded calendar file, None until one is uploaded

    # Every assignment row for this swimmer: swimmer.assignments
    assignments: Mapped[list["Assignment"]] = relationship(
        back_populates="swimmer", cascade="all, delete-orphan", passive_deletes=True)

    def __init__(self, **kwargs):
        # default=list above only runs when the row is INSERTed into the database.
        # Until then an unsaved Swimmer would have tags=None, so give it an empty
        # list right away too. (A new list each time, so swimmers never share one.)
        kwargs.setdefault("tags", [])
        super().__init__(**kwargs)


class Practice(Base):
    __tablename__ = "practices"
    # The database itself refuses a practice that ends before it starts
    __table_args__ = (CheckConstraint("start_time < end_time", name="practice_starts_before_it_ends"),)

    practice_id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[Day] = mapped_column(enum_column(Day))
    start_time: Mapped[time]
    end_time: Mapped[time]
    practice_title: Mapped[str] = mapped_column(String(100), default="N/A")

    assignments: Mapped[list["Assignment"]] = relationship(
        back_populates="practice", cascade="all, delete-orphan", passive_deletes=True)
    lane_titles: Mapped[list["LaneTitle"]] = relationship(
        back_populates="practice", cascade="all, delete-orphan", passive_deletes=True,
        order_by="LaneTitle.first_lane")


class Assignment(Base):
    """A swimmer assigned to a practice, and the lane they're in (if any).

    The lane lives here instead of in its own table: unassigning a swimmer
    deletes this row, and their lane goes with it automatically.
    """
    __tablename__ = "assignments"
    __table_args__ = (CheckConstraint(f"lane BETWEEN 1 AND {LANE_COUNT}", name="lane_in_pool"),)

    # Two primary key columns together: each (swimmer, practice) pair can only
    # exist once, so assigning twice can't create a duplicate. ondelete="CASCADE"
    # makes the database delete the row when its swimmer or practice is deleted.
    swimmer_id: Mapped[int] = mapped_column(
        ForeignKey("swimmers.swimmer_id", ondelete="CASCADE"), primary_key=True)
    practice_id: Mapped[int] = mapped_column(
        ForeignKey("practices.practice_id", ondelete="CASCADE"), primary_key=True)
    lane: Mapped[int | None]   # None = assigned, but not in a lane yet

    swimmer: Mapped[Swimmer] = relationship(back_populates="assignments")
    practice: Mapped[Practice] = relationship(back_populates="assignments")


class LaneTitle(Base):
    """A label over one lane, or over several lanes side by side:
    first_lane to last_lane, both included (e.g. "Distance" over lanes 6-8)."""
    __tablename__ = "lane_titles"
    __table_args__ = (
        CheckConstraint(f"first_lane >= 1 AND last_lane <= {LANE_COUNT}", name="title_in_pool"),
        CheckConstraint("first_lane <= last_lane", name="title_lanes_in_order"),
    )

    lane_title_id: Mapped[int] = mapped_column(primary_key=True)
    practice_id: Mapped[int] = mapped_column(
        ForeignKey("practices.practice_id", ondelete="CASCADE"))
    first_lane: Mapped[int]
    last_lane: Mapped[int]
    title: Mapped[str] = mapped_column(String(60))

    practice: Mapped[Practice] = relationship(back_populates="lane_titles")


class Admin(Base):
    __tablename__ = "admins"

    username: Mapped[str] = mapped_column(String(100), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(255))


# Not a table: the result of a conflict check, never saved
@dataclass
class SwimmerStatuses:
    available: list[int]
    conflict: list[int]
    unknown: list[int]
