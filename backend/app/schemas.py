from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from datetime import time, date
from app.models import WeightsGroup, Day, LANE_COUNT

class SwimmerCreate(BaseModel):
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    weights_group: WeightsGroup
    tags: set[str] = set()

class SwimmerOut(SwimmerCreate):
    swimmer_id: int
    has_schedule: bool

class PracticeCreate(BaseModel):
    day: Day
    start_time: time
    end_time: time
    practice_title: str ="N/A"

    @model_validator(mode="after")
    def check_times(self):
        if self.start_time >= self.end_time:
            raise ValueError("Start time must be before end time")
        return self

class PracticeOut(PracticeCreate):
    # Lets FastAPI read the fields straight off a Practice row (practice.day, ...)
    # when a route returns one, instead of needing a dict
    model_config = ConfigDict(from_attributes=True)

    practice_id: int

class PracticeConflictsOut(BaseModel):
    practice_id: int
    week_start: date
    available: list[int]
    conflict: list[int]
    unknown: list[int]

# One class from a swimmer's uploaded calendar, for drawing on the schedule.
# day matches Practice.day (1 = Monday ... 7 = Sunday), so the frontend can
# show a day tab's classes the same way it shows that day's practices.
class ClassBlockOut(BaseModel):
    day: Day
    start_time: time
    end_time: time
    name: str


class LaneUpdate(BaseModel):
    # A lane number from 1 to LANE_COUNT, or None to take the swimmer out of their lane
    lane: Annotated[int, Field(ge=1, le=LANE_COUNT)] | None

class LaneTitleData(BaseModel):
    # Used both ways: sent to PUT .../lane-titles and returned by GET.
    first_lane: Annotated[int, Field(ge=1, le=LANE_COUNT)]
    last_lane: Annotated[int, Field(ge=1, le=LANE_COUNT)]
    # strip_whitespace runs before min_length, so "   " counts as empty
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]

    @model_validator(mode="after")
    def check_lanes(self):
        if self.first_lane > self.last_lane:
            raise ValueError("first_lane can't be after last_lane")
        return self

class LanePlacementOut(BaseModel):
    swimmer_id: int
    lane: int

class LoginRequest(BaseModel):
    username: str
    password: str

class AdminCreate(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)

class PasswordChange(BaseModel):
    password: str = Field(min_length=1)

class AdminAccountOut(BaseModel):
    username: str

class AdminOut(BaseModel):
    # None when nobody is logged in
    username: str | None
