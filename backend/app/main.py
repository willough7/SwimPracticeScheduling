from datetime import date

from fastapi import Cookie, Depends, FastAPI, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.schemas import (SwimmerCreate, SwimmerOut, PracticeCreate, PracticeOut, PracticeConflictsOut,
                         ClassBlockOut,
                         LaneUpdate, LanePlacementOut, LoginRequest, AdminOut,
                         AdminCreate, PasswordChange, AdminAccountOut, LaneTitleData)
from app.db import get_db
from app.models import Swimmer, Practice, Day, Assignment, LaneTitle
from app.ics_parser import parse_calendar, monday_of, class_events_for_week
from app.conflicts import get_swimmers_status_for_practice
from app.export import build_week_workbook
from app import admin_accounts
from app.auth import current_admin, require_admin, start_session, end_session, end_sessions_for


# The tables are created and updated by Alembic migrations, not by the app:
# run `alembic upgrade head` (from backend/) before starting the server.
app = FastAPI(title="Swim Practice Scheduler")

def swimmer_to_swimmerout(swimmer: Swimmer) -> SwimmerOut:
    return SwimmerOut(
        first_name=swimmer.first_name,
        last_name=swimmer.last_name,
        weights_group=swimmer.weights_group,
        tags=swimmer.tags,
        swimmer_id=swimmer.swimmer_id,
        has_schedule=swimmer.ics_data is not None
        )

# Every route that touches data takes `db: Session = Depends(get_db)`: one
# database session for this request. Changes are only saved by db.commit().

def find_swimmer(db: Session, swimmer_id: int) -> Swimmer:
    """The swimmer, or a 404 if there isn't one with that id."""
    swimmer = db.get(Swimmer, swimmer_id)   # looks a row up by its primary key
    if (swimmer is None):
        raise HTTPException(status_code=404, detail="Swimmer not found")
    return swimmer

def find_practice(db: Session, practice_id: int) -> Practice:
    """The practice, or a 404 if there isn't one with that id."""
    practice = db.get(Practice, practice_id)
    if (practice is None):
        raise HTTPException(status_code=404, detail="Practice not found")
    return practice

def find_assignment(db: Session, practice_id: int, swimmer_id: int) -> Assignment:
    """The assignment, or the right 404: missing practice, missing swimmer,
    or both exist but the swimmer isn't assigned to that practice."""
    find_practice(db, practice_id)
    find_swimmer(db, swimmer_id)
    # Assignment has a two-column primary key, so get() takes both parts
    assignment = db.get(Assignment, {"swimmer_id": swimmer_id, "practice_id": practice_id})
    if (assignment is None):
        raise HTTPException(status_code=404, detail="Swimmer is not assigned to this practice")
    return assignment


# ---------- Admin login ----------
# Routes that create, edit, or delete have dependencies=[Depends(require_admin)],
# which answers 401 unless an admin is logged in. Everything else, including
# viewing and uploading a swimmer's own calendar, works without logging in.

# No lockout after wrong passwords: a deliberate choice (see README), so a
# strong admin password is what keeps guessing impractical.
@app.post("/auth/login", response_model=AdminOut)
def login(data: LoginRequest, response: Response, db: Session = Depends(get_db)):
    admin = admin_accounts.check_login(db, data.username, data.password)
    if (admin is None):
        # Same message for an unknown username and a wrong password, so the
        # response doesn't reveal which usernames exist
        raise HTTPException(status_code=401, detail="Wrong username or password")

    start_session(response, admin)
    return AdminOut(username=admin)

@app.post("/auth/logout", status_code=204)
def logout(response: Response, admin_session: str | None = Cookie(default=None)):
    end_session(response, admin_session)

# Who is logged in, so the frontend knows whether to show the editing controls
@app.get("/auth/me", response_model=AdminOut)
def who_am_i(admin: str | None = Depends(current_admin)):
    return AdminOut(username=admin)


# ---------- Admin accounts ----------
# Logged-in admins manage each other's accounts here. The command-line tool
# (python -m app.manage_admins) still works too, and is how the first account is made.

@app.get("/admins", response_model=list[AdminAccountOut], dependencies=[Depends(require_admin)])
def get_admins(db: Session = Depends(get_db)):
    return [AdminAccountOut(username=name) for name in admin_accounts.usernames(db)]

@app.post("/admins", status_code=201, response_model=AdminAccountOut, dependencies=[Depends(require_admin)])
def create_admin(data: AdminCreate, db: Session = Depends(get_db)):
    name = admin_accounts.normalize_username(data.username)
    if (name == ""):
        # min_length=1 lets "   " through, but it's empty once the spaces are trimmed
        raise HTTPException(status_code=422, detail="The username can't be empty")
    if (admin_accounts.account_exists(db, name)):
        # 409 Conflict: without this check, "creating" would silently change
        # the existing admin's password
        raise HTTPException(status_code=409, detail="An admin with that username already exists")
    admin_accounts.set_password(db, name, data.password)
    return AdminAccountOut(username=name)

@app.put("/admins/{username}/password", status_code=204)
def change_admin_password(username: str, data: PasswordChange,
                          admin: str = Depends(require_admin),
                          admin_session: str | None = Cookie(default=None),
                          db: Session = Depends(get_db)):
    name = admin_accounts.normalize_username(username)
    if (not admin_accounts.account_exists(db, name)):
        raise HTTPException(status_code=404, detail="Admin not found")
    admin_accounts.set_password(db, name, data.password)
    # Logins made with the old password stop working. If you changed your own
    # password, the browser you did it from stays logged in.
    end_sessions_for(name, keep_token=admin_session if (name == admin) else None)

@app.delete("/admins/{username}", status_code=204)
def delete_admin(username: str, admin: str = Depends(require_admin), db: Session = Depends(get_db)):
    name = admin_accounts.normalize_username(username)
    # Blocking this also means there's always at least one admin left:
    # whoever is deleting is logged in, so their account still exists.
    if (name == admin):
        raise HTTPException(status_code=400, detail="You can't delete your own account")
    if (not admin_accounts.remove_account(db, name)):
        raise HTTPException(status_code=404, detail="Admin not found")
    # Without this, a deleted admin would stay logged in until their session ran out
    end_sessions_for(name)


@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/swimmers", status_code=201, response_model=SwimmerOut, dependencies=[Depends(require_admin)])
def create_swimmer(data: SwimmerCreate, db: Session = Depends(get_db)):
    swimmer = Swimmer(first_name=data.first_name, last_name=data.last_name,
                      weights_group=data.weights_group, tags=sorted(data.tags))
    db.add(swimmer)
    db.commit()   # the INSERT happens here, and the database gives the swimmer its id
    return swimmer_to_swimmerout(swimmer)

@app.get("/swimmers", response_model=list[SwimmerOut])
def get_swimmers(db: Session = Depends(get_db)):
    # select(...) builds the query; db.scalars(...) runs it and gives back Swimmer objects
    all_swimmers = db.scalars(select(Swimmer).order_by(Swimmer.swimmer_id))
    return [swimmer_to_swimmerout(s) for s in all_swimmers]

@app.get("/swimmers/{swimmer_id}", response_model=SwimmerOut)
def get_swimmer(swimmer_id: int, db: Session = Depends(get_db)):
    return swimmer_to_swimmerout(find_swimmer(db, swimmer_id))

# PUT replaces the swimmer's details with the ones sent. The id stays the same,
# so their assignments still point at them, and their uploaded calendar is kept
# (calendars are changed through PUT /swimmers/{swimmer_id}/schedule instead).
@app.put("/swimmers/{swimmer_id}", response_model=SwimmerOut, dependencies=[Depends(require_admin)])
def update_swimmer(swimmer_id: int, data: SwimmerCreate, db: Session = Depends(get_db)):
    swimmer = find_swimmer(db, swimmer_id)

    swimmer.first_name = data.first_name
    swimmer.last_name = data.last_name
    swimmer.weights_group = data.weights_group
    # A new list, not changed in place: SQLAlchemy only notices a JSON
    # column changed when the attribute is given a new value
    swimmer.tags = sorted(data.tags)
    db.commit()   # SQLAlchemy noticed which attributes changed, and UPDATEs just those

    return swimmer_to_swimmerout(swimmer)

@app.delete("/swimmers/{swimmer_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_swimmer(swimmer_id: int, db: Session = Depends(get_db)):
    db.delete(find_swimmer(db, swimmer_id))
    # Their assignments (and lane spots) go too: ON DELETE CASCADE in the database
    db.commit()

@app.put("/swimmers/{swimmer_id}/schedule", response_model=SwimmerOut)
async def upload_schedule(swimmer_id: int, file: UploadFile, db: Session = Depends(get_db)):
    swimmer = find_swimmer(db, swimmer_id)

    ics = await file.read()

    try:
        parse_calendar(ics)   # only to check it's a real calendar; the raw bytes are what's saved
    except ValueError:
        raise HTTPException(status_code=400, detail="File is not a valid .ics calendar")

    swimmer.ics_data = ics
    db.commit()

    return swimmer_to_swimmerout(swimmer)

# The swimmer's classes for one week, for the calendar to draw next to their
# practices. Like the conflicts endpoint, any date in the week works. A swimmer
# with no calendar gets [] (the frontend uses has_schedule to say why).
# No login needed: swimmers use this to see their own week.
@app.get("/swimmers/{swimmer_id}/classes", response_model=list[ClassBlockOut])
def get_swimmer_classes(swimmer_id: int, week: date, db: Session = Depends(get_db)):
    swimmer = find_swimmer(db, swimmer_id)
    if (swimmer.ics_data is None):
        return []

    calendar = parse_calendar(swimmer.ics_data)
    return [
        ClassBlockOut(day=start.isoweekday(), start_time=start.time(), end_time=end.time(), name=name)
        for start, end, name in class_events_for_week(calendar, monday_of(week))
    ]

@app.post("/practices", status_code=201, response_model=PracticeOut, dependencies=[Depends(require_admin)])
def create_practice(data: PracticeCreate, db: Session = Depends(get_db)):
    practice = Practice(**data.model_dump())
    db.add(practice)
    db.commit()
    return practice

@app.get("/practices", response_model=list[PracticeOut])
def get_practices(day: Day | None = None, db: Session = Depends(get_db)):
    query = select(Practice).order_by(Practice.practice_id)
    if (day is not None):
        query = query.where(Practice.day == day)   # becomes WHERE day = 'MONDAY' in SQL
    return db.scalars(query).all()

@app.get("/practices/{practice_id}", response_model=PracticeOut)
def get_practice(practice_id: int, db: Session = Depends(get_db)):
    return find_practice(db, practice_id)

# PUT replaces every field of the practice. The id stays the same, so its
# swimmer assignments carry over to the new day and times.
@app.put("/practices/{practice_id}", response_model=PracticeOut, dependencies=[Depends(require_admin)])
def update_practice(practice_id: int, data: PracticeCreate, db: Session = Depends(get_db)):
    practice = find_practice(db, practice_id)
    for field, value in data.model_dump().items():
        setattr(practice, field, value)   # practice.day = ..., practice.start_time = ..., ...
    db.commit()
    return practice

@app.delete("/practices/{practice_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_practice(practice_id: int, db: Session = Depends(get_db)):
    db.delete(find_practice(db, practice_id))
    # Its assignments, lane spots, and lane titles go too: ON DELETE CASCADE
    db.commit()

@app.get("/practices/{practice_id}/conflicts", response_model=PracticeConflictsOut)
def get_practice_conflicts(practice_id: int, week: date, db: Session = Depends(get_db)):
    practice = find_practice(db, practice_id)
    all_swimmers = db.scalars(select(Swimmer).order_by(Swimmer.swimmer_id)).all()

    result = get_swimmers_status_for_practice(practice=practice, day=week, swimmers=all_swimmers)
    return PracticeConflictsOut(
        practice_id=practice_id,
        week_start=monday_of(week),
        available=result.available,
        conflict=result.conflict,
        unknown=result.unknown,
    )

#assignments

# No conflict check on purpose: an admin can assign anyone,
# the gray-out in the UI is only a warning.
@app.put("/practices/{practice_id}/swimmers/{swimmer_id}", status_code=204, dependencies=[Depends(require_admin)])
def make_practice_assignment(practice_id: int, swimmer_id: int, db: Session = Depends(get_db)):
    find_practice(db, practice_id)
    find_swimmer(db, swimmer_id)

    # Assigning twice is fine (PUT can be repeated): only add the row if it isn't
    # there yet. Adding it again would break the two-column primary key.
    if (db.get(Assignment, {"swimmer_id": swimmer_id, "practice_id": practice_id}) is None):
        db.add(Assignment(swimmer_id=swimmer_id, practice_id=practice_id))
        db.commit()


@app.get("/practices/{practice_id}/swimmers", response_model=list[SwimmerOut])
def get_practice_swimmers(practice_id: int, db: Session = Depends(get_db)):
    find_practice(db, practice_id)

    # JOIN: the swimmers that have an assignment row for this practice
    assigned = db.scalars(
        select(Swimmer)
        .join(Assignment)
        .where(Assignment.practice_id == practice_id)
        .order_by(Swimmer.swimmer_id)
    )
    return [swimmer_to_swimmerout(swimmer) for swimmer in assigned]


@app.delete("/practices/{practice_id}/swimmers/{swimmer_id}", status_code=204, dependencies=[Depends(require_admin)])
def remove_practice_assignment(practice_id: int, swimmer_id: int, db: Session = Depends(get_db)):
    # The lane is a column on the assignment row, so it's deleted along with it
    db.delete(find_assignment(db, practice_id, swimmer_id))
    db.commit()


@app.get("/swimmers/{swimmer_id}/practices", response_model=list[PracticeOut])
def get_swimmer_practices(swimmer_id: int, db: Session = Depends(get_db)):
    find_swimmer(db, swimmer_id)

    return db.scalars(
        select(Practice)
        .join(Assignment)
        .where(Assignment.swimmer_id == swimmer_id)
        .order_by(Practice.practice_id)
    ).all()

#lanes

# Lanes repeat every week, like assignments. Only assigned swimmers can be
# placed in a lane; sending {"lane": null} takes a swimmer out of their lane
# but keeps them assigned to the practice.
@app.put("/practices/{practice_id}/swimmers/{swimmer_id}/lane", status_code=204, dependencies=[Depends(require_admin)])
def set_swimmer_lane(practice_id: int, swimmer_id: int, data: LaneUpdate, db: Session = Depends(get_db)):
    assignment = find_assignment(db, practice_id, swimmer_id)
    assignment.lane = data.lane
    db.commit()


@app.get("/practices/{practice_id}/lanes", response_model=list[LanePlacementOut])
def get_practice_lanes(practice_id: int, db: Session = Depends(get_db)):
    find_practice(db, practice_id)

    placed = db.scalars(
        select(Assignment)
        .where(Assignment.practice_id == practice_id, Assignment.lane.is_not(None))
        .order_by(Assignment.lane, Assignment.swimmer_id)
    )
    return [LanePlacementOut(swimmer_id=a.swimmer_id, lane=a.lane) for a in placed]

# Lane titles: labels over one lane or several lanes side by side, like a merged
# cell in Excel ("Distance" over lanes 6-8). Each practice has its own.

def lane_title_to_data(title: LaneTitle) -> LaneTitleData:
    return LaneTitleData(first_lane=title.first_lane, last_lane=title.last_lane, title=title.title)

@app.get("/practices/{practice_id}/lane-titles", response_model=list[LaneTitleData])
def get_lane_titles(practice_id: int, db: Session = Depends(get_db)):
    practice = find_practice(db, practice_id)
    # practice.lane_titles is already sorted by first lane (order_by in models.py)
    return [lane_title_to_data(title) for title in practice.lane_titles]

# PUT replaces all of a practice's titles at once. Stretching one title over
# a neighbor's lanes changes two titles together, and sending the whole list
# means the backend never sees a half-finished state. [] removes them all.
@app.put("/practices/{practice_id}/lane-titles", response_model=list[LaneTitleData],
         dependencies=[Depends(require_admin)])
def set_lane_titles(practice_id: int, data: list[LaneTitleData], db: Session = Depends(get_db)):
    practice = find_practice(db, practice_id)

    titles = sorted(data, key=lambda title: title.first_lane)
    # Sorted by first lane, two titles overlap exactly when one starts
    # before the one in front of it ends
    for previous, current in zip(titles, titles[1:]):
        if (current.first_lane <= previous.last_lane):
            raise HTTPException(status_code=422, detail="Lane titles can't overlap")

    # Giving the relationship a new list deletes the old rows (that's what
    # cascade="delete-orphan" in models.py means) and inserts the new ones
    practice.lane_titles = [LaneTitle(first_lane=t.first_lane, last_lane=t.last_lane, title=t.title)
                            for t in titles]
    db.commit()
    return [lane_title_to_data(title) for title in practice.lane_titles]

#export

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# The whole week as an Excel file: one sheet per day, each practice laid out
# with lanes 8-1 as columns. Content-Disposition "attachment" tells the browser
# to download it (with that file name) instead of trying to open it in the tab.
# ?day=1-7 picks the sheet that's showing when the file opens (default Monday).
@app.get("/export/week.xlsx")
def export_week(day: Day = Day.MONDAY, db: Session = Depends(get_db)):
    all_practices = db.scalars(select(Practice)).all()
    content = build_week_workbook(all_practices, open_on=day)
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": 'attachment; filename="practice-schedule.xlsx"'},
    )
