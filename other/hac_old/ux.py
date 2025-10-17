import json
import time
from datetime import datetime as dt
from typing import Dict, List, Optional, Any, Union

from hac.enums import TaskStatus, OrderStatus
from hac.logger import *

MODULE_META = ["ux", "blue"]


class TimestampTracker:
    """Tracks timestamps for different stages of processing"""

    def __init__(self) -> None:
        """Initialize with an empty timestamp dictionary"""
        self.timestamps: Dict[str, float] = {}

    def mark(self, stage: str) -> None:
        """Mark the current time for a specific stage"""
        self.timestamps[stage] = time.time()

    def get(self, stage: str) -> Optional[float]:
        """Get the timestamp for a specific stage"""
        return self.timestamps.get(stage)

    def get_formatted(self, stage: str) -> Optional[str]:
        """Get a human-readable timestamp for a specific stage"""
        ts = self.get(stage)
        if ts is None:
            return None
        return dt.fromtimestamp(ts).isoformat()

    def get_all_formatted(self) -> Dict[str, str]:
        """Get all timestamps in human-readable format"""
        return {stage: dt.fromtimestamp(ts).isoformat()
                for stage, ts in self.timestamps.items()}

    def get_duration(self, start_stage: str, end_stage: str) -> Optional[float]:
        """Calculate duration between two stages in seconds"""
        start_time = self.get(start_stage)
        end_time = self.get(end_stage)

        if start_time is None or end_time is None:
            return None

        return end_time - start_time


def timestamp() -> float:
    """Return current timestamp in seconds since epoch"""
    return time.time()


class Task:
    """Represents an individual task for the scraper to perform."""

    def __init__(self, id: str, name: str) -> None:
        """Initialize a new task with the specified ID and name
        
        Args:
            id: Unique identifier for the task
            name: Name of the task (e.g., "transcript", "schedule")
        """
        self.url: Optional[str] = None
        self.scraper_out: Any = None
        self.json_out: Optional[str] = None
        self.error_message: Optional[str] = None
        self.function = None

        self.id: str = id
        self.name: str = name
        self.status: TaskStatus = TaskStatus.CREATED
        self.timestamps: TimestampTracker = TimestampTracker()
        self.timestamps.mark(TaskStatus.CREATED.value)

        # For tracking partial data
        self.completion_percentage: float = 0.0
        self.attempted: bool = False

    def set_url(self, new_url: str) -> None:
        """Set the URL for this task"""
        self.url = new_url
        self.mark_timestamp(TaskStatus.ACCEPTED.value)

    def set_scraper_out(self, output: Any) -> None:
        """Store the raw output from the scraper"""
        self.scraper_out = output
        self.mark_timestamp(TaskStatus.DOWNLOADED.value)

    def get_scraper_out(self) -> Any:
        """Get the raw output from the scraper"""
        return self.scraper_out

    def clear_scraper_out(self) -> None:
        """Clear the raw output (typically after parsing)"""
        self.scraper_out = None

    def set_json_out(self, output: str) -> None:
        """Store the JSON output from the parser"""
        self.json_out = output

    def get_json_out(self) -> Optional[str]:
        """Get the JSON output from the parser"""
        return self.json_out

    def get_status(self) -> TaskStatus:
        """Get the current status of the task"""
        return self.status

    def set_status(self, status: Union[TaskStatus, str]) -> None:
        """Set the task status and record a timestamp
        
        Args:
            status: New status (can be TaskStatus enum or string)
        """
        if isinstance(status, str):
            try:
                self.status = TaskStatus(status)
            except ValueError:
                log_warning(MODULE_META, f"Invalid task status string: {status}. Setting to FAILED.")
                self.status = TaskStatus.FAILED
        elif isinstance(status, TaskStatus):
            self.status = status
        else:
            log_warning(MODULE_META, f"Invalid task status type: {type(status)}. Setting to FAILED.")
            self.status = TaskStatus.FAILED

        # Mark the timestamp for this status
        self.mark_timestamp(self.status.value)

        # Update completion percentage based on status
        self.completion_percentage = TaskStatus.get_progress_value(self.status)

        # If it's a terminal status, mark the task as attempted
        if TaskStatus.is_terminal_status(self.status):
            self.attempted = True

    def mark_timestamp(self, stage: str) -> None:
        """Record a timestamp for a specific stage"""
        self.timestamps.mark(stage)

    def set_error(self, message: str, error_type: str = "general") -> None:
        """Set an error message and update status to the appropriate error status
        
        Args:
            message: Error message describing what went wrong
            error_type: Type of error (general, scraping, parsing)
        """
        self.error_message = message

        # Set appropriate error status based on the type
        if error_type == "scraping":
            self.set_status(TaskStatus.SCRAPING_FAILED)
        elif error_type == "parsing":
            self.set_status(TaskStatus.PARSING_FAILED)
        else:
            self.set_status(TaskStatus.FAILED)

    def is_complete(self) -> bool:
        """Check if the task is complete (successfully or not)"""
        return TaskStatus.is_terminal_status(self.status)

    def is_successful(self) -> bool:
        """Check if the task completed successfully"""
        return TaskStatus.is_successful_status(self.status)

    def get_completion_percentage(self) -> float:
        """Get the completion percentage (0.0 to 1.0)"""
        return self.completion_percentage


class Order:
    """Represents a set of tasks for the scraper to perform.
    E.g. scraping the transcript, schedule, and attendance."""

    acceptable_tasks = ["transcript", "schedule", "attendance", "assignments"]

    # Status codes that indicate the order has finished processing
    FINISHED_CODE = [
        OrderStatus.COMPLETE,
        OrderStatus.FAILED,
        OrderStatus.PARTIAL,
        OrderStatus.FAILED_AUTH,
        OrderStatus.CANCELED,
        OrderStatus.TIMED_OUT
    ]
    # Status codes that indicate the order was successful (upon completion)
    SUCCESS_CODE = [
        OrderStatus.COMPLETE,
        OrderStatus.PARTIAL,
    ]
    # Status codes that indicate the order was not successful (upon completion)
    FAILURE_CODE = [
        OrderStatus.FAILED,
        OrderStatus.FAILED_AUTH,
        OrderStatus.CANCELED,
        OrderStatus.TIMED_OUT
    ]

    def __init__(self, auth: List[str], *tasks: str) -> None:
        """Initialize a new Order with the given authorization and tasks.
        
        Args:
            auth: A [username, password] list of credentials
            tasks: List of task names to perform
        """
        self.log_meta = MODULE_META

        # Validate and set credentials
        if not isinstance(auth, list) or len(auth) != 2:
            raise ValueError("Auth must be a [username, password] list")

        self.uname, self.pwd = auth

        # Create Task objects for each requested task
        self.tasks: List[Task] = []
        for task_name in sorted(tasks):
            if task_name in self.acceptable_tasks:
                self.tasks.append(Task(self.uname, task_name))
            else:
                log_warning(self.log_meta, f"Task '{task_name}' is not supported and will be ignored")

        # Initialize order status
        self.status: OrderStatus = OrderStatus.CREATED
        self.error_message: Optional[str] = None

        # Initialize timestamp tracker
        self.timestamps: TimestampTracker = TimestampTracker()
        self.timestamps.mark(OrderStatus.CREATED.value)

        # Initialize metadata
        self.meta: Dict[str, Any] = {
            "username": self.uname,
            "creation_time": timestamp(),
            "tasks": [task.name for task in self.tasks]
        }

        log_info(self.log_meta, f"Created order for {self.uname} with tasks {[task.name for task in self.tasks]}.")

    def update_status_from_tasks(self) -> None:
        """Update the order status based on the status of its tasks.
        Should be called whenever task statuses change to ensure order status is in sync.
        """
        # Skip if no tasks or already in terminal status
        if not self.tasks or self.is_complete():
            return
            
        # Check for authentication failure first
        if self.status == OrderStatus.FAILED_AUTH:
            return
            
        # Count different task states
        total_tasks = len(self.tasks)
        completed_tasks = sum(1 for task in self.tasks if task.is_complete())
        successful_tasks = sum(1 for task in self.tasks if task.is_successful())
        failed_tasks = sum(1 for task in self.tasks if task.is_complete() and not task.is_successful())
        
        # Determine status based on task counts
        if completed_tasks == total_tasks:
            # All tasks completed (successfully or not)
            if successful_tasks == total_tasks:
                # All tasks succeeded
                self.set_status(OrderStatus.COMPLETE)
                log_good(self.log_meta, f"All {total_tasks} tasks completed successfully.")
            elif successful_tasks > 0:
                # Some tasks succeeded, some failed
                self.set_status(OrderStatus.PARTIAL)
                log_warning(self.log_meta, f"{successful_tasks}/{total_tasks} tasks completed successfully, {failed_tasks} failed.")
            else:
                # All tasks failed
                self.set_status(OrderStatus.FAILED)
                log_error(self.log_meta, f"All {total_tasks} tasks failed.")
        elif successful_tasks > 0:
            # Some tasks completed successfully, but others still in progress
            log_info(self.log_meta, f"{successful_tasks} tasks completed successfully, {total_tasks - completed_tasks} still in progress.")
        else:
            # No tasks completed successfully yet
            # Keep current status if it's a non-terminal status
            log_info(self.log_meta, f"No tasks completed successfully yet. {completed_tasks} completed, {total_tasks - completed_tasks} in progress.")

    def deliver(self) -> None:
        """Deliver the order to a new scraper for processing."""
        log_info(self.log_meta, f"Delivering order for {self.uname} to scraper.")
        self.timestamps.mark("delivery_started")
        self.set_status(OrderStatus.RECEIVED)

        from hac.scraper import Scraper
        Scraper(self)

    def get_uname(self) -> str:
        """Get the username for this order"""
        return self.uname

    def get_pwd(self) -> str:
        """Get the password for this order"""
        return self.pwd

    def add_tasks(self, *task_names: str) -> None:
        """Add additional tasks to this order
        
        Args:
            task_names: Names of tasks to add
        """
        for task_name in task_names:
            if task_name in self.acceptable_tasks:
                self.tasks.append(Task(self.uname, task_name))
                log_info(self.log_meta, f"Added task {task_name} to order for {self.uname}")
            else:
                log_warning(self.log_meta, f"Task '{task_name}' is not supported and will be ignored")

    def get_task_by_name(self, name: str) -> Optional[Task]:
        """Find a task by name
        
        Args:
            name: Name of the task to find
            
        Returns:
            The Task object or None if not found
        """
        for task in self.tasks:
            if task.name == name:
                return task
        return None

    def set_status(self, status: Union[OrderStatus, str]) -> None:
        """Set the order status and record a timestamp
        
        Args:
            status: New status (can be OrderStatus enum or string)
        """
        if isinstance(status, str):
            try:
                self.status = OrderStatus(status)
            except ValueError:
                log_warning(self.log_meta, f"Invalid order status string: {status}. Setting to FAILED.")
                self.status = OrderStatus.FAILED
        elif isinstance(status, OrderStatus):
            self.status = status
        else:
            log_warning(self.log_meta, f"Invalid order status type: {type(status)}. Setting to FAILED.")
            self.status = OrderStatus.FAILED

        # Mark the timestamp for this status
        self.timestamps.mark(self.status.value)

    def set_error(self, message: str) -> None:
        """Set an error message and update status to FAILED
        
        Args:
            message: Error message describing what went wrong
        """
        self.error_message = message
        self.set_status(OrderStatus.FAILED)

    def is_complete(self) -> bool:
        """Check if the order is complete (successfully or not)"""
        return self.status in self.FINISHED_CODE

    def is_successful(self) -> bool:
        """Check if the order completed successfully"""
        return OrderStatus.is_successful_status(self.status)

    def get_completion_percentage(self) -> float:
        """Calculate overall completion percentage based on tasks
        
        Returns:
            Completion percentage from 0.0 to 1.0
        """
        if not self.tasks:
            return 0.0

        # If order status indicates failure, return 0
        if self.status in [OrderStatus.FAILED, OrderStatus.FAILED_AUTH,
                           OrderStatus.CANCELED, OrderStatus.TIMED_OUT]:
            return 0.0

        # If all tasks are complete successfully, return 1.0
        if all(task.is_successful() for task in self.tasks):
            return 1.0

        # Calculate weighted average of task completion
        total_completed = sum(task.get_completion_percentage() for task in self.tasks)
        return total_completed / len(self.tasks)

    def json(self, pretty: bool = False) -> str:
        """Return a JSON representation of the order
        
        Args:
            pretty: Whether to format the JSON with indentation
            
        Returns:
            JSON string representing the order and tasks
        """
        # Construct a streamlined dict of the order
        order_dict = {
            "username": self.uname,
            "status": self.status.value
        }

        # Create simplified metadata
        metadata = {}
        metadata["username"] = self.uname
        metadata["creation_time"] = self.meta.get("creation_time", 0)
        metadata["tasks"] = [task.name for task in self.tasks]

        # Simplified timestamps - only key stages
        simple_timestamps = {}
        all_timestamps = self.timestamps.get_all_formatted()

        # Only include the key timestamps
        if "created" in all_timestamps:
            simple_timestamps["created"] = all_timestamps["created"]

        if "authenticated" in all_timestamps:
            simple_timestamps["logged_in"] = all_timestamps["authenticated"]

        # Add finish timestamp based on any terminal status
        for status in self.FINISHED_CODE:
            status_value = status.value
            if status_value in all_timestamps:
                simple_timestamps["finished"] = all_timestamps[status_value]
                break

        metadata["timestamps"] = simple_timestamps

        # Add task status summary
        task_status = {}
        error_summary = {"auth": False, "scraping": [], "parsing": []}

        # Check for auth errors
        if self.status == OrderStatus.FAILED_AUTH:
            error_summary["auth"] = True

        # Process each task
        for task in self.tasks:
            task_status[task.name] = task.status.value

            # Track errors by type in the error summary
            if task.status == TaskStatus.SCRAPING_FAILED:
                error_summary["scraping"].append(task.name)
            elif task.status == TaskStatus.PARSING_FAILED:
                error_summary["parsing"].append(task.name)

        metadata["task_status"] = task_status
        metadata["error_summary"] = error_summary

        # Add completion summary
        completion = {
            "success_rate": self.get_completion_percentage(),
            "task_count": len(self.tasks),
            "successful_tasks": sum(1 for task in self.tasks if task.is_successful())
        }
        metadata["completion"] = completion

        # Add metadata to order
        order_dict["metadata"] = metadata

        # Add simplified tasks
        task_dict = {}
        for task in self.tasks:
            task_dict[task.name] = {
                "status": task.status.value,
                "contents": json.loads(task.json_out) if task.json_out else None
            }

        order_dict["tasks"] = task_dict
        return json.dumps(order_dict, indent=4 if pretty else None)

    def detailed_info(self) -> str:
        """Return a detailed string representation of the order
        
        Returns:
            Multi-line string with order details
        """
        task_statuses = "\n\t".join([
            f"{task.name} ({task.status.value}, {task.get_completion_percentage() * 100:.1f}%)"
            for task in self.tasks
        ])

        timestamps = "\n\t".join([
            f"{stage}: {timestamp}"
            for stage, timestamp in self.timestamps.get_all_formatted().items()
        ])

        return f"""\
Order by "{self.uname}":
Status: {self.status.value} ({self.get_completion_percentage() * 100:.1f}% complete)
Error: {self.error_message or "None"}
Tasks:
\t{task_statuses}
Timestamps:
\t{timestamps}
Meta:
\t{",\n\t".join([f'{x} : {self.meta[x]}' for x in self.meta])}
        """
