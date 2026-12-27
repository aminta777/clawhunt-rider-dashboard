"""Metrics service — all aggregates computed with SQL aggregations.

Filters (channel, city, station_id, date_from, date_to) apply to every
metric. Dates are ISO YYYY-MM-DD; date_to is inclusive through end of day.
"""
from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..database import engine
from ..models import Booking, Candidate, Event

CAPACITY = 120

EVENT_TYPES = (
    "candidate.created",
    "candidate.updated",
    "candidate.completed",
    "booking.created",
    "booking.cancelled",
    "handoff.requested",
)


class Filters:
    def __init__(
        self,
        channel: str | None = None,
        city: str | None = None,
        station_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> None:
        self.channel = channel
        self.city = city
        self.station_id = station_id
        self.date_from = date_from
        self.date_to = date_to

    @property
    def start_dt(self) -> datetime | None:
        return datetime.combine(self.date_from, time.min) if self.date_from else None

    @property
    def end_dt(self) -> datetime | None:
        return datetime.combine(self.date_to, time.max) if self.date_to else None


def _apply_event_filters(stmt, f: Filters):
    if f.channel:
        stmt = stmt.where(Event.channel == f.channel)
    if f.city:
        stmt = stmt.where(Event.city == f.city)
    if f.station_id:
        stmt = stmt.where(Event.station_id == f.station_id)
    if f.start_dt:
        stmt = stmt.where(Event.created_at >= f.start_dt)
    if f.end_dt:
        stmt = stmt.where(Event.created_at <= f.end_dt)
    return stmt


def _apply_candidate_filters(stmt, f: Filters):
    if f.channel:
        stmt = stmt.where(Candidate.channel == f.channel)
    if f.city:
        stmt = stmt.where(Candidate.city == f.city)
    if f.station_id:
        stmt = stmt.where(Candidate.station_id == f.station_id)
    if f.start_dt:
        stmt = stmt.where(Candidate.created_at >= f.start_dt)
    if f.end_dt:
        stmt = stmt.where(Candidate.created_at <= f.end_dt)
    return stmt


def _event_counts(db: Session, f: Filters) -> dict[str, int]:
    """Count events by type, SQL-aggregated, under the filters."""
    stmt = (
        select(Event.event_type, func.count())
        .group_by(Event.event_type)
    )
    stmt = _apply_event_filters(stmt, f)
    return {row[0]: row[1] for row in db.execute(stmt).all()}


def _safe_rate(num: int, den: int) -> float:
    return num / den if den else 0.0


def _p95(values: list[int]) -> float | None:
    if not values:
        return None
    values = sorted(values)
    # Nearest-rank method.
    idx = max(0, math.ceil(0.95 * len(values)) - 1)
    return float(values[idx])


def get_overview(db: Session, f: Filters) -> dict:
    counts = _event_counts(db, f)
    inbound = counts.get("candidate.created", 0)
    completed = counts.get("candidate.completed", 0)
    handoffs = counts.get("handoff.requested", 0)

    # First-response stats: single int column from SQL, p95 computed in Python.
    stmt = select(Candidate.first_response_ms).where(
        Candidate.first_response_ms.is_not(None)
    )
    stmt = _apply_candidate_filters(stmt, f)
    values = [row[0] for row in db.execute(stmt).all()]
    mean_ms = float(sum(values) / len(values)) if values else None
    p95_ms = _p95(values)

    # Bookings: join to candidates so channel/city filters apply.
    bq = (
        select(Booking.status, func.count())
        .join(Candidate, Booking.candidate_id == Candidate.id)
        .group_by(Booking.status)
    )
    if f.channel:
        bq = bq.where(Candidate.channel == f.channel)
    if f.city:
        bq = bq.where(Candidate.city == f.city)
    if f.station_id:
        bq = bq.where(Booking.station_id == f.station_id)
    if f.start_dt:
        bq = bq.where(Booking.slot_start >= f.start_dt)
    if f.end_dt:
        bq = bq.where(Booking.slot_start <= f.end_dt)
    bstatus = {row[0]: row[1] for row in db.execute(bq).all()}
    done = bstatus.get("done", 0)
    booked_total = (
        bstatus.get("booked", 0) + done + bstatus.get("no_show", 0)
    )  # excludes cancelled

    # Hires: candidates with status hired, under the filters.
    hq = select(func.count()).select_from(Candidate).where(Candidate.status == "hired")
    hq = _apply_candidate_filters(hq, f)
    hires = db.execute(hq).scalar_one()

    return {
        "total_inbound": inbound,
        "ai_reception_rate": 1.0 - _safe_rate(handoffs, inbound) if inbound else 0.0,
        "signup_completion_rate": _safe_rate(completed, inbound),
        "ai_first_response_mean_ms": mean_ms,
        "ai_first_response_p95_ms": p95_ms,
        "booking_to_interview_rate": _safe_rate(done, booked_total),
        "handoff_rate": _safe_rate(handoffs, inbound),
        "hires": hires,
    }


def get_funnel(db: Session, f: Filters) -> dict:
    counts = _event_counts(db, f)
    inbound = counts.get("candidate.created", 0)
    signup = counts.get("candidate.completed", 0)
    booked = counts.get("booking.created", 0)

    iq = select(func.count()).select_from(Booking).where(Booking.status == "done")
    if f.station_id:
        iq = iq.where(Booking.station_id == f.station_id)
    if f.start_dt:
        iq = iq.where(Booking.slot_start >= f.start_dt)
    if f.end_dt:
        iq = iq.where(Booking.slot_start <= f.end_dt)
    if f.channel or f.city:
        iq = iq.join(Candidate, Booking.candidate_id == Candidate.id)
        if f.channel:
            iq = iq.where(Candidate.channel == f.channel)
        if f.city:
            iq = iq.where(Candidate.city == f.city)
    interviewed = db.execute(iq).scalar_one()

    hq = select(func.count()).select_from(Candidate).where(Candidate.status == "hired")
    hq = _apply_candidate_filters(hq, f)
    hired = db.execute(hq).scalar_one()

    raw = [
        ("inbound", inbound),
        ("signup_complete", signup),
        ("booked", booked),
        ("interviewed", interviewed),
        ("hired", hired),
    ]
    stages = []
    prev: int | None = None
    for stage, count in raw:
        rate = None if prev is None else _safe_rate(count, prev)
        stages.append({"stage": stage, "count": count, "rate_from_prev": rate})
        prev = count
    return {"stages": stages}


def get_channels(db: Session, f: Filters) -> dict:
    # Per-channel event counts, SQL-aggregated with conditional sums.
    def _cnt(col, event_type):
        return func.coalesce(
            func.sum(case((col == event_type, 1), else_=0)), 0
        )

    stmt = (
        select(
            Event.channel,
            _cnt(Event.event_type, "candidate.created").label("inbound"),
            _cnt(Event.event_type, "candidate.completed").label("completed"),
            _cnt(Event.event_type, "booking.created").label("booked"),
            _cnt(Event.event_type, "handoff.requested").label("handoffs"),
        )
        .group_by(Event.channel)
    )
    stmt = _apply_event_filters(stmt, f)
    event_rows = {r[0]: r for r in db.execute(stmt).all()}

    # Per-channel hires + interviewed (bookings done) via candidates/bookings.
    hq = (
        select(Candidate.channel, func.count())
        .where(Candidate.status == "hired")
        .group_by(Candidate.channel)
    )
    hq = _apply_candidate_filters(hq, f)
    hires_by_channel = {r[0]: r[1] for r in db.execute(hq).all()}

    iq = (
        select(Candidate.channel, func.count())
        .join(Booking, Booking.candidate_id == Candidate.id)
        .where(Booking.status == "done")
        .group_by(Candidate.channel)
    )
    if f.channel:
        iq = iq.where(Candidate.channel == f.channel)
    if f.city:
        iq = iq.where(Candidate.city == f.city)
    if f.station_id:
        iq = iq.where(Booking.station_id == f.station_id)
    if f.start_dt:
        iq = iq.where(Booking.slot_start >= f.start_dt)
    if f.end_dt:
        iq = iq.where(Booking.slot_start <= f.end_dt)
    interviewed_by_channel = {r[0]: r[1] for r in db.execute(iq).all()}

    channels = sorted(set(event_rows) | set(hires_by_channel))
    out = []
    for ch in channels:
        row = event_rows.get(ch)
        inbound = int(row[1]) if row else 0
        completed = int(row[2]) if row else 0
        booked = int(row[3]) if row else 0
        handoffs = int(row[4]) if row else 0
        interviewed = interviewed_by_channel.get(ch, 0)
        out.append(
            {
                "channel": ch,
                "inbound": inbound,
                "signup_completion_rate": _safe_rate(completed, inbound),
                "booking_rate": _safe_rate(booked, inbound),
                "interview_rate": _safe_rate(interviewed, booked),
                "hires": hires_by_channel.get(ch, 0),
                "handoff_rate": _safe_rate(handoffs, inbound),
            }
        )
    return {"channels": out}


def get_concurrency(db: Session, f: Filters) -> dict:
    now = datetime.now()
    if f.date_from or f.date_to:
        start = (
            datetime.combine(f.date_from, time.min)
            if f.date_from
            else datetime.combine(f.date_to, time.min) - timedelta(days=6)
        )
        end = (
            datetime.combine(f.date_to, time.max)
            if f.date_to
            else datetime.combine(f.date_from, time.min) + timedelta(days=6, hours=23, minutes=59, seconds=59)
        )
    else:
        end = now
        start = now - timedelta(days=7)

    # Hour bucket, dialect-aware (SQLite strftime vs Postgres date_trunc).
    if engine.dialect.name == "postgresql":
        bucket_expr = func.date_trunc("hour", Event.created_at)
    else:
        bucket_expr = func.strftime("%Y-%m-%dT%H:00:00", Event.created_at)

    stmt = (
        select(bucket_expr.label("bucket"), func.count())
        .where(Event.event_type == "candidate.created")
        .where(Event.created_at >= start)
        .where(Event.created_at <= end)
        .group_by(bucket_expr)
    )
    if f.channel:
        stmt = stmt.where(Event.channel == f.channel)
    if f.city:
        stmt = stmt.where(Event.city == f.city)
    if f.station_id:
        stmt = stmt.where(Event.station_id == f.station_id)
    counts: dict[str, int] = {}
    for bucket, n in db.execute(stmt).all():
        key = bucket.strftime("%Y-%m-%dT%H:00:00") if isinstance(bucket, datetime) else str(bucket)
        counts[key] = n

    buckets = []
    cur = start.replace(minute=0, second=0, microsecond=0)
    end_hour = end.replace(minute=0, second=0, microsecond=0)
    while cur <= end_hour:
        key = cur.strftime("%Y-%m-%dT%H:00:00")
        buckets.append({"bucket_start": key, "active": counts.get(key, 0), "capacity": CAPACITY})
        cur += timedelta(hours=1)
    return {"buckets": buckets, "capacity": CAPACITY}


def get_qa() -> dict:
    # MOCKED task-1 QA data — no DB backing yet. Deterministic placeholder
    # values; replace with real QA aggregation when task 1 lands.
    # (Mocking documented in README; response intentionally keeps clean data.)
    return {
        "sampled": 240,
        "violations": 9,
        "violation_rate": 9 / 240,
        "top_gaps": [
            {"topic": "保险政策", "count": 4},
            {"topic": "入职体检", "count": 3},
            {"topic": "电动车补贴", "count": 2},
        ],
    }
