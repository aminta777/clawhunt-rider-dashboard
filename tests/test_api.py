"""Contract tests for the ClawHunt MVP metrics API (problem 1805, task 4/5).

These tests pin the SHARED CONTRACT as implemented by the backend:
- base /api/v1; staff auth ``Authorization: Bearer <token>``
- error body ALWAYS exactly {"code": ..., "message": ...}
- GET /health (no auth) -> {"status": "ok"}
- GET /api/v1/metrics/overview | funnel | channels | concurrency | qa

Response shapes pinned here (from backend/app/schemas.py):
- overview (8 keys): total_inbound, ai_reception_rate,
  signup_completion_rate, ai_first_response_mean_ms,
  ai_first_response_p95_ms, booking_to_interview_rate, handoff_rate, hires
- funnel: {"stages": [{stage, count, rate_from_prev} x5]} in order
  inbound, signup_complete, booked, interviewed, hired
- channels rows (7 keys): channel, inbound, signup_completion_rate,
  booking_rate, interview_rate, hires, handoff_rate
- concurrency: {"buckets": [{bucket_start, active, capacity}], "capacity": 120}
- qa: {sampled, violations, violation_rate, top_gaps: [{topic, count}]}
  (NOTE: the backend's QA is currently MOCKED — get_qa() returns fixed
  placeholder values. These tests assert shape/consistency only, not the
  mock's exact numbers, so they keep passing when real QA lands.)

Acceptance criteria covered:
1. METRICS == SQL: overview/funnel values recomputed with raw SQL.
2. NO-PII: no Chinese mobile numbers, no phone/name keys, no "cand-" tokens
   in any metrics response body.
"""

import math
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from conftest import METRICS_ENDPOINTS

# A phone number is an 11-digit run bounded by non-digits. The (?<!\d)/(?!\d)
# guards matter: float rates like 0.8181818181818182 contain the digit run
# "18181818181" as a substring of a longer decimal, which is NOT a phone
# number — a bare substring search would false-positive on every rate.
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")

OVERVIEW_KEYS = {
    "total_inbound",
    "ai_reception_rate",
    "signup_completion_rate",
    "ai_first_response_mean_ms",
    "ai_first_response_p95_ms",
    "booking_to_interview_rate",
    "handoff_rate",
    "hires",
}

FUNNEL_STAGES = ["inbound", "signup_complete", "booked", "interviewed", "hired"]

CHANNEL_KEYS = {
    "channel",
    "inbound",
    "signup_completion_rate",
    "booking_rate",
    "interview_rate",
    "hires",
    "handoff_rate",
}


def _walk_keys(obj):
    """Yield every key of every dict in a parsed JSON body."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _walk_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_keys(item)


def _assert_no_pii(resp):
    assert not PHONE_RE.search(resp.text), f"phone-like number in body: {resp.text[:500]}"
    assert "cand-" not in resp.text, "candidate token leaked in body"
    for key in _walk_keys(resp.json()):
        lk = key.lower()
        assert lk not in ("phone", "name"), f"PII-ish key in body: {key!r}"
        assert "phone" not in lk, f"PII-ish key in body: {key!r}"


def _assert_error_shape(resp, status, code=None):
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body.keys()) == {"code", "message"}, body
    assert isinstance(body["code"], str) and isinstance(body["message"], str)
    if code is not None:
        assert body["code"] == code, body


def _rate(numerator, denominator):
    return numerator / denominator if denominator else 0.0


def _p95(values):
    if not values:
        return None
    values = sorted(values)
    idx = max(0, math.ceil(0.95 * len(values)) - 1)
    return float(values[idx])


# ---------------------------------------------------------------- health

def test_health_no_auth(anon_client):
    resp = anon_client.get("/health")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"status": "ok"}


# ---------------------------------------------------------------- auth

@pytest.mark.parametrize("endpoint", METRICS_ENDPOINTS)
def test_metrics_require_auth_missing_header(anon_client, endpoint):
    _assert_error_shape(anon_client.get(endpoint), 401, code="unauthorized")


@pytest.mark.parametrize("endpoint", METRICS_ENDPOINTS)
def test_metrics_require_auth_wrong_token(test_db, endpoint):
    from fastapi.testclient import TestClient

    with TestClient(test_db["app"],
                    headers={"Authorization": "Bearer wrong-token"}) as c:
        _assert_error_shape(c.get(endpoint), 401, code="unauthorized")


# ---------------------------------------------------------------- error shape

def test_error_body_shape_bad_date_param(client):
    resp = client.get("/api/v1/metrics/overview?date_from=not-a-date")
    _assert_error_shape(resp, 400)


def test_error_body_shape_unauthorized(anon_client):
    _assert_error_shape(anon_client.get("/api/v1/metrics/overview"), 401,
                        code="unauthorized")


# ---------------------------------------------------------------- shapes

def test_overview_shape(client):
    body = client.get("/api/v1/metrics/overview").json()
    assert set(body.keys()) == OVERVIEW_KEYS, body
    assert isinstance(body["total_inbound"], int)
    assert isinstance(body["hires"], int)
    assert body["total_inbound"] >= 0 and body["hires"] >= 0
    for key in ("ai_reception_rate", "signup_completion_rate",
                "booking_to_interview_rate", "handoff_rate"):
        assert isinstance(body[key], (int, float)), (key, body[key])
        assert 0.0 <= body[key] <= 1.0, (key, body[key])
    for key in ("ai_first_response_mean_ms", "ai_first_response_p95_ms"):
        assert body[key] is None or (
            isinstance(body[key], (int, float)) and body[key] >= 0), (key, body[key])


def test_funnel_shape(client):
    body = client.get("/api/v1/metrics/funnel").json()
    stages = body["stages"]
    assert [s["stage"] for s in stages] == FUNNEL_STAGES
    counts = [s["count"] for s in stages]
    assert all(isinstance(c, int) and c >= 0 for c in counts)
    assert counts == sorted(counts, reverse=True), f"not non-increasing: {counts}"
    assert stages[0]["rate_from_prev"] is None
    for s in stages:
        assert set(s.keys()) == {"stage", "count", "rate_from_prev"}, s
    for s in stages[1:]:
        assert s["rate_from_prev"] is None or 0.0 <= s["rate_from_prev"] <= 1.0, s


def test_channels_shape(client):
    body = client.get("/api/v1/metrics/channels").json()
    rows = body["channels"]
    assert len(rows) >= 1
    for row in rows:
        assert set(row.keys()) == CHANNEL_KEYS, row
        assert isinstance(row["channel"], str) and row["channel"]
        assert isinstance(row["inbound"], int) and row["inbound"] >= 0
        assert isinstance(row["hires"], int) and row["hires"] >= 0
        for key in ("signup_completion_rate", "booking_rate",
                    "interview_rate", "handoff_rate"):
            assert isinstance(row[key], (int, float)), (key, row)
            assert 0.0 <= row[key] <= 1.0, (key, row)


def test_concurrency_shape(client):
    body = client.get("/api/v1/metrics/concurrency").json()
    assert body["capacity"] == 120
    buckets = body["buckets"]
    assert len(buckets) >= 1
    for b in buckets:
        assert set(b.keys()) == {"bucket_start", "active", "capacity"}, b
        assert b["capacity"] == 120
        assert isinstance(b["active"], int) and b["active"] >= 0
        assert isinstance(b["bucket_start"], str) and "T" in b["bucket_start"]


def test_qa_shape(client):
    body = client.get("/api/v1/metrics/qa").json()
    assert set(body.keys()) == {"sampled", "violations", "violation_rate",
                                "top_gaps"}, body
    assert isinstance(body["sampled"], int) and body["sampled"] >= 0
    assert isinstance(body["violations"], int) and body["violations"] >= 0
    assert 0.0 <= body["violation_rate"] <= 1.0
    if body["sampled"]:
        assert body["violation_rate"] == pytest.approx(
            body["violations"] / body["sampled"])
    counts = [g["count"] for g in body["top_gaps"]]
    assert counts == sorted(counts, reverse=True)
    for g in body["top_gaps"]:
        assert set(g.keys()) == {"topic", "count"}, g
        assert isinstance(g["topic"], str) and isinstance(g["count"], int)


# ---------------------------------------------------------------- NO-PII

@pytest.mark.parametrize("endpoint", METRICS_ENDPOINTS)
def test_no_pii_in_metrics_bodies(client, endpoint):
    _assert_no_pii(client.get(endpoint))


def test_no_pii_in_filtered_metrics_body(client):
    _assert_no_pii(client.get("/api/v1/metrics/overview?channel=微信&city=成都"))


# ---------------------------------------------------------------- METRICS == SQL

def test_overview_matches_sql(client, db_engine):
    body = client.get("/api/v1/metrics/overview").json()
    with db_engine.connect() as conn:
        inbound = conn.execute(text(
            "SELECT COUNT(*) FROM events "
            "WHERE event_type = 'candidate.created'")).scalar_one()
        completed = conn.execute(text(
            "SELECT COUNT(*) FROM events "
            "WHERE event_type = 'candidate.completed'")).scalar_one()
        handoffs = conn.execute(text(
            "SELECT COUNT(*) FROM events "
            "WHERE event_type = 'handoff.requested'")).scalar_one()
        hires = conn.execute(text(
            "SELECT COUNT(*) FROM candidates WHERE status = 'hired'")).scalar_one()
        values = [r[0] for r in conn.execute(text(
            "SELECT first_response_ms FROM candidates "
            "WHERE first_response_ms IS NOT NULL")).all()]
        bstatus = dict(conn.execute(text(
            "SELECT status, COUNT(*) FROM bookings GROUP BY status")).all())
    assert body["total_inbound"] == inbound
    assert body["hires"] == hires
    assert body["signup_completion_rate"] == pytest.approx(_rate(completed, inbound))
    assert body["handoff_rate"] == pytest.approx(_rate(handoffs, inbound))
    assert body["ai_reception_rate"] == pytest.approx(
        1.0 - _rate(handoffs, inbound) if inbound else 0.0)
    booked_total = (bstatus.get("booked", 0) + bstatus.get("done", 0)
                    + bstatus.get("no_show", 0))
    assert body["booking_to_interview_rate"] == pytest.approx(
        _rate(bstatus.get("done", 0), booked_total))
    if values:
        assert body["ai_first_response_mean_ms"] == pytest.approx(
            sum(values) / len(values))
        assert body["ai_first_response_p95_ms"] == pytest.approx(_p95(values))
    else:
        assert body["ai_first_response_mean_ms"] is None
        assert body["ai_first_response_p95_ms"] is None


def test_overview_filtered_matches_sql(client, db_engine):
    body = client.get("/api/v1/metrics/overview?channel=微信").json()
    with db_engine.connect() as conn:
        inbound = conn.execute(text(
            "SELECT COUNT(*) FROM events WHERE event_type = 'candidate.created' "
            "AND channel = '微信'")).scalar_one()
        hires = conn.execute(text(
            "SELECT COUNT(*) FROM candidates WHERE status = 'hired' "
            "AND channel = '微信'")).scalar_one()
    assert body["total_inbound"] == inbound
    assert body["hires"] == hires


def test_funnel_matches_sql(client, db_engine):
    stages = {s["stage"]: s for s in
              client.get("/api/v1/metrics/funnel").json()["stages"]}
    with db_engine.connect() as conn:
        inbound = conn.execute(text(
            "SELECT COUNT(*) FROM events "
            "WHERE event_type = 'candidate.created'")).scalar_one()
        signup = conn.execute(text(
            "SELECT COUNT(*) FROM events "
            "WHERE event_type = 'candidate.completed'")).scalar_one()
        booked = conn.execute(text(
            "SELECT COUNT(*) FROM events "
            "WHERE event_type = 'booking.created'")).scalar_one()
        interviewed = conn.execute(text(
            "SELECT COUNT(*) FROM bookings WHERE status = 'done'")).scalar_one()
        hired = conn.execute(text(
            "SELECT COUNT(*) FROM candidates WHERE status = 'hired'")).scalar_one()
    assert stages["inbound"]["count"] == inbound
    assert stages["signup_complete"]["count"] == signup
    assert stages["booked"]["count"] == booked
    assert stages["interviewed"]["count"] == interviewed
    assert stages["hired"]["count"] == hired
    prev = None
    for name in FUNNEL_STAGES:
        expected = None if prev is None else _rate(stages[name]["count"], prev)
        assert stages[name]["rate_from_prev"] == expected, name
        prev = stages[name]["count"]


def test_funnel_filtered_matches_sql(client, db_engine):
    stages = {s["stage"]: s for s in client.get(
        "/api/v1/metrics/funnel?channel=微信").json()["stages"]}
    with db_engine.connect() as conn:
        interviewed = conn.execute(text(
            "SELECT COUNT(*) FROM bookings b JOIN candidates c "
            "ON b.candidate_id = c.id "
            "WHERE b.status = 'done' AND c.channel = '微信'")).scalar_one()
        hired = conn.execute(text(
            "SELECT COUNT(*) FROM candidates WHERE status = 'hired' "
            "AND channel = '微信'")).scalar_one()
    assert stages["interviewed"]["count"] == interviewed
    assert stages["hired"]["count"] == hired


def test_concurrency_buckets_match_sql(client, db_engine):
    date_to = date.today()
    date_from = date_to - timedelta(days=30)
    body = client.get(
        "/api/v1/metrics/concurrency"
        f"?date_from={date_from.isoformat()}&date_to={date_to.isoformat()}").json()
    buckets = body["buckets"]
    assert len(buckets) == 31 * 24, len(buckets)  # hourly, 31 days inclusive
    total_active = sum(b["active"] for b in buckets)
    lo = f"{date_from.isoformat()} 00:00:00"
    hi = f"{(date_to + timedelta(days=1)).isoformat()} 00:00:00"
    with db_engine.connect() as conn:
        expected = conn.execute(text(
            "SELECT COUNT(*) FROM events "
            "WHERE event_type = 'candidate.created' "
            "AND created_at >= :lo AND created_at < :hi"),
            {"lo": lo, "hi": hi}).scalar_one()
    assert total_active == expected


# ---------------------------------------------------------------- filters

def test_filter_channel_narrows_overview(client):
    all_body = client.get("/api/v1/metrics/overview").json()
    wechat = client.get("/api/v1/metrics/overview?channel=微信").json()
    assert wechat["total_inbound"] <= all_body["total_inbound"]
    assert wechat["hires"] <= all_body["hires"]
    assert wechat["total_inbound"] > 0  # deterministic seed has 微信 rows


def test_filter_city_channels_match_sql(client, db_engine):
    body = client.get("/api/v1/metrics/channels?city=成都").json()
    with db_engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT channel, COUNT(*) FROM events "
            "WHERE event_type = 'candidate.created' AND city = '成都' "
            "GROUP BY channel")).all()
    expected = {channel: n for channel, n in rows}
    got = {row["channel"]: row["inbound"] for row in body["channels"]}
    assert got == expected


def test_filter_date_range_works(client):
    date_to = date.today()
    date_from = date_to - timedelta(days=7)
    resp = client.get(
        "/api/v1/metrics/overview"
        f"?date_from={date_from.isoformat()}&date_to={date_to.isoformat()}")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    all_body = client.get("/api/v1/metrics/overview").json()
    assert body["total_inbound"] <= all_body["total_inbound"]
