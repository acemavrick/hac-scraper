import re
import asyncio
import secrets
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

import uvloop
from fastapi import FastAPI, HTTPException
from fastapi.responses import ORJSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

import browser
import config
import log
import classes

uvloop.install()


# ── task store (replaces the old list) ──────────────────────────

task_store: dict[str, classes.OrderTask] = {}


async def _ttl_cleanup():
    """periodically evict completed orders older than TTL"""
    import time
    while True:
        await asyncio.sleep(60)
        now = time.time()
        to_delete = []
        for uid, order in task_store.items():
            if order.is_terminal():
                done_at = order.timestamps.get("done")
                if done_at and (now - done_at) > config.TASK_TTL_SECONDS:
                    to_delete.append(uid)
        for uid in to_delete:
            del task_store[uid]
            log.debug("api", f"evicted completed order {uid[:8]}")


def _cleanup_orphaned_temp():
    """remove leftover temp dirs from previous crashes"""
    temp = Path(config.TEMP_DIR)
    if not temp.exists():
        return
    removed = 0
    for child in temp.iterdir():
        if child.is_dir():
            try:
                shutil.rmtree(child)
                removed += 1
            except OSError as e:
                log.warn("api", f"failed to clean orphan {child.name}: {e}")
    if removed:
        log.info("api", f"cleaned {removed} orphaned temp dir(s)")


# ── lifespan ────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    Path(config.TEMP_DIR).mkdir(parents=True, exist_ok=True)
    Path(config.OUT_DIR).mkdir(parents=True, exist_ok=True)
    _cleanup_orphaned_temp()
    await browser.startup()
    cleanup_task = asyncio.create_task(_ttl_cleanup())
    log.good("api", f"ready on port {config.PORT}")

    yield

    # shutdown — cancel cleanup loop + in-flight scraping, then await them
    cleanup_task.cancel()
    for order in task_store.values():
        order.cancel()

    pending = [
        o._task for o in task_store.values()
        if o._task and not o._task.done()
    ]
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)

    await browser.shutdown()
    log.info("api", "shut down")


app = FastAPI(
    title="HAC Scraper API",
    version="0.4.0",
    default_response_class=ORJSONResponse,
    lifespan=lifespan,
    swagger_ui_parameters={
        "tryItOutEnabled": False,
        "supportedSubmitMethods": [],
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── endpoints ───────────────────────────────────────────────────

_SAFE_UNAME = re.compile(r"^[a-zA-Z0-9._-]+$")


@app.get("/health", response_model=classes.HealthResponse)
async def health():
    """basic liveness probe"""
    return {"status": "ok"}


@app.get("/allstatus", response_model=classes.AllStatusResponse)
async def get_all_status(key: str):
    """admin endpoint — returns status of all orders. pass key as query param."""
    if not secrets.compare_digest(key, config.ADMIN_KEY):
        raise HTTPException(status_code=401, detail="unauthorized")

    return {
        "server": "online",
        "total_orders": len(task_store),
        "orders": [order.to_status_dict() for order in task_store.values()],
    }


@app.get("/order/status", response_model=classes.OrderStatusResponse)
async def get_order_status(uid: str):
    """poll an order's current status + subtask breakdown"""
    order = task_store.get(uid)
    if not order:
        raise HTTPException(status_code=404, detail="order not found")

    return order.to_status_dict()


@app.post("/order/submit", response_model=classes.SubmitOrderResponse)
async def submit_order(request: classes.SubmitOrderRequest):
    """submit a new scraping order — returns a uid to poll with"""
    order = classes.OrderTask(request.u, request.p, request.t)
    task_store[order.uid] = order
    order.start()
    log.info("api", f"order {order.uid[:8]} submitted ({len(request.t)} tasks)")
    return {"uid": order.uid}


@app.get("/download")
async def download_order(uname: str, uid: str):
    """download completed order output (encrypted)"""
    if not _SAFE_UNAME.match(uname):
        raise HTTPException(status_code=400, detail="invalid username format")

    output_file = Path(config.OUT_DIR) / f"data_{uname}_{uid}.enc"
    if not output_file.exists():
        raise HTTPException(status_code=404, detail="order not found")

    return FileResponse(
        output_file,
        media_type="application/octet-stream",
        filename=output_file.name,
    )
