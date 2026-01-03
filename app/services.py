from sqlalchemy.orm import Session
from sqlalchemy import select, func, and_, case
from datetime import datetime, timedelta, timezone
from app.models import Seat, Event
from app.pagination import encode_cursor, decode_cursor


def list_seats(
    db: Session,
    limit: int,
    cursor: str | None,
    sectionId: str | None,
    row: str | None,
    status: str | None,
    q: str | None,
):
    stmt = select(Seat)

    if sectionId:
        stmt = stmt.where(Seat.section_id == sectionId)
    if row:
        stmt = stmt.where(Seat.row == row)
    if status:
        stmt = stmt.where(Seat.status == status)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            (Seat.seat_id.ilike(like))
            | (Seat.section_id.ilike(like))
            | (Seat.row.ilike(like))
            | (Seat.number.ilike(like))
        )

    stmt = stmt.order_by(Seat.seat_id.asc())

    # Cursor paging for seats (simple: seat_id > last seat_id)
    if cursor:
        _, last_id = decode_cursor(cursor)
        stmt = stmt.where(Seat.seat_id > last_id)

    rows = db.execute(stmt.limit(limit + 1)).scalars().all()
    next_cursor = None

    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = encode_cursor(datetime.now(timezone.utc), last.seat_id)
        rows = rows[:limit]

    return rows, next_cursor


def seat_detail(db: Session, seatId: str):
    return db.get(Seat, seatId)


def list_events(
    db: Session,
    limit: int,
    cursor: str | None,
    from_ts: datetime | None,
    to_ts: datetime | None,
    sectionId: str | None,
    seatId: str | None,
    minSeverity: int | None,
    category: str | None,
    sort: str | None,
):
    stmt = select(Event)

    if from_ts:
        stmt = stmt.where(Event.ts >= from_ts)
    if to_ts:
        stmt = stmt.where(Event.ts < to_ts)
    if sectionId:
        stmt = stmt.where(Event.section_id == sectionId)
    if seatId:
        stmt = stmt.where(Event.seat_id == seatId)
    if minSeverity:
        stmt = stmt.where(Event.severity >= minSeverity)
    if category:
        stmt = stmt.where(Event.category == category)

    # Sorting
    if sort == "timestamp_asc":
        stmt = stmt.order_by(Event.ts.asc(), Event.event_id.asc())
    elif sort == "severity_desc":
        stmt = stmt.order_by(Event.severity.desc(), Event.ts.desc(), Event.event_id.desc())
    else:
        # default: timestamp desc
        stmt = stmt.order_by(Event.ts.desc(), Event.event_id.desc())

    # Cursor paging (stable based on ts + event_id)
    if cursor:
        last_ts, last_id = decode_cursor(cursor)
        if sort == "timestamp_asc":
            stmt = stmt.where((Event.ts > last_ts) | ((Event.ts == last_ts) & (Event.event_id > last_id)))
        else:
            stmt = stmt.where((Event.ts < last_ts) | ((Event.ts == last_ts) & (Event.event_id < last_id)))

    rows = db.execute(stmt.limit(limit + 1)).scalars().all()
    next_cursor = None

    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = encode_cursor(last.ts, last.event_id)
        rows = rows[:limit]

    return rows, next_cursor


def compute_kpis(db: Session):
    """
    Pilot KPIs:
    - uptimePct = ONLINE / total seats
    - alertsLast15m = events in last 15 minutes
    - incidentsPerGameAvg = placeholder using events last 4 hours
    """
    now = datetime.now(timezone.utc)

    seats_online = db.scalar(select(func.count()).select_from(Seat).where(Seat.status == "ONLINE")) or 0
    seats_offline = db.scalar(select(func.count()).select_from(Seat).where(Seat.status == "OFFLINE")) or 0
    seats_other = db.scalar(select(func.count()).select_from(Seat).where(Seat.status.in_(["WARNING", "MAINTENANCE"]))) or 0

    total = seats_online + seats_offline + seats_other
    uptime = (seats_online / total * 100.0) if total else 0.0

    last15 = now - timedelta(minutes=15)
    alerts_last15 = db.scalar(select(func.count()).select_from(Event).where(Event.ts >= last15)) or 0

    last4h = now - timedelta(hours=4)
    incidents = db.scalar(select(func.count()).select_from(Event).where(Event.ts >= last4h)) or 0

    return {
        "timestamp": now,
        "uptimePct": round(uptime, 2),
        "seatsOnline": seats_online,
        "seatsOffline": seats_offline,
        "alertsLast15m": alerts_last15,
        "incidentsPerGameAvg": round(float(incidents), 2),
        "avgResponseTimeSec": None,
        "notes": None,
    }


def sections_overview(db: Session, from_ts: datetime | None, to_ts: datetime | None):
    """
    Creates a heatmap-friendly list of sections with activityScore 0..100
    based on recent events volume/severity.
    """
    now = datetime.now(timezone.utc)
    if not to_ts:
        to_ts = now
    if not from_ts:
        from_ts = now - timedelta(minutes=30)

    # Aggregate events by section in window
    agg = (
        select(
            Event.section_id,
            func.count().label("cnt"),
            func.coalesce(func.sum(Event.severity), 0).label("sev_sum"),
            func.max(Event.ts).label("last_event"),
        )
        .where(and_(Event.ts >= from_ts, Event.ts < to_ts))
        .group_by(Event.section_id)
    )
    rows = db.execute(agg).all()

    # Seat online/offline counts by section
    seat_counts = db.execute(
        select(
            Seat.section_id,
            func.sum(case((Seat.status == "ONLINE", 1), else_=0)).label("online"),
            func.sum(case((Seat.status == "OFFLINE", 1), else_=0)).label("offline"),
        ).group_by(Seat.section_id)
    ).all()
    seat_map = {r.section_id: {"online": int(r.online or 0), "offline": int(r.offline or 0)} for r in seat_counts}

    # Build activity scores
    raw_scores = []
    for r in rows:
        raw_scores.append(float(r.cnt) * 1.0 + float(r.sev_sum) * 0.5)
    max_score = max(raw_scores) if raw_scores else 1.0

    activity = {}
    for r in rows:
        raw = float(r.cnt) * 1.0 + float(r.sev_sum) * 0.5
        activity[r.section_id] = {
            "activityScore": round((raw / max_score) * 100.0, 2),
            "lastEventAt": r.last_event,
        }

    # Include sections with seats but no recent events
    all_sections = set(seat_map.keys()) | set(activity.keys())
    sections = []
    for sid in sorted(all_sections):
        counts = seat_map.get(sid, {"online": 0, "offline": 0})
        sections.append(
            {
                "sectionId": sid,
                "activityScore": activity.get(sid, {}).get("activityScore", 0.0),
                "seatsOnline": counts["online"],
                "seatsOffline": counts["offline"],
                "lastEventAt": activity.get(sid, {}).get("lastEventAt", None),
            }
        )

    return {"timestamp": now, "sections": sections}
