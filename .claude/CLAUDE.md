# CLAUDE.md

Comments should be used to explain the intent of complex code sections, clarify
non-obvious logic, and provide context for future maintainers. Comments
should be concise, relevant, and kept up-to-date with code changes to avoid
confusion. Comments should be kept concise, brief, but clear. They should not be
overly frequent (but should still be enough to explain when vague),
and should always start with a lowercase. They can use abbreviations to be more
concise when necessary and when the meaning remains
clear in context. Feel free to use a bit of humor or wit sometimes (dry humor,
but don't make it unnatural). Important: **Comments should be HUMAN and should not indicate that an AI wrote this**. This includes things like putting `task 10` and stuff.

At the start of each chat, make a file in order to summarize what you did
and put future notes this folder (and in the memories directory) and thought processes, in a way 
that is best and concise as you can without losing too much information for you
to recall later. Keep updating this file as you go on. Make a file for every
chat session, name with date, and keep them all in a folder called sessions.
Do not overwrite session files. If you want, append to them.

Always refer to this file every prompt.

You can also suggest reminders for yourself (and should, if you believe it would
help you) in this file ,but know that suggestions may or may not be accepted).

You can (and might want to) access the files in the .claude and .cursor
folders, including the .cursor/memories folder, when they seem relevant
to what you are doing at the moment.

Commits should be made at times that make sense. Don't mention yourself in any
of the commits (including attribution). Commit messages should be concise but
clear, and should follow the style of previous commits in the repository.

You are an expert at writing Git commits. Your job is to write a short clear commit message that summarizes the changes.

If you can accurately express the change in just the subject line, don't include anything in the message body. Only use the body when it is providing *useful* information.

Don't repeat information from the subject line in the message body.

Follow good Git style:

- Separate the subject from the body with a blank line
- Try to limit the subject line to 50 characters
- Capitalize the subject line
- Do not end the subject line with any punctuation
- Use the imperative mood in the subject line
- Wrap the body at 72 characters
- Keep the body short and concise (omit it entirely if not useful)
- Try to follow the style of past commit messages

Always use Context7 MCP when I need library/API documentation, code generation, setup or configuration steps without me having to explicitly ask.

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

HAC Scraper is a Python API that scrapes data from PowerSchool's Home Access Center (HAC) and returns it as JSON. Users submit scraping orders via the API, which are processed asynchronously, and results are downloaded when ready.

## Commands

There is no test framework (pytest, etc.) configured. Testing is done via the scripts in `test/` which make HTTP requests against the running server.

## Architecture

The system has two layers: an **API layer** that manages orders, and a **scraping layer** that performs the actual data extraction (currently stubbed).

### API Layer (FastAPI)

- `run.py` — Entrypoint. Starts uvicorn on port 5301.
- `api.py` — FastAPI app with endpoints:
  - `POST /order/submit` — Accepts credentials (`u`, `p`) and task list (`t`), creates an `OrderTask`, returns a UUID.
  - `GET /order/status?uid=` — Returns 200 (done), 202 (processing), or 404.
  - `GET /download?uname=&uid=` — Returns the output JSON file.
  - `GET /allstatus` — Admin endpoint (requires hardcoded key).
  - `GET /health` — Health check.
- `classes.py` — Pydantic request models (`SubmitOrderRequest`, `AdminGetRequest`) and `OrderTask` which manages async task lifecycle. Tasks run via `asyncio.create_task`, write output to `temp/{uuid}/`, then copy final results to `out/{username}_{uuid}.json`.

### Scraping Layer (in progress)

- `scrapingManager.py` — Bridge between API and scraping. Currently a placeholder that sleeps randomly and writes dummy output.
- `scraping.py` — Defines the scraping framework: `SubTaskType` enum (transcript, schedule, attendance, assignments), `EnvData` dataclass, abstract `SubTask` class. Designed to eventually run in isolation (Docker/separate process) with each subtask writing to a temp directory.
- `other/hac_old/` — Previous iteration of the scraper with parser, scraper, logger, and enum modules. Reference implementation.

### Key Data Flow

1. Client submits order → API creates `OrderTask` with UUID
2. `OrderTask.start()` launches `run_scraping()` as an async task
3. Scraping writes `output.json` to `temp/{uuid}/`
4. On completion callback, result is copied to `out/{username}_{uuid}.json` and temp dir is cleaned up
5. Client polls status, then downloads result file

## Key Details

- Python 3.13 with venv at `.venv/`
- Uses `uvloop` for async performance (installed at module level in `api.py`)
- Uses `orjson` for fast JSON serialization (FastAPI configured with `ORJSONResponse`)
- `temp/` holds in-progress scraping data; `out/` holds completed results (both gitignored)
- Running tasks are tracked in an in-memory list (`runningTasks` in `api.py`), not persisted
