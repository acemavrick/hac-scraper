import enum


class OrderStatus(enum.Enum):
    """order-level lifecycle states"""

    CREATED = "created"
    QUEUED = "queued"
    AUTHENTICATING = "authenticating"
    AUTHENTICATED = "authenticated"
    FAILED_AUTH = "failed_auth"
    SCRAPING = "scraping"
    PARTIAL = "partial"
    COMPLETE = "complete"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELED = "canceled"

    @classmethod
    def is_terminal(cls, status: "OrderStatus") -> bool:
        return status in {
            cls.COMPLETE,
            cls.PARTIAL,
            cls.FAILED,
            cls.FAILED_AUTH,
            cls.CANCELED,
            cls.TIMED_OUT,
        }

    @classmethod
    def is_success(cls, status: "OrderStatus") -> bool:
        return status in {cls.COMPLETE, cls.PARTIAL}

    @classmethod
    def progress(cls, status: "OrderStatus") -> float:
        return {
            cls.CREATED: 0.0,
            cls.QUEUED: 0.05,
            cls.AUTHENTICATING: 0.1,
            cls.AUTHENTICATED: 0.2,
            cls.FAILED_AUTH: 0.0,
            cls.SCRAPING: 0.4,
            cls.PARTIAL: 0.9,
            cls.COMPLETE: 1.0,
            cls.FAILED: 0.0,
            cls.CANCELED: 0.0,
            cls.TIMED_OUT: 0.0,
        }.get(status, 0.0)


class SubTaskStatus(enum.Enum):
    """per-subtask lifecycle states"""

    CREATED = "created"
    ACCEPTED = "accepted"
    SCRAPING = "scraping"
    SCRAPING_FAILED = "scraping_failed"
    DOWNLOADED = "downloaded"
    PARSING = "parsing"
    PARSING_FAILED = "parsing_failed"
    COMPLETE = "complete"
    FAILED = "failed"
    TIMED_OUT = "timed_out"

    @classmethod
    def is_terminal(cls, status: "SubTaskStatus") -> bool:
        return status in {
            cls.COMPLETE,
            cls.SCRAPING_FAILED,
            cls.PARSING_FAILED,
            cls.FAILED,
            cls.TIMED_OUT,
        }

    @classmethod
    def is_success(cls, status: "SubTaskStatus") -> bool:
        return status == cls.COMPLETE

    @classmethod
    def progress(cls, status: "SubTaskStatus") -> float:
        return {
            cls.CREATED: 0.0,
            cls.ACCEPTED: 0.1,
            cls.SCRAPING: 0.3,
            cls.SCRAPING_FAILED: 0.0,
            cls.DOWNLOADED: 0.5,
            cls.PARSING: 0.75,
            cls.PARSING_FAILED: 0.0,
            cls.COMPLETE: 1.0,
            cls.FAILED: 0.0,
            cls.TIMED_OUT: 0.0,
        }.get(status, 0.0)
