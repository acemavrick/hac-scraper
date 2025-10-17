import asyncio
import gc
import traceback

from playwright.async_api import async_playwright, Page, BrowserContext

from hac.parser import *
from hac.ux import TaskStatus, OrderStatus, Task, Order

# for the logger
MODULE_META = ["scraper", "purple"]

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


class Scraper:
    """The main scraper class. This class is solely responsible for scraping the HAC website for data, and will
    write the data to memory."""

    def __init__(self, order: Order, start_at_once: bool = True):
        """Initializes a scraper with a given order."""
        self.default_timeout = 10 * 1000
        self.meta = MODULE_META
        self.meta[0] = f"scraper:{order.uname}"
        self.route_filter = lambda route: \
            route.abort() if route.request.resource_type in ["image", "stylesheet", "font", "media", "manifest",
                                                             "other"] \
                else route.continue_()

        self.order = order
        self.order.meta["reception_time"] = timestamp()
        self.order.set_status(OrderStatus.RECEIVED)

        # Dictionary to track task completion status
        self.task_status: Dict[str, bool] = {task.name: False for task in self.order.tasks}

        # Tracking potential scraper errors
        self.general_error: Optional[str] = None

        # List of async tasks
        self.async_tasks: List[asyncio.Task] = []

        self.context: Optional[BrowserContext] = None
        if start_at_once:
            self.start()

    def start(self) -> None:
        """Starts the scraping process."""
        log_info(self.meta, "Starting scraping process.")
        self.order.set_status(OrderStatus.PROCESSING)
        try:
            asyncio.run(self.scrape())
        except Exception as e:
            error_msg = f"Scraping process failed with error: {str(e)}\n{traceback.format_exc()}"
            log_error(self.meta, error_msg)
            self.order.set_error(error_msg)

        # Update order status from tasks
        self.order.update_status_from_tasks()

        # Add the completion timestamp
        self.order.timestamps.mark(self.order.status.value)

        # Add comprehensive final status
        if all(task.is_successful() for task in self.order.tasks):
            log_good(self.meta, "All tasks completed successfully.")
        else:
            completed_tasks = [task.name for task in self.order.tasks if task.is_successful()]
            failed_tasks = [task.name for task in self.order.tasks if not task.is_successful() and task.is_complete()]
            pending_tasks = [task.name for task in self.order.tasks if not task.is_complete()]

            completion_pct = self.order.get_completion_percentage()

            log_warning(self.meta, f"Order completed with {completion_pct:.1f}% success rate. "
                                   f"Completed: {', '.join(completed_tasks) if completed_tasks else 'None'}. "
                                   f"Failed: {', '.join(failed_tasks) if failed_tasks else 'None'}. "
                                   f"Pending: {', '.join(pending_tasks) if pending_tasks else 'None'}.")

    async def get_new_page(self) -> Page:
        """Creates a new page in the browser context, with a route filter.
        :return: the new page"""
        if not self.context:
            raise ValueError("Browser context is not initialized")

        page = await self.context.new_page()
        await page.route("**/*", self.route_filter)
        return page

    async def scrape(self) -> None:
        """Main scraping process"""
        start_time = time.time()
        self.order.timestamps.mark("scrape_start")

        async with async_playwright() as pw:
            browser_launch_start = time.time()
            self.order.timestamps.mark("browser_launch_start")

            browser = await pw.chromium.launch(
                headless=True,
                args=[
                    # Performance optimizations
                    '--disable-gpu',
                    '--disable-dev-shm-usage',
                    '--disable-accelerated-2d-canvas',
                    '--no-first-run',
                    '--disable-extensions',

                    # Memory optimization
                    '--js-flags=--max-old-space-size=512',  # Limit JS memory
                    '--disable-speech-api',
                    '--disable-hang-monitor',

                    # Rendering optimizations
                    '--disable-threaded-animation',
                    '--disable-threaded-scrolling',
                    '--disable-composited-antialiasing',
                    '--disable-smooth-scrolling',

                    # Network optimizations
                    '--disable-background-networking',
                    '--disable-sync',
                    '--disable-component-update',
                    '--disable-default-apps',

                    # Feature disabling
                    '--disable-notifications',
                    '--disable-infobars',

                    # Performance boosts
                    '--enable-fast-unload',
                    '--disable-logging',
                    '--no-default-browser-check',
                    '--no-pings',
                ]
            )

            browser_launch_time = time.time() - browser_launch_start
            self.order.timestamps.mark("browser_launched")
            log_info(self.meta, f"Browser launched in {browser_launch_time:.2f} seconds")

            # Create browser context with optimized settings
            self.context = await browser.new_context(
                viewport={"width": 800, "height": 600},  # Smaller viewport
                reduced_motion="reduce",  # Reduce animations
                service_workers="block",  # If you don't need them
                bypass_csp=False,  # Keep security policies active
                java_script_enabled=True  # Keep JS enabled for functionality
            )
            self.context.set_default_timeout(self.default_timeout)
            self.order.timestamps.mark("context_created")

            try:
                # Try to authenticate
                login_success = await self.logon()

                if login_success:
                    log_good(self.meta, "Successfully authenticated.")

                    # Initialize and set up tasks
                    setup_start = time.time()
                    self.order.timestamps.mark("setup_tasks_start")
                    await self.setup_tasks()
                    setup_time = time.time() - setup_start
                    self.order.timestamps.mark("setup_tasks_complete")
                    log_info(self.meta, f"Tasks setup completed in {setup_time:.2f} seconds")

                    # Execute all tasks in parallel
                    if self.async_tasks:
                        tasks_start = time.time()
                        self.order.timestamps.mark("tasks_execution_start")
                        await asyncio.gather(*self.async_tasks)
                        tasks_time = time.time() - tasks_start
                        self.order.timestamps.mark("tasks_execution_complete")
                        log_info(self.meta, f"All tasks executed in {tasks_time:.2f} seconds")
                else:
                    error_msg = "Authentication failed. Cannot proceed with tasks."
                    log_error(self.meta, error_msg)
                    self.order.set_error(error_msg)
                    self.order.set_status(OrderStatus.FAILED_AUTH)
            except Exception as e:
                error_msg = f"Error during scraping: {str(e)}\n{traceback.format_exc()}"
                log_error(self.meta, error_msg)
                self.general_error = error_msg
                self.order.set_error(error_msg)
                self.order.set_status(OrderStatus.FAILED)
            finally:
                # Clean up resources
                cleanup_start = time.time()
                self.order.timestamps.mark("cleanup_start")

                if self.context:
                    await self.context.close()
                await browser.close()
                gc.collect()

                cleanup_time = time.time() - cleanup_start
                self.order.timestamps.mark("cleanup_complete")
                log_info(self.meta, f"Resources cleaned up in {cleanup_time:.2f} seconds")

        # Record final execution time
        elapsed = time.time() - start_time
        log_info(self.meta, f"Scraping process completed in {elapsed:.2f} seconds.")

        # Update order metadata with timing information
        self.order.meta["completion_time"] = timestamp()
        self.order.meta["execution_time_seconds"] = elapsed
        self.order.timestamps.mark("scrape_complete")

    async def setup_tasks(self) -> None:
        """Sets up all tasks for execution"""
        self.order.set_status(OrderStatus.SCRAPING)

        for task in self.order.tasks:
            if task.name in DEF_URLS.keys():
                task.set_url(DEF_URLS[task.name])
                task.set_status(TaskStatus.ACCEPTED)

                # Create appropriate async task based on task type
                task_coroutine = None
                if task.name == "transcript":
                    task_coroutine = self.get_transcript(task)
                elif task.name == "schedule":
                    task_coroutine = self.get_schedule(task)
                elif task.name == "attendance":
                    task_coroutine = self.get_attendance(task)
                elif task.name == "assignments":
                    task_coroutine = self.get_assignments(task)

                if task_coroutine:
                    self.async_tasks.append(asyncio.create_task(task_coroutine))
                    log_good(self.meta, f"Scheduled task `{task.name}` with URL '{task.url}'.")
                else:
                    error_msg = f"Failed to create coroutine for task `{task.name}`."
                    log_error(self.meta, error_msg)
                    task.set_error(error_msg)
                    task.set_status(TaskStatus.REJECTED)
            else:
                error_msg = f"Could not find URL for task `{task.name}`- task rejected."
                log_warning(self.meta, error_msg)
                task.set_error(error_msg)
                task.set_status(TaskStatus.REJECTED)

    async def logon(self) -> bool:
        """Logs onto the HAC website.
        :return: True if the login was successful, False otherwise."""
        log_info(self.meta, "Starting authentication process")
        self.order.set_status(OrderStatus.AUTHENTICATING)

        page = None
        try:
            page = await self.get_new_page()
            self.order.timestamps.mark("login_page_opened")

            # Navigate to login page
            await page.goto(DEF_URLS["login"])
            self.order.timestamps.mark("login_page_loaded")

            # Fill in credentials
            await page.fill("input[name='LogOnDetails.UserName']", self.order.get_uname())
            await page.fill("input[name='LogOnDetails.Password']", self.order.get_pwd())

            # Submit login form
            await page.click("button:has-text('Sign In')")
            self.order.timestamps.mark("login_form_submitted")

            # Check if redirected (successful login)
            current_url = page.url
            if current_url == DEF_URLS["login"]:
                error_msg = "Login failed. Credentials may be incorrect or the HAC system is unavailable."
                log_fatal(self.meta, error_msg)
                self.order.set_error(error_msg)
                self.order.set_status(OrderStatus.FAILED_AUTH)
                return False

            # Successfully authenticated
            self.order.set_status(OrderStatus.AUTHENTICATED)
            self.order.timestamps.mark("authenticated")
            return True

        except Exception as e:
            error_msg = f"Failed to log in: {str(e)}\n{traceback.format_exc()}"
            log_error(self.meta, error_msg)
            self.order.set_error(error_msg)
            self.order.set_status(OrderStatus.FAILED_AUTH)
            return False
        finally:
            if page:
                await page.close()

    async def get_transcript(self, task: Task) -> None:
        """Scrapes the transcript from the HAC website."""
        log_info(self.meta, f"Starting transcript scraping for {task.id}")
        task.set_status(TaskStatus.SCRAPING)
        task.timestamps.mark("scraping_start")

        try:
            # Get HTML content
            html = await self.get_html_from_url(task.url)
            task.set_scraper_out(html)
            task.set_status(TaskStatus.DOWNLOADED)
            task.timestamps.mark("downloaded")

            # Parse HTML content
            await parse_transcript(task)
            log_good(self.meta, f"Transcript for {task.id} scraped and parsed successfully.")
        except Exception as e:
            error_msg = f"Failed to scrape transcript for {task.id}: {str(e)}\n{traceback.format_exc()}"
            log_error(self.meta, error_msg)
            task.set_error(error_msg, error_type="scraping")
        finally:
            task.timestamps.mark("scraping_end")
            self.task_status[task.name] = task.is_complete()
            # Update order status to reflect current task states
            self.order.update_status_from_tasks()

    async def get_schedule(self, task: Task) -> None:
        """Scrapes the schedule from the HAC website."""
        log_info(self.meta, f"Starting schedule scraping for {task.id}")
        task.set_status(TaskStatus.SCRAPING)
        task.timestamps.mark("scraping_start")

        try:
            # Get HTML content
            html = await self.get_html_from_url(task.url)
            task.set_scraper_out(html)
            task.set_status(TaskStatus.DOWNLOADED)
            task.timestamps.mark("downloaded")

            # Parse HTML content
            await parse_schedule(task)
            log_good(self.meta, f"Schedule for {task.id} scraped and parsed successfully.")
        except Exception as e:
            error_msg = f"Failed to scrape schedule for {task.id}: {str(e)}\n{traceback.format_exc()}"
            log_error(self.meta, error_msg)
            task.set_error(error_msg, error_type="scraping")
        finally:
            task.timestamps.mark("scraping_end")
            self.task_status[task.name] = task.is_complete()
            # Update order status to reflect current task states
            self.order.update_status_from_tasks()

    async def get_assignments(self, task: Task) -> None:
        """Scrapes the assignments from the HAC website."""
        log_info(self.meta, f"Starting assignments scraping for {task.id}")
        task.set_status(TaskStatus.SCRAPING)
        task.timestamps.mark("scraping_start")

        page = None
        try:
            content = {}
            page = await self.get_new_page()
            await page.goto(task.url)
            await page.wait_for_load_state("domcontentloaded")

            for i in [6, 7, 8, 9]:
                try:
                    log_info(self.meta, f"Scraping assignment run {i}.")
                    await page.locator("#combobox_plnMain_ddlReportCardRuns").get_by_role("button",
                                                                                          name="Show All Items").click()
                    await page.locator(f"#ui-id-{i}").click()
                    await page.get_by_role("button", name="Refresh View").click()
                    await page.get_by_role("button", name="Full View").click()
                    title = await page.locator(
                        "#combobox_plnMain_ddlReportCardRuns > input.sg-combobox-input.ui-autocomplete-input").get_attribute(
                        "title")
                    content[title] = await self.get_html_from_page(page, False)
                    log_good(self.meta, f"Assignment run {i} scraped successfully.")
                except Exception as e:
                    log_warning(self.meta, f"Error scraping assignment run {i}: {str(e)}. Continuing with other runs.")

            if content:  # Only proceed if we have at least some content
                task.set_scraper_out(content)
                task.set_status(TaskStatus.DOWNLOADED)
                task.timestamps.mark("downloaded")

                # Parse content
                await parse_assignments(task)
                log_good(self.meta, f"Assignments for {task.id} scraped and parsed successfully.")
            else:
                error_msg = "No assignment data was successfully scraped."
                log_error(self.meta, error_msg)
                task.set_error(error_msg)
                task.set_status(TaskStatus.SCRAPING_FAILED)

        except Exception as e:
            error_msg = f"Failed to scrape assignments for {task.id}: {str(e)}\n{traceback.format_exc()}"
            log_error(self.meta, error_msg)
            task.set_error(error_msg)
            task.set_status(TaskStatus.SCRAPING_FAILED)
        finally:
            if page:
                await page.close()
            task.timestamps.mark("scraping_end")
            self.task_status[task.name] = task.is_complete()
            # Update order status to reflect current task states
            self.order.update_status_from_tasks()

    async def get_attendance(self, task: Task) -> None:
        """Scrapes the attendance from the HAC website."""
        log_info(self.meta, f"Starting attendance scraping for {task.id}")
        task.set_status(TaskStatus.SCRAPING)
        task.timestamps.mark("scraping_start")

        pageLeft = None
        pageRight = None
        try:
            content = {}

            # Create a helper function to explore months
            async def explore_and_save(selector: str, page: Page, initial: bool = False) -> None:
                months_explored = 0
                while True:
                    await page.wait_for_load_state("domcontentloaded")
                    if not initial:
                        try:
                            month_element = await page.query_selector('td[align="center"][style*="width:70%"]')
                            if month_element:
                                month = await month_element.inner_text()
                                log_info(self.meta, f"Saving attendance for month {month}")
                                html = await self.get_html_from_page(page, False)
                                content[month] = html
                                months_explored += 1
                                log_good(self.meta, f"Saved attendance for month {month}")
                        except Exception as e:
                            log_warning(self.meta, f"Error saving month: {str(e)}. Continuing...")

                    initial = False
                    try:
                        button = await page.wait_for_selector(selector, timeout=900)
                        if not button:
                            break
                        await button.click()
                    except Exception as e:
                        if "Timeout" in str(e):
                            log_info(self.meta, "No more months to explore.")
                        else:
                            log_warning(self.meta, f"Error navigating to next/previous month: {str(e)}")
                        break

                return months_explored

            # Create and navigate pages for exploring attendance
            pageLeft = await self.get_new_page()
            pageRight = await self.get_new_page()

            await pageLeft.goto(task.url)
            await pageRight.goto(task.url)

            # Explore months in both directions
            exploration_tasks = [
                explore_and_save('a[title="Go to the next month"]', pageRight, False),
                explore_and_save('a[title="Go to the previous month"]', pageLeft, True)
            ]

            months_explored = sum(await asyncio.gather(*exploration_tasks))

            if months_explored > 0:
                task.set_status(TaskStatus.DOWNLOADED)
                task.set_scraper_out(content)
                task.timestamps.mark("downloaded")

                # Parse attendance data
                await parse_attendance(task)
                log_good(self.meta,
                         f"Attendance for {task.id} scraped ({months_explored} months) and parsed successfully.")
            else:
                error_msg = "No attendance data could be scraped."
                log_error(self.meta, error_msg)
                task.set_error(error_msg)
                task.set_status(TaskStatus.SCRAPING_FAILED)

        except Exception as e:
            error_msg = f"Failed to scrape attendance for {task.id}: {str(e)}\n{traceback.format_exc()}"
            log_error(self.meta, error_msg)
            task.set_error(error_msg)
            task.set_status(TaskStatus.SCRAPING_FAILED)
        finally:
            if pageLeft:
                await pageLeft.close()
            if pageRight:
                await pageRight.close()
            task.timestamps.mark("scraping_end")
            self.task_status[task.name] = task.is_complete()
            # Update order status to reflect current task states
            self.order.update_status_from_tasks()

    async def get_html_from_url(self, url: str, close: bool = True) -> str:
        """Retrieves the HTML from the given URL.
        :param url: the URL to retrieve the HTML from
        :param close: whether to close the page after the HTML is retrieved
        :return: the HTML"""
        log_info(self.meta, f"Getting HTML from URL '{url}'.")
        page = await self.get_new_page()
        try:
            await page.goto(url)
            await page.wait_for_load_state("domcontentloaded")
            return await self.get_html_from_page(page, close)
        except Exception as e:
            log_error(self.meta, f"Error retrieving HTML from URL '{url}': {str(e)}")
            if close:
                await page.close()
            raise

    async def get_html_from_page(self, page: Page, close: bool = True) -> str:
        """Retrieves the HTML from the given page.
        :param page: the page to retrieve the HTML from
        :param close: whether to close the page after the HTML is retrieved
        :return: the HTML"""
        try:
            html = await page.content()
            if close:
                await page.close()
            return html
        except Exception as e:
            log_error(self.meta, f"Error retrieving HTML from page: {str(e)}")
            if close:
                await page.close()
            raise
