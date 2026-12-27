"""Metrics endpoints — all require staff Bearer auth, aggregate-only."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import require_staff
from ..database import get_db
from ..schemas import (
    ChannelsResponse,
    ConcurrencyResponse,
    FunnelResponse,
    OverviewResponse,
    QAResponse,
)
from ..services import metrics as svc

router = APIRouter(prefix="/api/v1/metrics", dependencies=[Depends(require_staff)])


def _filters(
    channel: str | None = Query(default=None),
    city: str | None = Query(default=None),
    station_id: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
) -> svc.Filters:
    return svc.Filters(
        channel=channel, city=city, station_id=station_id,
        date_from=date_from, date_to=date_to,
    )


@router.get("/overview", response_model=OverviewResponse)
def overview(f: svc.Filters = Depends(_filters), db: Session = Depends(get_db)):
    return svc.get_overview(db, f)


@router.get("/funnel", response_model=FunnelResponse)
def funnel(f: svc.Filters = Depends(_filters), db: Session = Depends(get_db)):
    return svc.get_funnel(db, f)


@router.get("/channels", response_model=ChannelsResponse)
def channels(f: svc.Filters = Depends(_filters), db: Session = Depends(get_db)):
    return svc.get_channels(db, f)


@router.get("/concurrency", response_model=ConcurrencyResponse)
def concurrency(f: svc.Filters = Depends(_filters), db: Session = Depends(get_db)):
    return svc.get_concurrency(db, f)


@router.get("/qa", response_model=QAResponse)
def qa():
    # MOCKED (task-1 QA not built yet) — see services/metrics.get_qa.
    return svc.get_qa()
