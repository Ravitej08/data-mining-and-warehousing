from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import time
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Query  # type: ignore[import-not-found]
from pydantic import BaseModel, Field

from assistant.service import (
    AskRequest,
    CompareRequest,
    SummaryRequest,
    answer_research_question,
    compare_research_papers,
    summarize_research_paper,
)
from init_minio import ensure_research_bucket
from recommendations.service import (
    get_recommendations_for_user,
    populate_user_embeddings,
    rebuild_researcher_graph,
)
from search.database import connect_postgres
from scripts.ingestion.scheduler import run_batch_cycle
from scripts.ingestion.status import get_ingestion_status
from search.merge import list_duplicate_candidates, resolve_duplicate_candidate
from search.retrieval import SearchRequest, search_people_hybrid, search_research_items
from trends.repository import (
    TrendPeriod,
    get_monitoring,
    get_trends,
    resolve_activity_flag,
    resolve_monitoring_alert,
)
from warehouse.analytics import (
    DrillLevel,
    get_analytics_drilldown,
    get_institutional_analytics,
    reconcile_warehouse_with_postgres,
)
from warehouse.etl import export_star_schema

app = FastAPI(title="Chanakya Research Commons Data/ML Service")


def require_session(
    session_cookie: str | None = Cookie(default=None, alias="chanakya_session"),
    authorization: str | None = Header(default=None),
) -> dict[str, str]:
    token = session_cookie
    if not token and authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
    if not token or len(token) > 8192:
        raise HTTPException(status_code=401, detail="Authentication required")

    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured")

    try:
        encoded_header, encoded_payload, encoded_signature = token.split(".")
        decode = lambda part: base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
        header = json.loads(decode(encoded_header))
        claims = json.loads(decode(encoded_payload))
        signature = decode(encoded_signature)
        expected = hmac.new(
            secret.encode("utf-8"),
            f"{encoded_header}.{encoded_payload}".encode("ascii"),
            hashlib.sha256,
        ).digest()
        subject = str(UUID(claims.get("sub", "")))
        expires_at = claims.get("exp")
        if (
            header.get("alg") != "HS256"
            or not hmac.compare_digest(signature, expected)
            or not isinstance(expires_at, (int, float))
            or expires_at <= time.time()
        ):
            raise ValueError("invalid session")
    except (ValueError, TypeError, KeyError, AttributeError, binascii.Error, json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=401, detail="Invalid or expired session") from None

    with connect_postgres() as conn:
        row = conn.execute(
            "SELECT role, is_active FROM users WHERE user_id = %s::uuid",
            (subject,),
        ).fetchone()
    if not row or not row[1]:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return {"user_id": subject, "role": str(row[0])}


def require_admin(member: dict[str, str] = Depends(require_session)) -> dict[str, str]:
    if member["role"] != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return member


class EmbedUsersRequest(BaseModel):
    user_ids: list[str] | None = None
    force: bool = False


class PeopleSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=10, ge=1, le=50)
    viewer_id: str | None = None


class IngestionRefreshRequest(BaseModel):
    include_external: bool = False
    include_rss: bool = True
    limit_per_source: int = Field(default=25, ge=1, le=200)


class DuplicateResolveRequest(BaseModel):
    action: Literal["merge", "reject"]
    keep_item_id: UUID | None = None


class FlagResolveRequest(BaseModel):
    status: Literal["confirmed", "dismissed", "open"]
    reviewer_id: UUID


class AlertResolveRequest(BaseModel):
    status: Literal["open", "acknowledged", "resolved"]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/search")
def research_search(request: SearchRequest) -> dict:
    return search_research_items(request)


@app.post("/search/people")
def people_search(request: PeopleSearchRequest) -> dict:
    return search_people_hybrid(request.query, request.limit, request.viewer_id)


@app.post("/embeddings/users")
def refresh_user_embeddings(request: EmbedUsersRequest) -> dict:
    updated = populate_user_embeddings(user_ids=request.user_ids, force=request.force)
    return {"updated": updated}


@app.get("/recommendations")
def user_recommendations(
    limit: int = Query(default=10, ge=1, le=25),
    member: dict[str, str] = Depends(require_session),
) -> dict:
    return get_recommendations_for_user(member["user_id"], limit=limit)


@app.post("/recommendations/rebuild-graph")
def rebuild_graph() -> dict:
    return rebuild_researcher_graph()


@app.post("/assistant/ask")
def assistant_ask(request: AskRequest) -> dict:
    return answer_research_question(request)


@app.post("/assistant/summarize")
def assistant_summarize(request: SummaryRequest) -> dict:
    return summarize_research_paper(request)


@app.post("/assistant/compare")
def assistant_compare(request: CompareRequest) -> dict:
    return compare_research_papers(request)


@app.get("/ingestion/status")
def ingestion_status() -> dict:
    return get_ingestion_status()


@app.post("/ingestion/refresh")
def ingestion_refresh(
    request: IngestionRefreshRequest,
    _admin: dict[str, str] = Depends(require_admin),
) -> dict:
    return run_batch_cycle(
        include_external=request.include_external,
        include_rss=request.include_rss,
        limit_per_source=request.limit_per_source,
    )


@app.get("/duplicates")
def get_duplicates(
    status: str = Query(default="pending"),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict:
    return {"candidates": list_duplicate_candidates(status=status, limit=limit)}


@app.post("/duplicates/{candidate_id}/resolve")
def resolve_duplicate(candidate_id: UUID, request: DuplicateResolveRequest) -> dict:
    result = resolve_duplicate_candidate(candidate_id, request.action, request.keep_item_id)
    if not result:
        raise HTTPException(status_code=404, detail="Duplicate candidate not found")
    return result


@app.get("/trends")
def research_trends(period: TrendPeriod = "7d") -> dict:
    return get_trends(period)


@app.get("/monitoring")
def activity_monitoring(period: TrendPeriod = "7d") -> dict:
    return get_monitoring(period)


@app.patch("/monitoring/flags/{flag_id}")
def update_flag(flag_id: UUID, request: FlagResolveRequest) -> dict:
    updated = resolve_activity_flag(str(flag_id), request.status, str(request.reviewer_id))
    if not updated:
        raise HTTPException(status_code=404, detail="Activity flag not found")
    return updated


@app.patch("/monitoring/alerts/{alert_id}")
def update_alert(alert_id: UUID, request: AlertResolveRequest) -> dict:
    updated = resolve_monitoring_alert(str(alert_id), request.status)
    if not updated:
        raise HTTPException(status_code=404, detail="Monitoring alert not found")
    return updated


@app.get("/analytics/overview")
def analytics_overview(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    department_id: UUID | None = Query(default=None),
    topic_id: UUID | None = Query(default=None),
    user_id: UUID | None = Query(default=None),
    source: str | None = Query(default=None),
) -> dict:
    return get_institutional_analytics(
        start_date=start_date,
        end_date=end_date,
        department_id=str(department_id) if department_id else None,
        topic_id=str(topic_id) if topic_id else None,
        user_id=str(user_id) if user_id else None,
        source=source,
    )


@app.get("/analytics/drilldown")
def analytics_drilldown(
    level: DrillLevel = Query(default="university"),
    department_id: UUID | None = Query(default=None),
    topic_id: UUID | None = Query(default=None),
    user_id: UUID | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    source: str | None = Query(default=None),
) -> dict:
    return get_analytics_drilldown(
        level=level,
        department_id=str(department_id) if department_id else None,
        topic_id=str(topic_id) if topic_id else None,
        user_id=str(user_id) if user_id else None,
        start_date=start_date,
        end_date=end_date,
        source=source,
    )


@app.get("/analytics/reconcile")
def analytics_reconcile() -> dict:
    return reconcile_warehouse_with_postgres()


@app.post("/analytics/refresh")
def analytics_refresh() -> dict:
    return export_star_schema()


@app.on_event("startup")
def startup() -> None:
    ensure_research_bucket()
