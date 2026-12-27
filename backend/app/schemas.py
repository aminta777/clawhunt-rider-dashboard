"""Pydantic response models — aggregates only, never per-candidate rows."""
from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str


class OverviewResponse(BaseModel):
    total_inbound: int
    ai_reception_rate: float
    signup_completion_rate: float
    ai_first_response_mean_ms: float | None
    ai_first_response_p95_ms: float | None
    booking_to_interview_rate: float
    handoff_rate: float
    hires: int


class FunnelStage(BaseModel):
    stage: str
    count: int
    rate_from_prev: float | None


class FunnelResponse(BaseModel):
    stages: list[FunnelStage]


class ChannelRow(BaseModel):
    channel: str
    inbound: int
    signup_completion_rate: float
    booking_rate: float
    interview_rate: float
    hires: int
    handoff_rate: float


class ChannelsResponse(BaseModel):
    channels: list[ChannelRow]


class ConcurrencyBucket(BaseModel):
    bucket_start: str
    active: int
    capacity: int


class ConcurrencyResponse(BaseModel):
    buckets: list[ConcurrencyBucket]
    capacity: int


class QAGap(BaseModel):
    topic: str
    count: int


class QAResponse(BaseModel):
    sampled: int
    violations: int
    violation_rate: float
    top_gaps: list[QAGap]


class ErrorResponse(BaseModel):
    code: str
    message: str
