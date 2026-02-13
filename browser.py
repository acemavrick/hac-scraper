from playwright.async_api import async_playwright, Browser, BrowserContext, Playwright
import config
import log

_pw: Playwright | None = None
_browser: Browser | None = None

# chromium flags ported from old scraper — performance + low memory
_LAUNCH_ARGS = [
    "--disable-gpu",
    "--disable-dev-shm-usage",
    "--disable-accelerated-2d-canvas",
    "--no-first-run",
    "--disable-extensions",
    "--js-flags=--max-old-space-size=512",
    "--disable-speech-api",
    "--disable-hang-monitor",
    "--disable-threaded-animation",
    "--disable-threaded-scrolling",
    "--disable-composited-antialiasing",
    "--disable-smooth-scrolling",
    "--disable-background-networking",
    "--disable-sync",
    "--disable-component-update",
    "--disable-default-apps",
    "--disable-notifications",
    "--disable-infobars",
    "--enable-fast-unload",
    "--disable-logging",
    "--no-default-browser-check",
    "--no-pings",
]

# resource types we don't need — applied at context level
_BLOCKED_RESOURCES = {"image", "stylesheet", "font", "media", "manifest", "other"}


async def startup():
    """launch a single persistent chromium instance — call once on app start"""
    global _pw, _browser
    log.info("browser", "launching chromium...")
    _pw = await async_playwright().start()
    _browser = await _pw.chromium.launch(
        headless=config.BROWSER_HEADLESS,
        args=_LAUNCH_ARGS,
    )
    log.good("browser", "chromium ready")


async def shutdown():
    """tear down browser — call on app shutdown"""
    global _pw, _browser
    if _browser:
        await _browser.close()
        _browser = None
    if _pw:
        await _pw.stop()
        _pw = None
    log.info("browser", "chromium closed")


async def new_context() -> BrowserContext:
    """create an isolated browser context (~50ms, shared browser)"""
    if not _browser:
        raise RuntimeError("browser not started — call startup() first")

    ctx = await _browser.new_context(
        viewport={"width": 800, "height": 600},
        reduced_motion="reduce",
        service_workers="block",
        java_script_enabled=True,
    )
    ctx.set_default_timeout(10_000)

    # block heavy resources at the context level
    async def _route_filter(route):
        if route.request.resource_type in _BLOCKED_RESOURCES:
            await route.abort()
        else:
            await route.continue_()

    await ctx.route("**/*", _route_filter)
    return ctx
