# scraping.py will run in its own environment (Docker image or process)
# it will be given a list of tasks to run and a temp dir it can use to store data
# it should end by writing "output.json" to the temp dir

from dataclasses import dataclass
import enum
import abc
import orjson
from playwright.async_api import BrowserContext
from pathlib import Path
from time import time as timestamp

DEF_URLS = {
    "login": "https://home-access.cfisd.net/HomeAccess/Account/LogOn?ReturnURL=%2fHomeAccess%2f",
    "home": "https://home-access.cfisd.net/HomeAccess/",
    "content": "https://home-access.cfisd.net/HomeAccess/Content/",
    "content_student": "https://home-access.cfisd.net/HomeAccess/Content/Student/",

    "transcript": "https://home-access.cfisd.net/HomeAccess/Content/Student/Transcript.aspx",
    "schedule": "https://home-access.cfisd.net/HomeAccess/Content/Student/Classes.aspx",
    "attendance": "https://home-access.cfisd.net/HomeAccess/Content/Attendance/MonthlyView.aspx",
    "assignments": "https://home-access.cfisd.net/HomeAccess/Content/Student/Assignments.aspx",
}

class SubTaskType(enum.Enum):
    """
    Represents the types of subTasks.
    """
    TRANSCRIPT = "transcript"
    SCHEDULE = "schedule"
    ATTENDANCE = "attendance"
    # ASSIGNMENTS = "assignments"
    
    def __eq__(self, other):
        if isinstance(other, SubTaskType):
            return self.value == other.value
        elif isinstance(other, str):
            return self.value == other
        return False
    
    def __str__(self):
        return self.value
    
    def __hash__(self):
        return hash(self.value)

@dataclass
class EnvData:
    """
    Represents the environment data that the scraper will use.
    """
    temp_dir: Path # this is where the scraper will store its data, and where each SubTask will write its output
    username: str
    password: str
    tasks: list[SubTaskType]
    context: BrowserContext | None = None

    @classmethod
    def from_env(cls):
        file_path = Path(".env")
        with open(file_path, "rb") as f:
            return cls(**orjson.loads(f.read()))

class SubTask(abc.ABC):
    """
    Abstract class for all subTasks.
    Represents a single task (of type SubTaskType) that the scraper will perform.
    """
    type: SubTaskType
    _env_data: EnvData
    _context: BrowserContext
    _new_page: any

    # generated fields
    start_timestamp: float
    end_timestamp: float | None
    _err: str | None

    def __init__(self, env_data: EnvData, type: SubTaskType, new_page: any = None) -> None:
        self.type = type
        self._env_data = env_data
        self.start_timestamp = timestamp()
        self.end_timestamp = None
        self._err = None
        self._new_page = new_page


    @abc.abstractmethod
    async def run(self):
        """
        Run the task, full cycle of downloading, parsing, and writing to output
        """
        pass
