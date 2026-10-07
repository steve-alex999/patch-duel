import json
import secrets
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from challenges.catalog import catalogue, challenge
from patch_duel.config import Settings
from patch_duel.db import Store
from patch_duel.lifecycle import TERMINAL, evaluation_view, freeze, queue, settle, view
from patch_duel.opponent import model_ready
from patch_duel.schemas import (
    ChallengeCard,
    ChallengeDetail,
    CreateRound,
    DraftRequest,
    Evaluation,
    FinalizeRequest,
    Health,
    History,
    Queued,
    RoundView,
    Source,
)


def create_app(settings=None):
    settings = settings or Settings()
    store = Store(settings.database)

    @asynccontextmanager
    async def lifespan(app):
        with store.transaction() as db:
            settle(db)
        yield

    app = FastAPI(title="Patch Duel", lifespan=lifespan)
    app.state.store = store
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def local_session(request: Request, call_next):
        host = request.headers.get("host", "")
        allowed = {
            f"{h}:{p}"
            for h in ("localhost", "127.0.0.1")
            for p in (settings.api_port, settings.ui_port)
        }
        if host not in allowed:
            return JSONResponse(
                {"detail": "Unexpected Host; use the configured loopback port."}, 403
            )
        origin = request.headers.get("origin")
        # Cross-origin reads are rejected too: an unrelated website must not read local drafts.
        if (origin and origin not in settings.origins) or request.headers.get(
            "sec-fetch-site"
        ) == "cross-site":
            return JSONResponse({"detail": "Cross-origin request rejected"}, 403)
        cookie = request.cookies.get("patch_duel_session", "")
        new = not (len(cookie) == 64 and all(c in "0123456789abcdef" for c in cookie))
        request.state.session = secrets.token_hex(32) if new else cookie
        response = await call_next(request)
        if new:
            response.set_cookie(
                "patch_duel_session",
                request.state.session,
                httponly=True,
                samesite="strict",
                max_age=365 * 24 * 3600,
            )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def owned(db, round_id, session):
        row = db.execute(
            "SELECT * FROM rounds WHERE id=? AND session=?", (round_id, session)
        ).fetchone()
        if not row:
            raise HTTPException(404, "Round not found in this local session")
        return row

    def readiness():
        with store.connect() as db:
            heartbeat = db.execute("SELECT * FROM runtime WHERE key='worker'").fetchone()
            docker = db.execute("SELECT * FROM runtime WHERE key='docker'").fetchone()
        fresh = bool(heartbeat and time.time() - heartbeat["updated"] < 10)
        ready = bool(
            fresh and docker and docker["value"] == "ready" and time.time() - docker["updated"] < 20
        )
        return fresh, ready, docker["value"] if docker else "Worker has not checked Docker yet"

    @app.get("/api/health", response_model=Health)
    def health():
        worker, docker, detail = readiness()
        live, reason, _ = model_ready(settings)
        return {
            "api": {"ready": True, "detail": "Ready"},
            "worker": {
                "ready": worker,
                "detail": "Ready" if worker else "Worker heartbeat missing or stale",
            },
            "docker": {"ready": docker, "detail": "Ready" if docker else detail},
            "opponent": {"ready": live, "detail": reason},
            "model": settings.model or None,
            "default_mode": settings.default_mode,
        }

    @app.get("/api/challenges", response_model=list[ChallengeCard])
    def challenges():
        return catalogue()

    @app.get("/api/challenges/{key}", response_model=ChallengeDetail)
    def detail(key: str):
        try:
            return challenge(key)
        except KeyError as exc:
            raise HTTPException(404, "Unknown challenge") from exc

    @app.post("/api/rounds", response_model=RoundView)
    def start(body: CreateRound, request: Request):
        session = request.state.session
        with store.transaction() as db:
            existing = db.execute(
                "SELECT * FROM rounds WHERE session=? AND create_key=?",
                (session, body.idempotency_key),
            ).fetchone()
            if existing:
                if existing["challenge"] != body.challenge or existing["mode"] != body.mode:
                    raise HTTPException(
                        409, "Idempotency key was used with different round options"
                    )
                return view(db, existing)
        worker, docker, _ = readiness()
        if not worker or not docker:
            raise HTTPException(
                503,
                "Evaluation unavailable: start the worker and Docker runner image (make setup; make dev).",
            )
        digest = None
        if body.mode == "live":
            ready, reason, digest = model_ready(settings)
            if not ready:
                raise HTTPException(503, reason)
        now = time.time()
        rid = uuid.uuid4().hex
        starter = challenge(body.challenge)["starter"]
        with store.transaction() as db:
            # A concurrent duplicate can arrive while readiness is being checked.
            existing = db.execute(
                "SELECT * FROM rounds WHERE session=? AND create_key=?",
                (session, body.idempotency_key),
            ).fetchone()
            if existing:
                if existing["challenge"] != body.challenge or existing["mode"] != body.mode:
                    raise HTTPException(409, "Idempotency key conflict")
                return view(db, existing)
            db.execute(
                "INSERT INTO rounds(id,session,create_key,challenge,version,seed,mode,model,digest,created,deadline,draft,challenge_snapshot) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    rid,
                    session,
                    body.idempotency_key,
                    body.challenge,
                    "1",
                    secrets.randbits(62),
                    body.mode,
                    settings.model if body.mode == "live" else None,
                    digest,
                    now,
                    now + 300,
                    starter,
                    json.dumps(challenge(body.challenge)),
                ),
            )
            db.execute("INSERT INTO drafts VALUES(?,?,?,?)", (rid, 0, starter, now))
            queue(db, rid, "generate")
            return view(db, owned(db, rid, session))

    @app.get("/api/rounds/{rid}", response_model=RoundView)
    def get_round(rid: str, request: Request):
        with store.transaction() as db:
            settle(db)
            return view(db, owned(db, rid, request.state.session))

    @app.patch("/api/rounds/{rid}/draft", response_model=RoundView)
    def save(rid: str, body: DraftRequest, request: Request):
        with store.transaction() as db:
            settle(db)
            row = owned(db, rid, request.state.session)
            if row["state"] != "active":
                raise HTTPException(409, "Patch is frozen; expiry uses the last saved draft")
            if row["revision"] != body.revision:
                raise HTTPException(409, "Draft revision conflict; reload the round before editing")
            db.execute(
                "UPDATE rounds SET draft=?,revision=revision+1 WHERE id=?", (body.source, rid)
            )
            db.execute(
                "INSERT INTO drafts VALUES(?,?,?,?)",
                (rid, body.revision + 1, body.source, time.time()),
            )
            return view(db, owned(db, rid, request.state.session))

    @app.post("/api/rounds/{rid}/public-tests", response_model=Queued)
    def public(rid: str, body: Source, request: Request):
        with store.transaction() as db:
            settle(db)
            row = owned(db, rid, request.state.session)
            if row["state"] != "active":
                raise HTTPException(409, "Public runs are closed after locking or expiry")
            pending = db.execute(
                "SELECT id FROM jobs WHERE round_id=? AND kind='public' AND status IN ('pending','running')",
                (rid,),
            ).fetchone()
            if pending:
                raise HTTPException(409, "One public run is already pending")
            if time.time() - row["last_public"] < 2:
                raise HTTPException(429, "Wait two seconds between public runs")
            jid = queue(db, rid, "public", "human", body.source)
            db.execute("UPDATE rounds SET last_public=? WHERE id=?", (time.time(), rid))
            return {"id": jid, "status": "pending"}

    @app.post("/api/rounds/{rid}/finalize", response_model=RoundView)
    def finalize(rid: str, body: FinalizeRequest, request: Request):
        with store.transaction() as db:
            row = owned(db, rid, request.state.session)
            if row["finalize_key"] == body.idempotency_key:
                return view(db, row)
            if row["state"] != "active":
                raise HTTPException(409, "One final submission is already frozen")
            if time.time() >= row["deadline"]:
                freeze(db, row)
            else:
                if row["revision"] != body.revision:
                    raise HTTPException(409, "Draft revision conflict; reload before locking")
                # Locking persists the current editor contents and the final submission together.
                db.execute("UPDATE rounds SET revision=revision+1 WHERE id=?", (rid,))
                db.execute(
                    "INSERT INTO drafts VALUES(?,?,?,?)",
                    (rid, body.revision + 1, body.source, time.time()),
                )
                freeze(db, row, body.source, body.idempotency_key)
            settle(db)
            return view(db, owned(db, rid, request.state.session))

    @app.get("/api/evaluations/{jid}", response_model=Evaluation)
    def evaluation(jid: str, request: Request):
        with store.connect() as db:
            job = db.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
            if not job:
                raise HTTPException(404, "Evaluation not found")
            row = owned(db, job["round_id"], request.state.session)
            if job["kind"] == "generate" or (
                job["kind"] == "final" and row["state"] not in TERMINAL
            ):
                raise HTTPException(404, "Evaluation is private until the reveal boundary")
            return evaluation_view(db, job)

    @app.get("/api/history", response_model=History)
    def history(
        request: Request,
        page: int = Query(default=1, ge=1),
        limit: int = Query(default=20, ge=1, le=50),
    ):
        with store.connect() as db:
            sql = "FROM rounds WHERE session=? AND state IN ('completed','unrated','evaluation_error')"
            total = db.execute("SELECT count(*) " + sql, (request.state.session,)).fetchone()[0]
            rows = db.execute(
                "SELECT * " + sql + " ORDER BY created DESC LIMIT ? OFFSET ?",
                (request.state.session, limit, (page - 1) * limit),
            ).fetchall()
            items = []
            for row in rows:
                snapshot = view(db, row)
                item = {
                    k: snapshot[k]
                    for k in ("id", "challenge", "created", "mode", "opponent_label", "state")
                }
                item["winner"] = snapshot.get("winner")
                for side in ("human", "opponent"):
                    submission = snapshot.get(side)
                    grade = (
                        submission["evaluation"]["result"]
                        if submission and submission["evaluation"]
                        else None
                    )
                    item[side + "_score"] = grade["total"] if grade else None
                items.append(item)
            return {"items": items, "total": total, "page": page}

    return app


app = create_app()
