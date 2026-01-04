from fastapi import FastAPI, Depends, HTTPException, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.websockets import WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from datetime import datetime, timezone
import csv, io, uuid

from app.config import settings
from app.db import get_db
from app.auth import PILOT_USERS, create_token, require_auth
from app import services
from app.schemas import (
    LoginRequest,
    LoginResponse,
    StadiumInfo,
    KPIResponse,
    SectionsOverviewResponse,
    SeatListResponse,
    SeatDetailResponse,
    EventListResponse,
    ExportRequest,
    HeartbeatIn,
    EventIn,
)
from app.models import Seat, Event

app = FastAPI(title="SMS API", version="1.0.0-pilot")

# CORS: allow your dashboard to call the API
origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,          # must be explicit
    allow_credentials=False,        # IMPORTANT for Bearer auth
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],            # easiest; or keep your explicit list
)


# ---- WebSocket broadcast (bonus) ----
clients: set[WebSocket] = set()

async def broadcast(msg: dict):
    dead = []
    for ws in clients:
        try:
            await ws.send_json(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "1.0.0-pilot",
    }


@app.post("/api/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest):
    user = PILOT_USERS.get(payload.username)
    if not user or user["password"] != payload.password:
        raise HTTPException(status_code=401, detail="Missing or invalid access token.")
    token = create_token(payload.username, user["role"])
    return {"accessToken": token, "role": user["role"], "expiresInSec": settings.JWT_EXPIRES_MIN * 60}


@app.get("/api/stadium", response_model=StadiumInfo)
def stadium(user=Depends(require_auth)):
    # Pilot: a simple section list (can be pulled from DB later)
    return {
        "stadiumId": settings.STADIUM_ID,
        "name": settings.STADIUM_NAME,
        "timezone": settings.STADIUM_TZ,
        "sections": [{"sectionId": s, "label": f"Section {s}"} for s in ["101", "102", "103", "104"]],
    }


@app.get("/api/stadium/kpis", response_model=KPIResponse)
def kpis(db: Session = Depends(get_db), user=Depends(require_auth)):
    return services.compute_kpis(db)


@app.get("/api/sections/overview", response_model=SectionsOverviewResponse)
def sections_overview(
    db: Session = Depends(get_db),
    user=Depends(require_auth),
    from_: datetime | None = Query(default=None, alias="from"),
    to: datetime | None = Query(default=None),
):
    return services.sections_overview(db, from_, to)


@app.get("/api/seats", response_model=SeatListResponse)
def seats(
    db: Session = Depends(get_db),
    user=Depends(require_auth),
    limit: int = 50,
    cursor: str | None = None,
    sectionId: str | None = None,
    row: str | None = None,
    status: str | None = None,
    q: str | None = None,
):
    rows, next_cursor = services.list_seats(db, limit, cursor, sectionId, row, status, q)
    items = [
        {
            "seatId": s.seat_id,
            "sectionId": s.section_id,
            "row": s.row,
            "number": s.number,
            "status": s.status,
            "lastSeenAt": s.last_seen_at,
            "lastEventAt": s.last_event_at,
            "health": None,
        }
        for s in rows
    ]
    return {"timestamp": datetime.now(timezone.utc), "items": items, "nextCursor": next_cursor}


@app.get("/api/seats/{seatId}", response_model=SeatDetailResponse)
def seat_detail(seatId: str, db: Session = Depends(get_db), user=Depends(require_auth)):
    s = services.seat_detail(db, seatId)
    if not s:
        raise HTTPException(status_code=404, detail="Not found")
    return {
        "timestamp": datetime.now(timezone.utc),
        "seat": {
            "seatId": s.seat_id,
            "sectionId": s.section_id,
            "row": s.row,
            "number": s.number,
            "status": s.status,
            "lastSeenAt": s.last_seen_at,
            "lastEventAt": s.last_event_at,
            "health": None,
        },
    }


@app.get("/api/events", response_model=EventListResponse)
def events(
    db: Session = Depends(get_db),
    user=Depends(require_auth),
    limit: int = 50,
    cursor: str | None = None,
    from_: datetime | None = Query(default=None, alias="from"),
    to: datetime | None = None,
    sectionId: str | None = None,
    seatId: str | None = None,
    minSeverity: int | None = None,
    category: str | None = None,
    sort: str | None = "timestamp_desc",
):
    rows, next_cursor = services.list_events(db, limit, cursor, from_, to, sectionId, seatId, minSeverity, category, sort)
    items = [
        {
            "eventId": e.event_id,
            "timestamp": e.ts,
            "category": e.category,
            "severity": e.severity,
            "seatId": e.seat_id,
            "sectionId": e.section_id,
            "row": None,
            "seatNumber": None,
            "confidence": e.confidence,
            "summary": e.summary,
            "tags": None,
        }
        for e in rows
    ]
    return {"timestamp": datetime.now(timezone.utc), "items": items, "nextCursor": next_cursor}


@app.post("/api/events/export")
def export_events(req: ExportRequest, db: Session = Depends(get_db), user=Depends(require_auth)):
    from_ts = req.from_
    to_ts = req.to
    rows, _ = services.list_events(
        db=db,
        limit=500,
        cursor=None,
        from_ts=from_ts,
        to_ts=to_ts,
        sectionId=req.sectionId,
        seatId=None,
        minSeverity=req.minSeverity,
        category=req.category,
        sort="timestamp_desc",
    )

    if req.format == "JSON":
        payload = [
            {
                "eventId": e.event_id,
                "timestamp": e.ts.isoformat(),
                "category": e.category,
                "severity": e.severity,
                "seatId": e.seat_id,
                "sectionId": e.section_id,
                "summary": e.summary,
                "confidence": e.confidence,
            }
            for e in rows
        ]
        return JSONResponse(content=payload)

    def iter_csv():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["eventId", "timestamp", "category", "severity", "seatId", "sectionId", "summary", "confidence"])
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)

        for e in rows:
            writer.writerow([e.event_id, e.ts.isoformat(), e.category, e.severity, e.seat_id, e.section_id, e.summary or "", e.confidence or ""])
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate(0)

    return StreamingResponse(iter_csv(), media_type="text/csv")


# ---- Ingestion (internal) ----
def require_device_token(x_device_token: str | None):
    if not x_device_token or x_device_token != settings.DEVICE_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid device token.")


@app.post("/api/ingest/heartbeat")
def ingest_heartbeat(
    payload: HeartbeatIn,
    db: Session = Depends(get_db),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
):
    require_device_token(x_device_token)

    seat = db.get(Seat, payload.seatId)
    if not seat:
        seat = Seat(
            seat_id=payload.seatId,
            section_id=payload.sectionId,
            row=payload.row,
            number=payload.number,
            status=payload.status,
            last_seen_at=payload.lastSeenAt,
        )
        db.add(seat)
    else:
        seat.section_id = payload.sectionId
        seat.row = payload.row
        seat.number = payload.number
        seat.status = payload.status
        seat.last_seen_at = payload.lastSeenAt

    db.commit()
    return {"ok": True}


@app.post("/api/ingest/events")
async def ingest_event(
    payload: EventIn,
    db: Session = Depends(get_db),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
):
    require_device_token(x_device_token)

    eid = payload.eventId or f"evt_{uuid.uuid4().hex}"

    # ensure seat exists
    seat = db.get(Seat, payload.seatId)
    if not seat:
        seat = Seat(
            seat_id=payload.seatId,
            section_id=payload.sectionId,
            row="?",
            number="?",
            status="ONLINE",
            last_seen_at=datetime.now(timezone.utc),
        )
        db.add(seat)

    ev = Event(
        event_id=eid,
        ts=payload.timestamp,
        category=payload.category,
        severity=payload.severity,
        seat_id=payload.seatId,
        section_id=payload.sectionId,
        summary=payload.summary,
        confidence=payload.confidence,
    )
    db.add(ev)
    seat.last_event_at = payload.timestamp
    db.commit()

    # websocket broadcast (bonus)
    await broadcast(
        {
            "type": "event",
            "eventId": eid,
            "timestamp": payload.timestamp.isoformat(),
            "category": payload.category,
            "severity": payload.severity,
            "seatId": payload.seatId,
            "sectionId": payload.sectionId,
            "summary": payload.summary,
        }
    )

    return {"ok": True, "eventId": eid}


@app.websocket("/ws/events")
async def ws_events(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        clients.discard(ws)
