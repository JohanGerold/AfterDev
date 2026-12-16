import asyncio
import re
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import Response, StreamingResponse

from ..execution.canonical import PROJECT, canonical
from ..intake.registry import RESOURCE_NAMES
from ..jobs.store import TERMINAL
from .models import Decision, Dispute, Exchange, Handover, NewCheck, ResourceUpdate, Review, RunRequest

router = APIRouter(prefix="/api/v1")
AUTH = re.compile(r"Bearer ([A-Za-z0-9_-]{40,100})", re.IGNORECASE)


def principal(request: Request, authorization: Annotated[str | None, Header()] = None):
    match = AUTH.fullmatch(authorization or "")
    actor = request.app.state.store.principal(match[1]) if match else None
    if actor is None:
        raise HTTPException(401, "Bearer authorization required", headers={"WWW-Authenticate": "Bearer"})
    return actor


Actor = Annotated[tuple[str, str], Depends(principal)]


def scoped(actor, check_id, role=None):
    if actor[0] != check_id or role is not None and actor[1] != role:
        raise HTTPException(403, "This capability does not grant access")


def known_run(store, run_id, actor, role=None):
    row = store.run(run_id)
    if row is None:
        raise HTTPException(404, "Run not found")
    scoped(actor, row["checkId"], role)
    return row


def database(request):
    return request.app.state.store


def safe_key(value):
    if value and not re.fullmatch(r"[A-Za-z0-9_.-]{1,120}", value):
        raise HTTPException(422, "Invalid idempotency key")
    return value


@router.post("/checks", status_code=201)
def create_check(request: Request, body: NewCheck | None = None):
    return database(request).create_check(business_name=body.businessName if body else None)


@router.get("/checks/{check_id}")
def get_check(check_id: str, request: Request, actor: Actor):
    scoped(actor, check_id)
    return database(request).home(check_id)


@router.get("/checks/{check_id}/resources")
def get_resources(check_id: str, request: Request, actor: Actor):
    scoped(actor, check_id, "buyer")
    return database(request).resource_states(check_id)


@router.post("/checks/{check_id}/resources/{resource_name}")
def update_resource(check_id: str, resource_name: str, body: ResourceUpdate, request: Request, actor: Actor):
    scoped(actor, check_id, "buyer")
    return database(request).set_resource_state(check_id, resource_name, body.connected, notify=body.notify)


@router.post("/checks/{check_id}/reconcile")
def reconcile_resources(check_id: str, request: Request, actor: Actor):
    scoped(actor, check_id, "buyer")
    return database(request).reconcile(check_id)


@router.get("/checks/{check_id}/shadow-report")
def shadow_report(check_id: str, request: Request, actor: Actor):
    scoped(actor, check_id, "buyer")
    return database(request).shadow_report(check_id)


@router.post("/handovers/exchange")
def exchange(request: Request, body: Exchange):
    exchange_result = database(request).exchange(body.capability)
    if not exchange_result:
        raise HTTPException(403, "Capability is invalid, expired or already exchanged")
    return exchange_result


@router.get("/sources")
def sources(request: Request, actor: Actor):
    return {"sources": [source.public() for source in request.app.state.registry.sources.values()]}


@router.get("/handovers/{handover_id}")
def get_handover(handover_id: str, request: Request, actor: Actor):
    row = database(request).handover(handover_id)
    if not row:
        raise HTTPException(404, "Handover not found")
    check_id, submission = row
    scoped(actor, check_id)
    return {"id": handover_id, "checkId": check_id, "submission": submission, "agencyResourceNames": list(RESOURCE_NAMES),
            **sources(request, actor)}


@router.put("/handovers/{handover_id}")
def submit_handover(handover_id: str, body: Handover, request: Request, actor: Actor):
    db = database(request)
    existing = db.handover(handover_id)
    if not existing:
        raise HTTPException(404, "Handover not found")
    scoped(actor, existing[0], "developer")
    submission = body.model_dump()
    try:
        request.app.state.registry.validate(submission)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.submit(existing[0], handover_id, submission)
    return {"id": handover_id, "submission": submission}


@router.post("/checks/{check_id}/runs", status_code=202)
def enqueue(check_id: str, request: Request, actor: Actor, body: RunRequest | None = None,
            idempotency_key: Annotated[str | None, Header()] = None):
    scoped(actor, check_id, "buyer")
    db = database(request)
    run_id = db.queue(check_id, (body or RunRequest()).model_dump(), safe_key(idempotency_key))
    request.app.state.worker.wakeup.set()
    return db.run(run_id)


@router.get("/runs/{run_id}")
def poll(run_id: str, request: Request, actor: Actor):
    return known_run(database(request), run_id, actor)


@router.get("/runs/{run_id}/events")
async def events(run_id: str, request: Request, actor: Actor, last_event_id: Annotated[str | None, Header()] = None):
    store = database(request)
    known_run(store, run_id, actor)
    if last_event_id is not None and not re.fullmatch(r"[0-9]{1,18}", last_event_id):
        raise HTTPException(422, "Invalid Last-Event-ID")
    after = int(last_event_id or 0)

    async def stream():
        cursor = after
        while not await request.is_disconnected():
            run = await asyncio.to_thread(store.run, run_id)
            emitted = await asyncio.to_thread(store.events, run_id, cursor)
            for event in emitted:
                cursor = event["id"]
                yield b"id: " + str(cursor).encode() + b"\nevent: progress\ndata: " + canonical(event) + b"\n\n"
            if run["state"] in TERMINAL:
                break
            if not emitted:
                yield b": keepalive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.post("/runs/{run_id}/cancel", status_code=202)
def cancel(run_id: str, request: Request, actor: Actor):
    db = database(request)
    known_run(db, run_id, actor, "buyer")
    db.cancel(run_id)
    return db.run(run_id)


@router.post("/runs/{run_id}/retest", status_code=202)
def retest(run_id: str, request: Request, actor: Actor, idempotency_key: Annotated[str | None, Header()] = None):
    db = database(request)
    parent = known_run(db, run_id, actor, "buyer")
    successor = db.queue(parent["checkId"], None, safe_key(idempotency_key), parent=run_id)
    request.app.state.worker.wakeup.set()
    return db.run(successor)


@router.get("/runs/{run_id}/result")
def result(run_id: str, request: Request, actor: Actor):
    db = database(request)
    known_run(db, run_id, actor)
    data = db.result(run_id)
    if data is None:
        raise HTTPException(404, "No published result")
    return data


def read_evidence(run_id, request, actor, kind, key=None, media_type="application/json"):
    db = database(request)
    known_run(db, run_id, actor)
    raw = db.evidence(run_id, kind, key)
    if raw is None:
        raise HTTPException(404, "No published evidence")
    return Response(raw, media_type=media_type, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/runs/{run_id}/pairs/{criterion}")
def pair(run_id: str, criterion: str, request: Request, actor: Actor):
    return read_evidence(run_id, request, actor, "pair", criterion)


@router.get("/runs/{run_id}/ledger")
def ledger(run_id: str, request: Request, actor: Actor):
    return read_evidence(run_id, request, actor, "ledger")


@router.get("/runs/{run_id}/segments/{digest}")
def segment(run_id: str, digest: str, request: Request, actor: Actor):
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise HTTPException(404, "Unknown segment")
    return read_evidence(run_id, request, actor, "segment", digest, "application/x-ndjson")


@router.get("/checks/{check_id}/history")
def history(check_id: str, request: Request, actor: Actor):
    scoped(actor, check_id, "buyer")
    return {"entries": database(request).history(check_id)}


@router.post("/checks/{check_id}/decisions", status_code=201)
def decision(check_id: str, body: Decision, request: Request, actor: Actor):
    scoped(actor, check_id, "buyer")
    db = database(request)
    if body.runId:
        known_run(db, body.runId, actor, "buyer")
    return db.record_human(check_id, "decision", body.model_dump())


@router.post("/checks/{check_id}/disputes", status_code=201)
def dispute(check_id: str, body: Dispute, request: Request, actor: Actor):
    scoped(actor, check_id, "buyer")
    db = database(request)
    known_run(db, body.runId, actor, "buyer")
    return db.record_human(check_id, "dispute", body.model_dump())


@router.post("/checks/{check_id}/r04", status_code=201)
def review(check_id: str, body: Review, request: Request, actor: Actor):
    scoped(actor, check_id, "buyer")
    db = database(request)
    known_run(db, body.runId, actor, "buyer")
    if not body.reviewer.strip() or not body.note.strip():
        raise HTTPException(422, "A reviewer name and review note are required")
    return db.record_human(check_id, "r04", body.model_dump())


@router.get("/spec/{name}")
def locked_spec(name: str):
    if name not in {"viewer-labels", "verdict-map"}:
        raise HTTPException(404, "Unknown specification")
    filename = "verdict-map.v1.json" if name == "verdict-map" else "viewer-labels.json"
    return Response((PROJECT / "spec" / filename).read_bytes(), media_type="application/json")
