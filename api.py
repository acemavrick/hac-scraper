import asyncio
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


# ── lifespan ────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    Path(config.TEMP_DIR).mkdir(parents=True, exist_ok=True)
    Path(config.OUT_DIR).mkdir(parents=True, exist_ok=True)
    await browser.startup()
    cleanup_task = asyncio.create_task(_ttl_cleanup())
    log.good("api", f"ready on port {config.PORT}")

    yield

    # shutdown
    cleanup_task.cancel()
    # cancel any in-flight scraping tasks
    for order in task_store.values():
        if order._task and not order._task.done():
            order._task.cancel()
    await browser.shutdown()
    log.info("api", "shut down")


app = FastAPI(
    title="HAC Scraper API",
    version="0.2.0",
    default_response_class=ORJSONResponse,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── endpoints ───────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/allstatus")
async def get_all_status(key: str):
    """admin endpoint — pass key as query param"""
    if key != config.ADMIN_KEY:
        raise HTTPException(status_code=401, detail="unauthorized")

    return {
        "server": "online",
        "total_orders": len(task_store),
        "orders": [order.to_status_dict() for order in task_store.values()],
    }


@app.get("/order/status")
async def get_order_status(uid: str):
    order = task_store.get(uid)
    if not order:
        raise HTTPException(status_code=404, detail="order not found")

    return order.to_status_dict()


@app.post("/order/submit")
async def submit_order(request: classes.SubmitOrderRequest):
    order = classes.OrderTask(request.u, request.p, request.t)
    task_store[order.uid] = order
    order.start()
    log.info("api", f"order {order.uid[:8]} submitted ({len(request.t)} tasks)")
    return {"uid": order.uid}


@app.get("/download")
async def download_order(uname: str, uid: str):
    output_file = Path(config.OUT_DIR) / f"{uname}_{uid}.json"
    if not output_file.exists():
        raise HTTPException(status_code=404, detail="order not found")

    return FileResponse(output_file)
