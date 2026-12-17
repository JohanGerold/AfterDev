import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..execution.canonical import PROJECT
from ..intake.registry import Registry
from ..jobs.store import Conflict, Store
from ..jobs.worker import Worker
from .routes import router

SITE = PROJECT.parent / "hackathon Main Landing page"


def create_app(root=None, *, registry=None, test_evaluator=None, measure_run=None, start_worker=True):
    root = Path(root or PROJECT / "runner" / "runtime")
    registry = registry or Registry()

    @asynccontextmanager
    async def lifespan(app):
        app.state.registry = registry
        app.state.store = Store(root / "jobs.sqlite3", registry)
        overrides = {"measure_run": measure_run} if measure_run is not None else {}
        app.state.worker = Worker(app.state.store, registry, root / "execution", test_evaluator=test_evaluator, **overrides)
        if start_worker:
            app.state.worker.start()
        try:
            yield
        finally:
            if start_worker:
                app.state.worker.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def protect_tokens(request: Request, call_next):
        api_request = request.url.path.startswith("/api/v1/")
        credential_parameter = any(
            re.sub("[^a-z]", "", key.lower()) in {"token", "accesstoken", "bearer", "authorization", "buyertoken",
                                                  "developertoken", "capability", "handovercapability"}
            for key in request.query_params
        )
        if credential_parameter or api_request and request.query_params:
            return JSONResponse({"detail": "Credentials must use their authorized transport"}, status_code=400)
        response = await call_next(request)
        if api_request:
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        return JSONResponse({"detail": "Invalid request fields"}, status_code=422)

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(ValueError)
    async def invalid_value(request, exc):
        return JSONResponse({"detail": "Invalid request value"}, status_code=422)

    app.include_router(router)
    viewer = PROJECT / "viewer"
    app.mount("/design", StaticFiles(directory=viewer / "design", html=True), name="design")
    # The earlier viewer stays reachable; the buyer website is served same-origin with the API.
    app.mount("/viewer", StaticFiles(directory=viewer / "codex-design", html=True), name="viewer")
    app.mount("/", StaticFiles(directory=SITE, html=True), name="site")
    return app


app = create_app()
