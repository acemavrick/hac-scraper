from fastapi import FastAPI, Request, Response
from fastapi.exceptions import HTTPException
from fastapi.responses import ORJSONResponse, FileResponse
import orjson
from runScraping import run_scraping
from uuid import uuid4
import asyncio
import uvloop
from pathlib import Path
import shutil
import time

uvloop.install()

class OrderTask:
    username: str
    password: str
    tasks: list[str]

    # generated fields
    _id: str
    _runningProcess: asyncio.Task  # task running on another thread
    _output_dir: str
    _submitAt: float | None  # timestamp when task was submitted
    _doneAt: float | None    # timestamp when task completed

    def __init__(self, username: str, password: str, tasks: list[str]):
        # generate stuff like id, output dir, etc.
        self._id = str(uuid4())

        self._output_dir = Path("./data/" + self._id)
        self._output_dir.mkdir(parents=True, exist_ok=True)

        self.username = username
        self.password = password
        self.tasks = tasks
        self._submitAt = time.time()
        self._doneAt = None
        self._runningProcess = None
    
    def start(self):
        # start the scraping process, in a new thread/process/whatever
        self._runningProcess = asyncio.create_task(run_scraping(self._id, self.username, self.password, self.tasks, self._output_dir))
        self._runningProcess.add_done_callback(lambda task: self._on_task_done())

    def get_status(self) -> bool:
        return self._runningProcess.done() if self._runningProcess else False

    def _on_task_done(self):
        # find output file
        output_file = self._output_dir / "output.json"
        if not output_file.exists():
            return
        
        # copy over to the output dir
        shutil.copy(output_file, Path("./outputs") / f"{self.username}_{self._id}.json")

        # delete the data dir (which is temporary)
        shutil.rmtree(self._output_dir)

        # set the done at timestamp
        self._doneAt = time.time()

app = FastAPI(
    title="Scraper API",
    version="0.1.0",
    default_response_class=ORJSONResponse,
)

# ensure key dirs
Path("./data").mkdir(parents=True, exist_ok=True)
Path("./outputs").mkdir(parents=True, exist_ok=True)

# will need a better way to manage running tasks
runningTasks: list[OrderTask] = []

@app.get("/health")
async def health():
    return {"status": "ok"}

# locked endpoint, to see status of server
@app.get("/allstatus")
async def get_status(request: Request):
    # extract parameters from query string
    body = await request.json()

    # completely random lol
    if body.get("key") != "1412134a12":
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
async def submit_order(request: Request):
    # extract parameters from json body
    body = await request.json()
    u = body["u"]
    p = body["p"]
    t = body["t"]

    # validate parameters
    if not u or not p or not t:
        return HTTPException(status_code=400, detail="Invalid parameters")
    
    # submit the order here
    newTask = OrderTask(u, p, t)
    runningTasks.append(newTask)
    newTask.start()
    return newTask._id

# will need to implement info protection, possibly through a token generated and sent back when confirming order?
@app.get("/download")
async def download_order(uname: str, uid: str):
    # look in the outputs dir for the file
    output_file = Path("./outputs") / f"{uname}_{uid}.json"
    if not output_file.exists():
        return HTTPException(status_code=404, detail="Order not found")
    
    # return the file
    return FileResponse(output_file)