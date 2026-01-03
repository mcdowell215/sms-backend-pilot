from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, DateTime, Integer, Float, Text, func, ForeignKey


class Base(DeclarativeBase):
    pass


class Seat(Base):
    __tablename__ = "seats"

    seat_id: Mapped[str] = mapped_column(String, primary_key=True)
    section_id: Mapped[str] = mapped_column(String, index=True)
    row: Mapped[str] = mapped_column(String)
    number: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    last_seen_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_event_at: Mapped["DateTime | None"] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Event(Base):
    __tablename__ = "events"

    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    ts: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), index=True)
    category: Mapped[str] = mapped_column(String)
    severity: Mapped[int] = mapped_column(Integer)
    seat_id: Mapped[str] = mapped_column(String, ForeignKey("seats.seat_id", ondelete="CASCADE"), index=True)
    section_id: Mapped[str] = mapped_column(String, index=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())

