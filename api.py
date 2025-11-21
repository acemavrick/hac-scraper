from fastapi import FastAPI, Response, Request
from fastapi.exceptions import HTTPException
from fastapi.responses import ORJSONResponse, FileResponse
import uvloop
from pathlib import Path
import classes

uvloop.install()

app = FastAPI(
    title="Scraper API",
    version="0.1.0",
    default_response_class=ORJSONResponse,
    swagger_ui_parameters={
        "supportedSubmitMethods": [],
    }
)

# ensure key dirs
Path(classes.TEMP_DIR).mkdir(parents=True, exist_ok=True)
Path(classes.OUT_DIR).mkdir(parents=True, exist_ok=True)

# will need a better way to manage running tasks
app.state.runningTasks: list[classes.OrderTask] = []

@app.get("/")
@app.get("/health")
async def health():
    return {"status": "ok"}

# locked endpoint, to see status of server
@app.get("/allstatus")
async def get_status(request: Request, key: str):
    runningTasks = request.app.state.runningTasks

    # rando key btw
    if key != "1412134a12":
        raise HTTPException(status_code=401, detail="Unauthorized")

    return {
        "server": "online",
        "num tasks": len(runningTasks),
        "tasks": [(task._id, task.username, task.get_status(), task._submitAt, task._doneAt) for task in runningTasks],
    }

@app.get("/order/status/{uid:path}")
async def get_order_status(request: Request, uid: str):
    # catch everything after /order/status/ as uid (may include slashes)
    print("uid", uid)
    uid = uid.rstrip("/")  # normalize a trailing slash if present
    # ensure uid is properly formed
    if not uid or "/" in uid or any(c not in "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-" for c in set(uid)):
        raise HTTPException(status_code=400, detail="Invalid order ID")
    print(uid)
    runningTasks = request.app.state.runningTasks
    for task in runningTasks:
        if task._id == uid:
            return Response(status_code=200) if task.get_status() \
                else Response(status_code=202)
    raise HTTPException(status_code=404, detail="Order not found")

@app.post("/order/submit")
async def submit_order(raw_request: Request, request: classes.SubmitOrderRequest):
    runningTasks = raw_request.app.state.runningTasks

    u = request.u
    p = request.p
    t = request.t
    
    # submit the order here
    newTask = classes.OrderTask(u, p, t)
    runningTasks.append(newTask)
    newTask.start()
    return newTask._id

# may need to implement info protection, possibly through requiring password hash
# although requiring the uname *and* uid should be enough
@app.get("/download")
async def download_order(uname: str, uid: str):
    # look in the outputs dir for the file
    output_file = Path(classes.OUT_DIR) / f"{uname}_{uid}.json"
    if not output_file.exists():
        raise HTTPException(status_code=404, detail="Order not found")
    
    # return the file
    return FileResponse(output_file)