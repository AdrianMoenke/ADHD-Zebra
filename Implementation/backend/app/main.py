import logging
import time

from fastapi import FastAPI, Request

from app.api import routes


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

app = FastAPI(
    title="ADHS Analyse Demo",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
logger = logging.getLogger("adhs")
logger.setLevel(logging.INFO)

# Polling happens frequently and should not flood the demo logs.
_QUIET_PATHS = ("/api/session_status",)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000

    client = request.client.host if request.client else "-"
    message = (
        f'{client} - "{request.method} {request.url.path}" '
        f"{response.status_code} ({duration_ms:.0f}ms)"
    )

    if request.url.path.startswith(_QUIET_PATHS):
        logger.debug(message)
    else:
        logger.info(message)

    return response


# Frontend and API are served through the same Caddy/Nginx origin in the demo
# deployment. CORS is therefore intentionally not enabled.
app.include_router(routes.router, prefix="/api")


@app.get("/health")
def health():
    return {"status": "running"}


@app.get("/")
def root():
    return {"status": "running"}
