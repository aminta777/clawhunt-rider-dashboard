"""Synthetic data generator for the ClawHunt MVP (problem 1805, task 4/5).

Generates ONLY synthetic data: candidate tokens are "cand-%06d", no real
names, no phone numbers, no real personal information anywhere.

Usage:
    python scripts/generate_data.py [--count N] [--db DATABASE_URL]
                                    [--reset | --append]

- --count N : target number of EVENTS to emit (default 12000). The generator
  keeps creating candidates until at least N events exist.
- --db URL  : SQLAlchemy database URL. Precedence: --db > DATABASE_URL env
  var > default "sqlite:///./data/app.db" (same default as the backend).
- Default behaviour is to CLEAR the candidates/bookings/events tables and
  then seed (idempotent re-runs reproduce the same dataset). Use --append to
  keep existing rows and add more on top. --reset is accepted as an explicit
  spelling of the default clear-then-seed behaviour.
- Deterministic: random.seed(42) by default (override with --seed), so a
  re-run with the same options reproduces the same dataset.

Dependencies: Python standard library only (random, uuid, datetime,
argparse, json) plus SQLAlchemy via the backend models. The models are
imported from backend.app.models when available; until the backend agent
delivers them, a verbatim copy of the contracted schema in
scripts/_models_fallback.py is used instead (see that file).
"""

import argparse
import json
import os
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Make the repo root, backend/ and this scripts/ dir importable so the
# backend models (and the fallback) can be imported regardless of CWD.
_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(_ROOT), str(_ROOT / "backend"), str(Path(__file__).resolve().parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from backend.app.models import Booking, Candidate, Event  # type: ignore

    _MODELS_SOURCE = "backend.app.models"
except Exception:  # backend not delivered yet — use the verbatim stand-in
    from _models_fallback import Booking, Candidate, Event  # type: ignore

    _MODELS_SOURCE = "scripts/_models_fallback.py (TEMPORARY stand-in)"

from sqlalchemy import create_engine, delete, func
from sqlalchemy.orm import Session

DEFAULT_DB_URL = "sqlite:///./data/app.db"
DEFAULT_COUNT = 12000
DEFAULT_SEED = 42

CHANNELS = ["微信", "抖音", "百度", "线下", "转介绍"]
CHANNEL_WEIGHTS = [0.34, 0.26, 0.15, 0.15, 0.10]

CITIES = ["成都", "重庆", "武汉", "西安", "郑州"]
CITY_WEIGHTS = [0.28, 0.24, 0.20, 0.16, 0.12]

STATIONS = [f"ST-{i:03d}" for i in range(1, 13)]
STATION_NAMES = {f"ST-{i:03d}": f"站点-{i:02d}" for i in range(1, 13)}

# Realistic status progression. Most candidates reach "complete" or beyond;
# a share book, some get interviewed (booking done), a few are hired, some
# are handed off, some rejected.
STATUS_WEIGHTS = [
    ("new", 0.04),
    ("collecting", 0.08),
    ("complete", 0.22),
    ("booked", 0.20),
    ("interviewed", 0.16),
    ("hired", 0.10),
    ("rejected", 0.12),
    ("handoff", 0.08),
]

# Statuses at or beyond "complete" on the funnel.
COMPLETED_STATUSES = ("complete", "booked", "interviewed", "hired")
BOOKED_STATUSES = ("booked", "interviewed", "hired")
INTERVIEWED_STATUSES = ("interviewed", "hired")

DAYS_BACK = 30  # candidate created_at spread over the last 30 days


def _pick_weighted(rng, items):
    """items: list of (value, weight). Returns one value."""
    total = sum(w for _, w in items)
    roll = rng.random() * total
    acc = 0.0
    for value, weight in items:
        acc += weight
        if roll <= acc:
            return value
    return items[-1][0]


def _new_id(rng):
    """UUID drawn from the seeded RNG, so re-runs with the same seed
    reproduce the same ids (uuid4() would not)."""
    return str(uuid.UUID(int=rng.getrandbits(128)))


def _event(rng, event_type, candidate, created_at, payload=None):
    """Build an Event for `candidate`. Returns the object WITHOUT adding
    it to the session -- the caller collects events and adds them only
    after the candidates have been flushed (see seed())."""
    return Event(
        id=_new_id(rng),
        event_type=event_type,
        candidate_token=candidate.token,
        channel=candidate.channel,
        city=candidate.city,
        station_id=candidate.station_id,
        payload=payload,
        created_at=created_at,
    )


def seed(session, count=DEFAULT_COUNT, seed=DEFAULT_SEED):
    """Seed `count` events (plus their candidates/bookings) into `session`.

    Deterministic for a given (count, seed). Returns a dict summary:
    {"candidates": int, "bookings": int, "events": int,
     "events_by_type": {...}, "events_by_channel": {...}}.

    Does NOT clear tables and does NOT commit — the caller owns that, so
    tests can seed inside a transaction of their choosing.
    """
    rng = random.Random(seed)
    # Naive UTC datetimes (SQLite-friendly); now in UTC.
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    earliest = now - timedelta(days=DAYS_BACK)

    # Token counter starts after any rows already present, so --append runs
    # never collide with existing tokens (fresh runs start at cand-000001).
    token_offset = session.query(func.count(Candidate.id)).scalar() or 0
    if token_offset:
        # --append: perturb the RNG stream with the existing row count so
        # the re-run (same --seed) draws different ids/tokens instead of
        # replaying the first run's UUIDs and hitting PK collisions.
        # Fresh runs (offset 0) keep the plain random.Random(seed) stream.
        rng = random.Random(f"{seed}-{token_offset}")
    n_candidates = 0
    n_bookings = 0
    n_events = 0
    # Bookings/events are built in the loop but only added to the session
    # AFTER the candidates have been flushed (see the flush comment at
    # the end of the loop). Their construction order -- and therefore the
    # RNG stream -- is unchanged.
    pending_bookings = []
    pending_events = []

    while n_events < count:
        n_candidates += 1
        channel = rng.choices(CHANNELS, weights=CHANNEL_WEIGHTS, k=1)[0]
        city = rng.choices(CITIES, weights=CITY_WEIGHTS, k=1)[0]
        station_id = rng.choice(STATIONS)
        status = _pick_weighted(rng, STATUS_WEIGHTS)

        created_at = earliest + timedelta(
            seconds=rng.random() * DAYS_BACK * 86400
        )
        if created_at > now:
            created_at = now
        updated_at = created_at + timedelta(minutes=rng.randint(5, 60 * 24))
        if updated_at > now:
            updated_at = now

        # AI-handled candidates get a first-response latency; handoff
        # candidates are handed off before any AI response (null).
        first_response_ms = None
        if status != "handoff":
            first_response_ms = rng.randint(800, 9000)

        candidate = Candidate(
            id=_new_id(rng),
            token=f"cand-{token_offset + n_candidates:06d}",
            channel=channel,
            city=city,
            station_id=station_id,
            status=status,
            first_response_ms=first_response_ms,
            created_at=created_at,
            updated_at=updated_at,
        )
        session.add(candidate)

        def _t(minutes):
            t = created_at + timedelta(minutes=minutes)
            return t if t <= now else now

        # candidate.created — every candidate.
        pending_events.append(_event(rng, "candidate.created", candidate, created_at,
               {"status": "new"}))
        n_events += 1

        # candidate.updated — a subset (anyone who progressed past "new").
        if status != "new" and rng.random() < 0.55:
            pending_events.append(_event(rng, "candidate.updated", candidate,
                   _t(rng.randint(10, 60 * 6)), {"status": status}))
            n_events += 1

        # candidate.completed — status at/after complete; half of the
        # rejected candidates had completed collection before rejection.
        completed = status in COMPLETED_STATUSES or (
            status == "rejected" and rng.random() < 0.5
        )
        if completed:
            pending_events.append(_event(rng, "candidate.completed", candidate,
                   _t(rng.randint(30, 60 * 12)), {"status": status}))
            n_events += 1

        # Bookings: hired/interviewed -> done; booked -> booked (mostly) or
        # no_show; a slice of "complete" candidates booked then cancelled.
        booking_status = None
        if status in ("hired", "interviewed"):
            booking_status = "done"
        elif status == "booked":
            booking_status = "no_show" if rng.random() < 0.12 else "booked"
        elif status == "complete" and rng.random() < 0.08:
            booking_status = "cancelled"

        if booking_status is not None:
            slot_start = created_at + timedelta(days=rng.randint(1, 5),
                                                hours=rng.randint(0, 23))
            pending_bookings.append(
                Booking(
                    id=_new_id(rng),
                    candidate_id=candidate.id,
                    station_id=station_id,
                    slot_start=slot_start,
                    status=booking_status,
                )
            )
            n_bookings += 1
            pending_events.append(_event(rng, "booking.created", candidate,
                   _t(rng.randint(60, 60 * 24)),
                   {"slot_start": slot_start.isoformat(),
                    "station": STATION_NAMES[station_id]}))
            n_events += 1
            if booking_status == "cancelled":
                pending_events.append(_event(rng, "booking.cancelled", candidate,
                       _t(rng.randint(60 * 2, 60 * 48)),
                       {"reason": "candidate_cancelled"}))
                n_events += 1

        # handoff.requested — handoff candidates.
        if status == "handoff":
            pending_events.append(_event(rng, "handoff.requested", candidate,
                   _t(rng.randint(15, 60 * 4)),
                   {"reason": "needs_human_followup"}))
            n_events += 1

    # Flush in dependency order: candidates first, then bookings/events.
    # The models declare the FK only at the Core column level
    # (Booking.candidate_id -> candidates.id) with NO relationship() on
    # either side, so SQLAlchemy's UnitOfWork has no edge between
    # Candidate and Booking and emits the INSERTs in an arbitrary order
    # -- in practice bookings first, then candidates, then events.
    # SQLite tolerates that because it does not enforce foreign keys by
    # default, so the bug stayed invisible there; PostgreSQL enforces
    # the FK immediately per statement and rejects the bookings batch
    # (23503). The data itself was always consistent -- every booking
    # references a candidate created in this same run -- only the
    # INSERT order was wrong. Staging the adds (candidates flushed
    # before bookings/events are even added) makes every booking
    # reference a row that already exists. (Events carry only a plain
    # candidate_token string, no FK, so they need no special handling.)
    # NOTE: do NOT "fix" this by dropping the FK -- the constraint is
    # part of the contract and must keep catching real bad references.
    # (Deliberately NOT session.flush(objects=[...]): that parameter is
    # deprecated in SQLAlchemy 2.1.)
    session.flush()
    session.add_all(pending_bookings)
    session.add_all(pending_events)
    session.flush()

    events_by_type = {
        row[0]: row[1]
        for row in session.query(Event.event_type, func.count())
        .group_by(Event.event_type)
        .all()
    }
    events_by_channel = {
        row[0]: row[1]
        for row in session.query(Event.channel, func.count())
        .group_by(Event.channel)
        .all()
    }
    return {
        "candidates": n_candidates,
        "bookings": n_bookings,
        "events": n_events,
        "events_by_type": events_by_type,
        "events_by_channel": events_by_channel,
    }


def clear_tables(session):
    """Delete all rows from events, bookings, candidates (in FK-safe order)."""
    session.execute(delete(Event))
    session.execute(delete(Booking))
    session.execute(delete(Candidate))
    session.flush()


def resolve_db_url(cli_db):
    """Precedence: --db flag > DATABASE_URL env var > default."""
    if cli_db:
        return cli_db
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        return env_url
    return DEFAULT_DB_URL


def print_summary(summary):
    print(f"models source : {_MODELS_SOURCE}")
    print(f"candidates    : {summary['candidates']}")
    print(f"bookings      : {summary['bookings']}")
    print(f"events        : {summary['events']}")
    print("events by type:")
    for event_type in sorted(summary["events_by_type"]):
        print(f"  {event_type:<20} {summary['events_by_type'][event_type]}")
    print("events by channel:")
    for channel in sorted(summary["events_by_channel"]):
        print(f"  {channel:<8} {summary['events_by_channel'][channel]}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate synthetic (non-PII) data for the ClawHunt MVP "
        "rider-recruitment dashboard. Candidate tokens are 'cand-######'; "
        "no real names or phone numbers are generated.",
        epilog="Default behaviour: CLEAR the candidates/bookings/events "
        "tables and then seed, so re-runs are idempotent and deterministic "
        "(same --seed reproduces the same dataset). Use --append to keep "
        "existing rows. --reset is an explicit spelling of the default.",
    )
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT,
                        help="target number of EVENTS to emit (default "
                        f"{DEFAULT_COUNT}); candidates are generated until "
                        "at least this many events exist")
    parser.add_argument("--db", default=None,
                        help="SQLAlchemy database URL (default: DATABASE_URL "
                        "env var, else sqlite:///./data/app.db)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help=f"random seed for reproducibility (default "
                        f"{DEFAULT_SEED})")
    parser.add_argument("--reset", action="store_true",
                        help="clear the three tables before seeding (this "
                        "is already the default)")
    parser.add_argument("--append", action="store_true",
                        help="do NOT clear tables; add rows on top of "
                        "existing data (tokens continue from existing count)")
    args = parser.parse_args(argv)

    db_url = resolve_db_url(args.db)
    if db_url.startswith("sqlite:///"):
        path = db_url[len("sqlite:///"):]
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)

    engine = create_engine(db_url)
    # Create tables if they do not exist yet.
    Candidate.__table__.metadata.create_all(engine)

    with Session(engine) as session:
        if not args.append:
            clear_tables(session)
            session.commit()
            print("tables cleared (candidates, bookings, events)")
        summary = seed(session, count=args.count, seed=args.seed)
        session.commit()

    print(f"database      : {db_url}")
    print_summary(summary)
    print(json.dumps({"ok": True, "events": summary["events"],
                      "candidates": summary["candidates"],
                      "bookings": summary["bookings"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
