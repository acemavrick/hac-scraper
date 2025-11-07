from scrapingUtility import *
from scrapingSchedule import *
from playwright.async_api import async_playwright, BrowserContext, Page
import asyncio
import gc

DEFAULT_TIMEOUT = 10000  # 10 seconds

ROUTE_FILTER = lambda route: \
    route.abort() if route.request.resource_type in ["image", "stylesheet", "font",
                                                    "media", "manifest", "other"] \
        else route.continue_()

async def new_page(context: BrowserContext) -> Page:
    """Creates and returns a new page, with a route filter"""
    if not context:
        raise ValueError("Browser context is not initialized")
    page = await context.new_page()
    await page.route("**/*", ROUTE_FILTER)
    return page

async def authenticate(context: BrowserContext, username: str, password: str) -> bool:
    page = None
    try:
        page = await new_page(context)
        await page.goto(DEF_URLS["login"])

        # fill credentials
        await page.fill("input[name='LogOnDetails.UserName']", username)
        await page.fill("input[name='LogOnDetails.Password']", password)

        # submit form
        await page.click("button:has-text('Sign In')")

        # verify login by checking URL
        current_url = page.url
        if current_url == DEF_URLS["login"]:
            # login failed
            return False
        return True
    except Exception as e:
        print(f"Error during authentication: {e}")
        return False
    finally:
        if page:
            await page.close()

async def setup_tasks(env_data: EnvData) -> list:
    tasks = []
    for task_type in env_data.tasks:
        match task_type:
            case SubTaskType.SCHEDULE:
                # the None doesn't get passed?
                tasks.append(ScheduleSubtask(env_data,new_page))
            case _:
                print(f"Unknown subtask type: {task_type}")
    if len(tasks) == 0:
        return []
    async_tasks: list = []
    for task in tasks:
        async_tasks.append(task.run())
    return async_tasks


async def mainRunner():
    """ 
    Runs the main loop of the scraper.
    """
    # main loop: login, run subtasks, quit

    # read env data from .env file
    # we can do this because the process will be running in its own working directory
    env_data = EnvData.from_env()
    display_env_data = env_data.__dict__.copy()
    display_env_data["password"] = "*****"  # hide password
    print(f"Env data (censored): {display_env_data}")

    #-- part 0: setup
    env_data.context = None
    browser: any = None
    tasks: list[asyncio.Task] = await setup_tasks(env_data)
    if not tasks or len(tasks) == 0:
        print("No tasks to run. Exiting.")
        return
    
    #-- part 1: login
    async with async_playwright() as apw:
        browser = await apw.chromium.launch(headless=True,
            args=[
                '--disable-gpu',
                '--disable-dev-shm-usage',
                '--disable-accelerated-2d-canvas',
                '--no-first-run',
                '--disable extensions',
                
                '--disable-speech-api',
                '--disable-hang-monitor',
                
                '--disable-threaded-animation',
                '--disable-threaded-scrolling',
                '--disable-composited-antialiasing',
                '--disable-smooth-scrolling',
                
                '--disable-background-networking',
                '--disable-default-apps',
                '--disable-sync',
                '--disable-component-update',

                '--disable-notifications',
                '--disable-infobars',
                
                '--enable-fast-unload',
                '--disable-logging',
                '--no-default-browser-check',
                '--no-pings',
            ]
        )
        env_data.context = await browser.new_context(
            viewport={"width": 800, "height": 600},
            reduced_motion="reduce",
        )
        env_data.context.set_default_timeout(DEFAULT_TIMEOUT)
        print("Browser context created.")

        # wrap the entire process in a try/except/finally to ensure we close the browser
        try:
            login_success = await authenticate(env_data.context, env_data.username, env_data.password)
            if not login_success:
                print("Login failed. Please check your credentials.")
                return
            print("Login successful.")

            # to test, just download the main page.
            # page = await new_page(context)
            # await page.goto(DEF_URLS["home"])
            # content = await page.content()
            # with open("main_page.html", "w", encoding="utf-8") as f:
            #     f.write(content)
            # await page.close()

            #-- part 2: run subtasks (in parallel)
            future: asyncio.Future = await asyncio.gather(*tasks, return_exceptions=True)
            if not future or len(future) == 0:
                print("No results from subtasks.")
                return

            # print summary
            print("Future had " + str(len(future)), "task(s)")
            for result in future:
               print(f"Subtask result: {result}")
        except Exception as e:
            print(f"Error during main execution: {e}")
        finally:
            if env_data.context:
                await env_data.context.close()
            if browser:
                await browser.close()
            gc.collect()



if __name__ == "__main__":
    import asyncio
    asyncio.run(mainRunner())