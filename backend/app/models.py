"""SQLAlchemy models — exact schema shared with the data-generator agent.

Tables: candidates, bookings, events. Do not rename columns.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _uuid() -> str:
    return str(uuid.uuid4())


class Candidate(Base):
    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    token: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    channel: Mapped[str] = mapped_column(String, nullable=False)
    city: Mapped[str] = mapped_column(String, nullable=False)
    station_id: Mapped[str] = mapped_column(String, nullable=False)
    # new|collecting|complete|booked|interviewed|hired|rejected|handoff
    status: Mapped[str] = mapped_column(String, nullable=False)
    first_response_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Relationship (no DDL change): gives SQLAlchemy the dependency edge so
    # INSERTs are ordered candidates-before-bookings for any writer. Without
    # it, flush order is arbitrary and Postgres rejects bookings inserted
    # before their candidate (SQLite masks this: FKs off by default).
    bookings: Mapped[list["Booking"]] = relationship(back_populates="candidate")


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    candidate_id: Mapped[str] = mapped_column(
        String, ForeignKey("candidates.id"), nullable=False
    )
    station_id: Mapped[str] = mapped_column(String, nullable=False)
    slot_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    # booked|cancelled|done|no_show
    status: Mapped[str] = mapped_column(String, nullable=False)

    candidate: Mapped["Candidate"] = relationship(back_populates="bookings")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    # candidate.created|candidate.updated|candidate.completed|
    # booking.created|booking.cancelled|handoff.requested
    event_type: Mapped[str] = mapped_column(String, nullable=False)
    candidate_token: Mapped[str | None] = mapped_column(String, nullable=True)
    channel: Mapped[str] = mapped_column(String, nullable=False)
    city: Mapped[str] = mapped_column(String, nullable=False)
    station_id: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
