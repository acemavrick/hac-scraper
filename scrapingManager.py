from __future__ import annotations

import asyncio
import traceback
from typing import TYPE_CHECKING, Callable

import orjson
from pathlib import Path
from playwright.async_api import BrowserContext, Page

import browser
import config
import log
import parser
from enums import OrderStatus, SubTaskStatus
from scraping import SubTaskType, ScrapeConfig

if TYPE_CHECKING:
    from classes import OrderTask, SubTaskInfo

# concurrency gate — prevents resource exhaustion
_semaphore = asyncio.Semaphore(config.MAX_CONCURRENT_SCRAPES)

# ── HAC selectors (centralized so a HAC UI change is a one-line fix) ──

SEL_LOGIN_USER = "input[name='LogOnDetails.UserName']"
SEL_LOGIN_PASS = "input[name='LogOnDetails.Password']"
SEL_LOGIN_BTN = "button:has-text('Sign In')"

SEL_ASSIGN_DROPDOWN = "#combobox_plnMain_ddlReportCardRuns"
SEL_ASSIGN_INPUT = (
    "#combobox_plnMain_ddlReportCardRuns > input.sg-combobox-input.ui-autocomplete-input"
)

SEL_ATT_MONTH_LABEL = 'td[align="center"][style*="width:70%"]'
SEL_ATT_NEXT = 'a[title="Go to the next month"]'
SEL_ATT_PREV = 'a[title="Go to the previous month"]'


async def run_scraping(order: OrderTask, scrape_config: ScrapeConfig) -> None:
    """
    main entry point: acquires a semaphore slot, gets a browser context,
    logs in, runs subtasks in parallel, writes output.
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

        await page.fill(SEL_LOGIN_USER, cfg.username)
        await page.fill(SEL_LOGIN_PASS, cfg.password)
        await page.click(SEL_LOGIN_BTN)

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

async def _run_subtasks(
    ctx: BrowserContext, order: OrderTask, cfg: ScrapeConfig, src: str,
) -> dict:
    """run all requested subtasks in parallel, updating order.subtasks along the way"""

    async def _wrap(task_type: SubTaskType) -> tuple[str, dict | None]:
        name = task_type.value
        sub = order.subtasks[name]
        sub.set_status(SubTaskStatus.ACCEPTED)
        try:
            result = await _dispatch(ctx, task_type, cfg, src, sub)
            sub.set_status(SubTaskStatus.COMPLETE)
            return name, result
        except Exception as e:
            log.error(src, f"[{order.uid[:8]}] subtask '{name}' failed: {e}")
            # if already in a more specific failed state, keep it
            if not SubTaskStatus.is_terminal(sub.status):
                sub.set_error(str(e), SubTaskStatus.FAILED)
            return name, None

    tasks = [_wrap(t) for t in cfg.tasks]
    pairs = await asyncio.gather(*tasks)
    return {name: data for name, data in pairs}


async def _dispatch(
    ctx: BrowserContext, task_type: SubTaskType, cfg: ScrapeConfig, src: str,
    sub: SubTaskInfo,
) -> dict:
    """route to the right scraper function"""
    match task_type:
        case SubTaskType.TRANSCRIPT:
            return await _scrape_simple(ctx, cfg.urls["transcript"], parser.parse_transcript, src, sub)
        case SubTaskType.SCHEDULE:
            return await _scrape_simple(ctx, cfg.urls["schedule"], parser.parse_schedule, src, sub)
        case SubTaskType.ASSIGNMENTS:
            return await _scrape_assignments(ctx, cfg, src, sub)
        case SubTaskType.ATTENDANCE:
            return await _scrape_attendance(ctx, cfg, src, sub)


# ── shared simple scraper (transcript + schedule are identical flow) ──

async def _scrape_simple(
    ctx: BrowserContext, url: str, parse_fn: Callable[[str], dict], src: str,
    sub: SubTaskInfo,
) -> dict:
    """fetch a single page + parse it — works for any scraper with a 1:1 url-to-parser mapping"""
    page = await ctx.new_page()
    try:
        sub.set_status(SubTaskStatus.SCRAPING)
        log.info(src, f"scraping {url.split('/')[-1]}...")
        await page.goto(url)
        await page.wait_for_load_state("domcontentloaded")

        sub.set_status(SubTaskStatus.DOWNLOADED)
        html = await page.content()

        sub.set_status(SubTaskStatus.PARSING)
        log.info(src, f"parsing {url.split('/')[-1]}...")
        try:
            return parse_fn(html)
        except Exception as e:
            sub.set_error(str(e), SubTaskStatus.PARSING_FAILED)
            raise
    except Exception as e:
        # only reclassify if we haven't already set a more specific error
        if not SubTaskStatus.is_terminal(sub.status):
            sub.set_error(str(e), SubTaskStatus.SCRAPING_FAILED)
        raise
    finally:
        await page.close()


# ── assignments (multi-dropdown, genuinely different flow) ─────

async def _scrape_assignments(
    ctx: BrowserContext, cfg: ScrapeConfig, src: str, sub: SubTaskInfo,
) -> dict:
    """
    assignments require clicking through grading period dropdowns.
    each "run" (e.g. 6-week period) is a separate page state.
    """
    page = await ctx.new_page()
    try:
        sub.set_status(SubTaskStatus.SCRAPING)
        log.info(src, "scraping assignments...")
        await page.goto(cfg.urls["assignments"])
        await page.wait_for_load_state("domcontentloaded")

        runs = {}
        # HAC uses ui-id-6 through ui-id-9 for the four grading runs
        for i in [6, 7, 8, 9]:
            try:
                await page.locator(SEL_ASSIGN_DROPDOWN).get_by_role(
                    "button", name="Show All Items",
                ).click()
                await page.locator(f"#ui-id-{i}").click()
                await page.get_by_role("button", name="Refresh View").click()
                await page.get_by_role("button", name="Full View").click()

                title = await page.locator(SEL_ASSIGN_INPUT).get_attribute("title")
                runs[title] = await page.content()
                log.info(src, f"  run {i} ({title}) scraped")
            except Exception as e:
                # some runs may not exist — that's fine
                log.warn(src, f"  run {i} skipped: {e}")

        if not runs:
            raise RuntimeError("no assignment runs scraped")

        sub.set_status(SubTaskStatus.DOWNLOADED)
        sub.set_status(SubTaskStatus.PARSING)
        log.info(src, "parsing assignments...")
        try:
            return parser.parse_assignments(runs)
        except Exception as e:
            sub.set_error(str(e), SubTaskStatus.PARSING_FAILED)
            raise
    except Exception as e:
        if not SubTaskStatus.is_terminal(sub.status):
            sub.set_error(str(e), SubTaskStatus.SCRAPING_FAILED)
        raise
    finally:
        await page.close()


# ── attendance (dual-page navigation) ──────────────────────────

async def _scrape_attendance(
    ctx: BrowserContext, cfg: ScrapeConfig, src: str, sub: SubTaskInfo,
) -> dict:
    """
    dual-page attendance: one page goes forward, one backward.
    this halves the time needed to scrape all months.
    """
    sub.set_status(SubTaskStatus.SCRAPING)
    log.info(src, "scraping attendance (dual-page)...")
    page_fwd = await ctx.new_page()
    page_bwd = await ctx.new_page()

    try:
        await page_fwd.goto(cfg.urls["attendance"])
        await page_bwd.goto(cfg.urls["attendance"])

        months: dict[str, str] = {}

        async def _explore(page: Page, selector: str, skip_first: bool) -> int:
            """navigate through months in one direction, collecting html"""
            count = 0
            first = True
            label = ""
            while True:
                await page.wait_for_load_state("networkidle")

                # always read the label so we can detect page changes after clicking
                try:
                    el = await page.query_selector(SEL_ATT_MONTH_LABEL)
                    if el:
                        label = await el.inner_text()
                except Exception:
                    pass

                # save html unless this is the first iteration and we're skipping it
                if not (first and skip_first) and label:
                    try:
                        months[label] = await page.content()
                        count += 1
                    except Exception as e:
                        log.warn(src, f"failed to read page content: {e}")

                first = False

                # click next/prev and wait for the month label to actually change
                try:
                    btn = await page.wait_for_selector(selector, timeout=5000)
                    if not btn:
                        break
                    await btn.click()
                    await page.wait_for_function(
                        f"""() => {{
                            const el = document.querySelector('td[align="center"][style*="width:70%"]');
                            return el && el.innerText.trim() !== `{label}`;
                        }}""",
                        timeout=5000,
                    )
                except Exception:
                    break  # no more months or postback never completed
            return count

        fwd_task = _explore(page_fwd, SEL_ATT_NEXT, False)
        bwd_task = _explore(page_bwd, SEL_ATT_PREV, True)
        fwd_n, bwd_n = await asyncio.gather(fwd_task, bwd_task)

        total = fwd_n + bwd_n
        log.info(src, f"  scraped {total} months ({fwd_n} fwd, {bwd_n} bwd)")

        if not months:
            raise RuntimeError("no attendance months scraped")

        sub.set_status(SubTaskStatus.DOWNLOADED)
        sub.set_status(SubTaskStatus.PARSING)
        log.info(src, "parsing attendance...")
        try:
            return parser.parse_attendance(months)
        except Exception as e:
            sub.set_error(str(e), SubTaskStatus.PARSING_FAILED)
            raise
    except Exception as e:
        if not SubTaskStatus.is_terminal(sub.status):
            sub.set_error(str(e), SubTaskStatus.SCRAPING_FAILED)
        raise
    finally:
        await page_fwd.close()
        await page_bwd.close()
