from enum import Enum, IntEnum
from dataclasses import dataclass, field
from datetime import time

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

@dataclass
class Swimmer:
    first_name: str
    last_name: str
    swimmer_id: int
    weights_group: WeightsGroup
    tags: set[str] = field(default_factory=set)
    ics_data: bytes | None = None

@dataclass
class Practice:
    practice_id: int
    day: Day
    start_time: time
    end_time: time
    practice_title: str = "N/A"

    def __post_init__(self):
        if self.start_time >= self.end_time:
            raise ValueError("end time must be after start time")

@dataclass(frozen=True)
class Assignment:
    swimmer_id: int
    practice_id: int

@dataclass(frozen=True)
class LaneTitle:
    # A label over one lane, or over several lanes side by side:
    # first_lane to last_lane, both included (e.g. "Distance" over lanes 6-8)
    first_lane: int
    last_lane: int
    title: str

@dataclass
class SwimmerStatuses:
    available: list[int]
    conflict: list[int]
    unknown: list[int]