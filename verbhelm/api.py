"""FastAPI adapter. Run behind a TLS ingress. Fail closed when identity configuration is absent."""
import logging
import os
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from . import __version__
from .application import Application, ROUTES
from .studio import render
from .tools.contract import loads

LIMIT = 65536
log = logging.getLogger("uvicorn.error")


def create_app(application=None):
    app = FastAPI(title="Verbhelm", version=__version__, docs_url=None, redoc_url=None)
    engine = application or Application(os.environ["VERBHELM_DATABASE"], os.environ["VERBHELM_KEYS_FILE"],
                                        os.getenv("VERBHELM_CATALOG_DIR"))

    @app.middleware("http")
    async def headers(request: Request, call_next):
        request_id = uuid.uuid4().hex
        start = time.monotonic()
        try:
            result = await call_next(request)
        except Exception:
            result = JSONResponse({"status": "blocked", "reason": "INTERNAL_ERROR"}, 500)
        result.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                               "X-Request-ID": request_id, "X-Frame-Options": "DENY",
                               "Referrer-Policy": "no-referrer"})
        route = request.scope.get("route")
        log.info("request=%s route=%s status=%s duration_ms=%d", request_id,
                 getattr(route, "name", "unknown"), result.status_code, (time.monotonic() - start) * 1000)
        return result

    @app.get("/", include_in_schema=False)
    def studio():
        page, nonce = render()
        policy = (f"default-src 'none'; img-src data:; style-src 'nonce-{nonce}'; "
                  f"script-src 'nonce-{nonce}'; connect-src 'self'; frame-ancestors 'none'; "
                  "form-action 'none'; base-uri 'none'")
        return HTMLResponse(page, headers={"Content-Security-Policy": policy})

    @app.get("/healthz")
    def health():
        return {"status": "ok", "version": __version__}

    @app.get("/readyz")
    def ready():
        try:
            engine.ready()
            return {"status": "ready"}
        except Exception:
            return JSONResponse({"status": "unavailable"}, 503)

    async def invoke(request: Request):
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return JSONResponse({"reason": "JSON_REQUIRED"}, 415)
        data = bytearray()
        async for part in request.stream():
            if len(data) + len(part) > LIMIT:
                return JSONResponse({"reason": "REQUEST_TOO_LARGE"}, 413)
            data.extend(part)
        try:
            body = loads(data.decode("utf-8"))
        except (ValueError, RecursionError):
            return JSONResponse({"reason": "INVALID_JSON"}, 400)
        headers = request.headers.getlist("authorization")
        header = headers[0] if len(headers) == 1 else ""
        action = request.scope["route"].name
        code, response = await run_in_threadpool(engine.handle, action, body, header)
        return JSONResponse(response, code)

    from .mcp import TOOLS
    schemas = {item["name"][8:]: item["inputSchema"] for item in TOOLS}
    for action in ROUTES:
        schema = schemas.get(action, {"type": "object"})
        extra = {"requestBody": {"required": True, "content": {"application/json": {"schema": schema}}},
                 "security": [{"bearerAuth": []}]}
        app.add_api_route("/api/v1/" + action, invoke, name=action, methods=["POST"], openapi_extra=extra)
    unmodified = app.openapi

    def specification():
        doc = unmodified()
        doc.setdefault("components", {}).setdefault("securitySchemes", {})["bearerAuth"] = {
            "type": "http", "scheme": "bearer"}
        return doc

    app.openapi = specification
    return app
