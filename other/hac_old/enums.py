import enum
from typing import Optional


class TaskStatus(enum.Enum):
    # todo add better handling of timeout error
    """Enumeration of possible task statuses with detailed descriptions"""
    CREATED = "created"  # Task has been created but no action taken
    ACCEPTED = "accepted"  # Task has been accepted by scraper
    REJECTED = "rejected"  # Task was rejected (e.g., unsupported task type)
    QUEUED = "queued"  # Task is queued for execution
    SCRAPING = "scraping"  # Scraper is actively retrieving data
    SCRAPING_FAILED = "scraping_failed"  # Failed during the scraping phase
    DOWNLOAD_PARTIAL = "download_partial"  # Partial data has been downloaded
    DOWNLOADED = "downloaded"  # All data has been downloaded
    PARSING = "parsing"  # Parser is processing the data
    PARSING_FAILED = "parsing_failed"  # Failed during the parsing phase
    PARSE_PARTIAL = "parse_partial"  # Parsing is partially complete
    PARTIAL = "partial"  # Task completed but with partial data
    COMPLETE = "complete"  # Task completed successfully with all data
    FAILED = "failed"  # Task failed
    TIMED_OUT = "timed_out"  # Task timed out
    CANCELED = "canceled"  # Task was canceled

    @classmethod
    def is_terminal_status(cls, status: 'TaskStatus') -> bool:
        """Check if the status is a terminal status (no further progress expected)"""
        terminal_statuses = {
            cls.COMPLETE, cls.PARTIAL, cls.FAILED,
            cls.TIMED_OUT, cls.CANCELED, cls.REJECTED,
            cls.SCRAPING_FAILED, cls.PARSING_FAILED
        }
        return status in terminal_statuses

    @classmethod
    def is_successful_status(cls, status: 'TaskStatus') -> bool:
        """Check if the status indicates a successful result"""
        success_statuses = {cls.COMPLETE, cls.PARTIAL}
        return status in success_statuses

    @classmethod
    def get_progress_value(cls, status: 'TaskStatus') -> float:
        """Get a numeric representation of progress (0.0 to 1.0)"""
        progress_map = {
            cls.CREATED: 0.0,
            cls.ACCEPTED: 0.1,
            cls.QUEUED: 0.15,
            cls.SCRAPING: 0.25,
            cls.SCRAPING_FAILED: 0.0,  # Failed in scraping phase
            cls.DOWNLOAD_PARTIAL: 0.4,
            cls.DOWNLOADED: 0.5,
            cls.PARSING: 0.75,
            cls.PARSING_FAILED: 0.0,  # Failed in parsing phase
            cls.PARSE_PARTIAL: 0.85,
            cls.PARTIAL: 0.9,
            cls.COMPLETE: 1.0,
            cls.FAILED: 0.0,
            cls.TIMED_OUT: 0.0,
            cls.CANCELED: 0.0,
            cls.REJECTED: 0.0
        }
        return progress_map.get(status, 0.0)


class OrderStatus(enum.Enum):
    """Enumeration of possible order statuses with detailed descriptions"""
    CREATED = "created"  # Order has been created but not started
    PROCESSING = "processing"  # Order is being processed
    RECEIVED = "received"  # Order received by scraper
    AUTHENTICATING = "authenticating"  # Authentication in progress
    AUTHENTICATED = "authenticated"  # Successfully authenticated
    FAILED_AUTH = "failed_auth"  # Authentication failed
    SCRAPING = "scraping"  # Actively scraping data
    TASKS_QUEUED = "tasks_queued"  # Tasks are queued for execution
    TASKS_EXECUTION = "tasks_execution"  # Task execution in progress
    TASKS_EXECUTION_COMPLETE = "tasks_execution_complete"  # All tasks executed
    PARSING = "parsing"  # Data parsing in progress
    PARTIAL = "partial"  # Some tasks completed successfully
    COMPLETE = "complete"  # All tasks completed successfully
    FAILED = "failed"  # All tasks failed
    CANCELED = "canceled"  # Order was canceled
    TIMED_OUT = "timed_out"  # Order timed out

    @classmethod
    def from_string(cls, status_str: str) -> 'OrderStatus':
        """Convert a string to an OrderStatus enum value
        
        Args:
            status_str: String representation of the status
            
        Returns:
            Corresponding OrderStatus enum value
            
        Raises:
            ValueError: If the string doesn't match any OrderStatus value
        """
        try:
            return cls(status_str)
        except ValueError:
            valid_values = [status.value for status in cls]
            raise ValueError(f"Invalid status string: '{status_str}'. Valid values are: {valid_values}")

    @classmethod
    def safe_from_string(cls, status_str: str, default: 'OrderStatus' = None) -> Optional['OrderStatus']:
        """Safely convert a string to an OrderStatus enum value
        
        Args:
            status_str: String representation of the status
            default: Default value to return if conversion fails (None if not specified)
            
        Returns:
            Corresponding OrderStatus enum value or default if conversion fails
        """
        try:
            return cls(status_str)
        except ValueError:
            return default

    @classmethod
    def is_terminal_status(cls, status: 'OrderStatus') -> bool:
        """Check if the status is a terminal status (no further progress expected)"""
        terminal_statuses = {
            cls.COMPLETE, cls.PARTIAL, cls.FAILED,
            cls.FAILED_AUTH, cls.CANCELED, cls.TIMED_OUT
        }
        return status in terminal_statuses

    @classmethod
    def is_successful_status(cls, status: 'OrderStatus') -> bool:
        """Check if the status indicates a successful result"""
        success_statuses = {cls.COMPLETE, cls.PARTIAL}
        return status in success_statuses

    @classmethod
    def get_progress_value(cls, status: 'OrderStatus') -> float:
        """Get a numeric representation of progress (0.0 to 1.0)"""
        progress_map = {
            cls.CREATED: 0.0,
            cls.RECEIVED: 0.05,
            cls.AUTHENTICATING: 0.1,
            cls.AUTHENTICATED: 0.2,
            cls.FAILED_AUTH: 0.0,
            cls.TASKS_QUEUED: 0.25,
            cls.SCRAPING: 0.3,
            cls.TASKS_EXECUTION: 0.5,
            cls.TASKS_EXECUTION_COMPLETE: 0.7,
            cls.PARSING: 0.8,
            cls.PARTIAL: 0.9,
            cls.COMPLETE: 1.0,
            cls.FAILED: 0.0,
            cls.CANCELED: 0.0,
            cls.TIMED_OUT: 0.0
        }
        return progress_map.get(status, 0.0)
