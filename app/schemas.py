from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from datetime import datetime

Role = Literal["OPS", "SECURITY", "EXEC"]
Status = Literal["ONLINE", "OFFLINE", "WARNING", "MAINTENANCE"]


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    accessToken: str
    role: Role
    expiresInSec: int


class StadiumInfo(BaseModel):
    stadiumId: str
    name: str
    timezone: str
    sections: List[dict]


class KPIResponse(BaseModel):
    timestamp: datetime
    uptimePct: float
    seatsOnline: int
    seatsOffline: int
    alertsLast15m: int
    incidentsPerGameAvg: float
    avgResponseTimeSec: Optional[float] = None
    notes: Optional[str] = None


class SectionSummary(BaseModel):
    sectionId: str
    activityScore: float = Field(..., description="0-100 heatmap intensity")
    seatsOnline: int
    seatsOffline: int
    lastEventAt: Optional[datetime] = None


class SectionsOverviewResponse(BaseModel):
    timestamp: datetime
    sections: List[SectionSummary]


class Seat(BaseModel):
    seatId: str
    sectionId: str
    row: str
    number: str
    status: Status
    lastSeenAt: datetime
    lastEventAt: Optional[datetime] = None
    health: Optional[dict] = None


class SeatListResponse(BaseModel):
    timestamp: datetime
    items: List[Seat]
    nextCursor: Optional[str] = None


class SeatDetailResponse(BaseModel):
    timestamp: datetime
    seat: Seat


class Event(BaseModel):
    eventId: str
    timestamp: datetime
    category: str
    severity: int
    seatId: str
    sectionId: str
    row: Optional[str] = None
    seatNumber: Optional[str] = None
    confidence: Optional[float] = None
    summary: Optional[str] = None
    tags: Optional[List[str]] = None


class EventListResponse(BaseModel):
    timestamp: datetime
    items: List[Event]
    nextCursor: Optional[str] = None


class ExportRequest(BaseModel):
    format: Literal["CSV", "JSON"]
    from_: Optional[datetime] = Field(default=None, alias="from")
    to: Optional[datetime] = None
    sectionId: Optional[str] = None
    minSeverity: Optional[int] = None
    category: Optional[str] = None


class ExportResponse(BaseModel):
    format: Literal["CSV", "JSON"]
    url: str
    expiresAt: datetime


# Ingestion
class HeartbeatIn(BaseModel):
    seatId: str
    sectionId: str
    row: str
    number: str
    status: Status
    lastSeenAt: datetime
    health: Optional[dict] = None


class EventIn(BaseModel):
    eventId: Optional[str] = None
    timestamp: datetime
    category: str
    severity: int
    seatId: str
    sectionId: str
    summary: Optional[str] = None
    confidence: Optional[float] = None
