from pydantic import Field, BaseModel
import asyncio
from uuid import uuid4
import time
import shutil
from pathlib import Path
from scrapingManager import run_scraping

TEMP_DIR = "./temp"
OUT_DIR = "./out"


class SubmitOrderRequest(BaseModel):
    u: str = Field(description="Username used to login")
    p: str = Field(description="Password used to login")
    t: list[str] = Field(description="Tasks to run")

class AdminGetRequest(BaseModel):
    key: str = Field(description="Key used to authenticate")

class OrderTask:
    username: str
    password: str
    tasks: list[str]

    # generated fields
    _id: str
    _runningProcess: asyncio.Task  # task running on another thread
    _task_output_dir: str # dir for the task's output (temp data)
    _submitAt: float | None  # timestamp when task was submitted
    _doneAt: float | None    # timestamp when task completed

    def __init__(self, username: str, password: str, tasks: list[str]):
        # generate stuff like id, output dir, etc.
        self._id = str(uuid4())

        self._task_output_dir = Path(TEMP_DIR + "/" + self._id)
        self._task_output_dir.mkdir(parents=True, exist_ok=True)

        self.username = username
        self.password = password
        self.tasks = tasks
        self._submitAt = time.time()
        self._doneAt = None
        self._runningProcess = None
    
    def start(self):
        # start the scraping process, in a new thread/process/whatever
        self._runningProcess = asyncio.create_task(run_scraping(self._id, self.username, self.password, self.tasks, self._task_output_dir))
        self._runningProcess.add_done_callback(lambda task: self._on_task_done())

    def get_status(self) -> bool:
        return self._runningProcess.done() if self._runningProcess else False

    def _on_task_done(self):
        # find output file
        output_file = self._task_output_dir / "output.json"
        if not output_file.exists():
            return
        
        # copy over to the output dir
        shutil.copy(output_file, Path(OUT_DIR) / f"{self.username}_{self._id}.json")

        # delete the temporary data dir
        shutil.rmtree(self._task_output_dir)

        # set the done at timestamp
        self._doneAt = time.time()