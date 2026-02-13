import asyncio
import traceback

import orjson
from pathlib import Path
from playwright.async_api import BrowserContext, Page

import browser
import config
import log
import parser
from enums import OrderStatus, SubTaskStatus
from scraping import SubTaskType, ScrapeConfig

# concurrency gate — prevents resource exhaustion
_semaphore = asyncio.Semaphore(config.MAX_CONCURRENT_SCRAPES)


async def run_scraping(order, scrape_config: ScrapeConfig):
    """
    main entry point: acquires a semaphore slot, gets a browser context,
    logs in, runs subtasks in parallel, writes output.
    `order` is an OrderTask instance — we update its status in real time.
    """
    src = f"scraper:{scrape_config.username}"
    order.set_status(OrderStatus.QUEUED)
    log.info(src, f"[{order.uid[:8]}] queued ({_semaphore._value} slots free)")

    async with _semaphore:
        ctx: BrowserContext | None = None
        try:
            ctx = await browser.new_context()
            log.info(src, f"[{order.uid[:8]}] context acquired, logging in...")

            # ── authenticate ────────────────────────────────
            order.set_status(OrderStatus.AUTHENTICATING)
            login_ok = await _login(ctx, scrape_config, src)

            if not login_ok:
                order.set_error("authentication failed", OrderStatus.FAILED_AUTH)
                log.error(src, f"[{order.uid[:8]}] auth failed")
                return

            order.set_status(OrderStatus.AUTHENTICATED)
            log.good(src, f"[{order.uid[:8]}] authenticated")

            # ── run subtasks in parallel ────────────────────
            order.set_status(OrderStatus.SCRAPING)
            results = await _run_subtasks(ctx, order, scrape_config, src)

            # ── compile output ──────────────────────────────
            output = {
                "username": scrape_config.username,
                "status": "ok",
                "tasks": results,
            }
            out_path = Path(scrape_config.temp_dir) / "output.json"
            out_path.write_bytes(orjson.dumps(output))
            log.good(src, f"[{order.uid[:8]}] output written")

        except Exception as e:
            log.error(src, f"[{order.uid[:8]}] fatal: {e}\n{traceback.format_exc()}")
            order.set_error(str(e))
        finally:
            if ctx:
                await ctx.close()


# ── login ───────────────────────────────────────────────────────

async def _login(ctx: BrowserContext, cfg: ScrapeConfig, src: str) -> bool:
    """fill creds, submit, check if we actually got in"""
    page: Page | None = None
    try:
        page = await ctx.new_page()
        login_url = cfg.urls["login"]
        await page.goto(login_url)

        await page.fill("input[name='LogOnDetails.UserName']", cfg.username)
        await page.fill("input[name='LogOnDetails.Password']", cfg.password)
        await page.click("button:has-text('Sign In')")

        # if we're still on the login page, creds were wrong
        await asyncio.sleep(0.3)  # brief settle
        if page.url == login_url or "LogOn" in page.url:
            return False
        return True
    except Exception as e:
        log.error(src, f"login exception: {e}")
        return False
    finally:
        if page:
            await page.close()


# ── subtask dispatch ────────────────────────────────────────────

async def _run_subtasks(ctx: BrowserContext, order, cfg: ScrapeConfig, src: str) -> dict:
    """run all requested subtasks in parallel, updating order.subtasks along the way"""

    async def _wrap(task_type: SubTaskType):
        name = task_type.value
        sub = order.subtasks[name]
        sub.set_status(SubTaskStatus.ACCEPTED)
        try:
            result = await _dispatch(ctx, task_type, cfg, src)
            sub.set_status(SubTaskStatus.COMPLETE)
            return name, result
        except Exception as e:
            log.error(src, f"[{order.uid[:8]}] subtask '{name}' failed: {e}")
            sub.set_error(str(e), SubTaskStatus.FAILED)
            return name, None

    tasks = [_wrap(t) for t in cfg.tasks]
    pairs = await asyncio.gather(*tasks)
    return {name: data for name, data in pairs}


async def _dispatch(ctx: BrowserContext, task_type: SubTaskType, cfg: ScrapeConfig, src: str):
    """route to the right scraper function"""
    match task_type:
        case SubTaskType.TRANSCRIPT:
            return await _scrape_transcript(ctx, cfg, src)
        case SubTaskType.SCHEDULE:
            return await _scrape_schedule(ctx, cfg, src)
        case SubTaskType.ASSIGNMENTS:
            return await _scrape_assignments(ctx, cfg, src)
        case SubTaskType.ATTENDANCE:
            return await _scrape_attendance(ctx, cfg, src)


# ── individual scrapers ─────────────────────────────────────────

async def _scrape_transcript(ctx: BrowserContext, cfg: ScrapeConfig, src: str) -> dict:
    page = await ctx.new_page()
    try:
        log.info(src, "scraping transcript...")
        await page.goto(cfg.urls["transcript"])
        await page.wait_for_load_state("domcontentloaded")
        html = await page.content()
        log.info(src, "parsing transcript...")
        return parser.parse_transcript(html)
    finally:
        await page.close()


async def _scrape_schedule(ctx: BrowserContext, cfg: ScrapeConfig, src: str) -> dict:
    page = await ctx.new_page()
    try:
        log.info(src, "scraping schedule...")
        await page.goto(cfg.urls["schedule"])
        await page.wait_for_load_state("domcontentloaded")
        html = await page.content()
        log.info(src, "parsing schedule...")
        return parser.parse_schedule(html)
    finally:
        await page.close()


async def _scrape_assignments(ctx: BrowserContext, cfg: ScrapeConfig, src: str) -> dict:
    """
    assignments require clicking through grading period dropdowns.
    each "run" (e.g. 6-week period) is a separate page state.
    """
    page = await ctx.new_page()
    try:
        log.info(src, "scraping assignments...")
        await page.goto(cfg.urls["assignments"])
        await page.wait_for_load_state("domcontentloaded")

        runs = {}
        # HAC uses ui-id-6 through ui-id-9 for the four grading runs
        for i in [6, 7, 8, 9]:
            try:
                await page.locator(
                    "#combobox_plnMain_ddlReportCardRuns"
                ).get_by_role("button", name="Show All Items").click()
                await page.locator(f"#ui-id-{i}").click()
                await page.get_by_role("button", name="Refresh View").click()
                await page.get_by_role("button", name="Full View").click()

                title = await page.locator(
                    "#combobox_plnMain_ddlReportCardRuns > input.sg-combobox-input.ui-autocomplete-input"
                ).get_attribute("title")
                runs[title] = await page.content()
                log.info(src, f"  run {i} ({title}) scraped")
            except Exception as e:
                # some runs may not exist — that's fine
                log.warn(src, f"  run {i} skipped: {e}")

        if not runs:
            raise RuntimeError("no assignment runs scraped")

        log.info(src, "parsing assignments...")
        return parser.parse_assignments(runs)
    finally:
        await page.close()


async def _scrape_attendance(ctx: BrowserContext, cfg: ScrapeConfig, src: str) -> dict:
    """
    dual-page attendance: one page goes forward, one backward.
    this halves the time needed to scrape all months.
    """
    log.info(src, "scraping attendance (dual-page)...")
    page_fwd = await ctx.new_page()
    page_bwd = await ctx.new_page()

    try:
        await page_fwd.goto(cfg.urls["attendance"])
        await page_bwd.goto(cfg.urls["attendance"])

        months: dict[str, str] = {}

        async def _explore(page: Page, selector: str, skip_first: bool):
            """navigate through months in one direction, collecting html"""
            count = 0
            first = True
            while True:
                await page.wait_for_load_state("domcontentloaded")
                if not (first and skip_first):
                    try:
                        el = await page.query_selector('td[align="center"][style*="width:70%"]')
                        if el:
                            label = await el.inner_text()
                            if label not in months:
                                months[label] = await page.content()
                                count += 1
                    except Exception:
                        pass
                first = False
                try:
                    btn = await page.wait_for_selector(selector, timeout=900)
                    if not btn:
                        break
                    await btn.click()
                except Exception:
                    break  # no more months
            return count

        fwd_task = _explore(page_fwd, 'a[title="Go to the next month"]', False)
        bwd_task = _explore(page_bwd, 'a[title="Go to the previous month"]', True)
        fwd_n, bwd_n = await asyncio.gather(fwd_task, bwd_task)

        total = fwd_n + bwd_n
        log.info(src, f"  scraped {total} months ({fwd_n} fwd, {bwd_n} bwd)")

        if not months:
            raise RuntimeError("no attendance months scraped")

        log.info(src, "parsing attendance...")
        return parser.parse_attendance(months)
    finally:
        await page_fwd.close()
        await page_bwd.close()
