from fastapi import FastAPI, Response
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
)

# ensure key dirs
Path(classes.TEMP_DIR).mkdir(parents=True, exist_ok=True)
Path(classes.OUT_DIR).mkdir(parents=True, exist_ok=True)

# will need a better way to manage running tasks
runningTasks: list[classes.OrderTask] = []

@app.get("/health")
async def health():
    return {"status": "ok"}

# locked endpoint, to see status of server
@app.get("/allstatus")
async def get_status(request: classes.AdminGetRequest):
    # rando key btw
    if request.key != "1412134a12":
        return HTTPException(status_code=401, detail="Unauthorized")

    return {
        "server": "online",
        "num tasks": len(runningTasks),
        "tasks": [(task._id, task.username, task.get_status(), task._submitAt, task._doneAt) for task in runningTasks],
    }

@app.get("/order/status")
async def get_order_status(uid: str):
    for task in runningTasks:
        if task._id == uid:
            if task.get_status():
                return Response(status_code=200)
            else:
                return Response(status_code=202)
    return HTTPException(status_code=404, detail="Order not found")

@app.post("/order/submit")
async def submit_order(request: classes.SubmitOrderRequest):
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
        return HTTPException(status_code=404, detail="Order not found")
    
    # return the file
    return FileResponse(output_file)