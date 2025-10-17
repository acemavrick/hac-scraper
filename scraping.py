# scraping.py will run in its own environment (Docker image or process)
# it will be given a list of tasks to run and a temp dir it can use to store data
# it should end by writing "output.json" to the temp dir

from dataclasses import dataclass
import enum
import abc
import orjson
from pathlib import Path
from time import time as timestamp

class SubTaskType(enum.Enum):
    """
    Represents the types of subTasks.
    """
    TRANSCRIPT = "transcript"
    SCHEDULE = "schedule"
    ATTENDANCE = "attendance"
    ASSIGNMENTS = "assignments"

@dataclass
class EnvData:
    """
    Represents the environment data that the scraper will use.
    """
    temp_dir: Path # this is where the scraper will store its data, and where each SubTask will write its output
    username: str
    password: str
    tasks: list[SubTaskType]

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

    # generated fields
    start_timestamp: float
    end_timestamp: float
    _err: str | None

    def __init__(self, env_data: EnvData, type: SubTaskType):
        self.type = type
        self._env_data = env_data
        self.start_timestamp = timestamp()
        self.end_timestamp = None
        self._err = None

    @abc.abstractmethod
    def run(self):
        """
        Run the task, full cycle of downloading, parsing, and writing to output
        """
        pass

class ScheduleSubTask(SubTask):
    def __init__(self, env_data: EnvData):
        super().__init__(env_data, SubTaskType.SCHEDULE)
    
    def run(self):
        pass

def mainRunner():
    """ 
    Runs the main loop of the scraper.
    """
    # read env data from .env file
    # we can do this because the process will be running in its own working directory
    env_data = EnvData.from_env()

    pass

if __name__ == "__main__":
    mainRunner()