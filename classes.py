from pydantic import Field, BaseModel
import asyncio
from uuid import uuid4
import time
import shutil
from pathlib import Path
import scrapingManager
from multiprocessing import Process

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
    _runningProcess: any # the running process that does the scraping
    _task_output_dir: Path # dir for the task's output (temp data)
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
        # start the scraping process, in a new process to isolate cwd and filesystem
        self._runningProcess = Process(
            target=scrapingManager.run_scraping,
            # id, username, password, tasks, output_dir
            args=(self._id, self.username, self.password, self.tasks, self._task_output_dir),
            daemon=True
        )
        self._runningProcess.start()

        # make a new Task to monitor the process without blocking
        asyncio.create_task(self._monitor_process())
    
    async def _monitor_process(self):
        while self._runningProcess.is_alive():
            await asyncio.sleep(1)  # check every second
        self._runningProcess.join()  # ensure process has finished
        self._on_task_done(None)  # call the done handler
    
    def get_status(self) -> bool:
        return self._runningProcess.is_alive() if self._runningProcess else False

    def _on_task_done(self, task: asyncio.Task):
        # find output file
        try:
            self._doneAt = time.time()
            output_file = self._task_output_dir / "output.json"
            if not output_file.exists():
                return
            out_dir = Path(OUT_DIR)
            out_dir.mkdir(parents=True, exist_ok=True)
            asyncio.create_task(
                asyncio.to_thread(shutil.copy, output_file, out_dir / f"{self.username}_{self._id}.json")
            )
        except Exception as e:
            print(f"Error occurred while copying output file: {e}")
        finally:
        # set the done at timestamp
            self._doneAt = time.time()