from dataclasses import dataclass, field
import enum


class SubTaskType(enum.Enum):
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


# handy lookup for validation
VALID_TASK_NAMES = {t.value for t in SubTaskType}


@dataclass
class ScrapeConfig:
    """everything the scraping layer needs to do its job"""

    username: str
    password: str
    tasks: list[SubTaskType]
    base_url: str  # e.g. "https://home-access.cfisd.net/HomeAccess"
    temp_dir: str  # per-order temp dir
    derived_key: bytes = field(default=b"", repr=False)
    key_salt: bytes = field(default=b"", repr=False)

    @property
    def urls(self) -> dict[str, str]:
        """build full urls from the base"""
        b = self.base_url
        return {
            "login": f"{b}/Account/LogOn?ReturnURL=%2fHomeAccess%2f",
            "home": f"{b}/",
            "transcript": f"{b}/Content/Student/Transcript.aspx",
            "schedule": f"{b}/Content/Student/Classes.aspx",
            "attendance": f"{b}/Content/Attendance/MonthlyView.aspx",
            "assignments": f"{b}/Content/Student/Assignments.aspx",
        }
