import asyncio
import os
import orjson
from pathlib import Path
import time
import uvloop

from random import randint
import scrapingMain as scraping

def write_env(username: str, password: str, tasks: list[str]):
    env_data = {
        "temp_dir": ".",
        "username": username,
        "password": password,
        "tasks": tasks
    }
    # make .env file
    with open(".env", "wb") as f:
        f.write(orjson.dumps(env_data))

def run_scraping(id: str, username: str, password: str, tasks: list[str], temp_dir: Path):
    # ensure output directory exists
    temp_dir.mkdir(parents=True, exist_ok=True)

    # set cwd
    os.chdir(temp_dir)
    write_env(username, password, tasks)

    with open("log.txt", "w") as log_file:
        # redirect stdout and stderr to log file
        os.dup2(log_file.fileno(), 1)  # stdout
        os.dup2(log_file.fileno(), 2)  # stderr

    # start the scraping process
    print("Starting scraping task...", id, username, tasks)
    startTime = time.perf_counter()
    uvloop.run(
        scraping.mainRunner()
    )
    endTime = time.perf_counter()
    total_time_secs = endTime - startTime
    print("Scraping task done for", id, "took", total_time_secs, "seconds")

    # package the output file in a json
    output_dict = {}
    output_dict["id"] = id
    output_dict["username"] = username
    output_dict["tasks"] = tasks
    output_dict["time_s"] = total_time_secs

    # now we can read in each task output and add to output dict
    for task in tasks:
        out_file = Path(f"{task}.out")
        if out_file.exists():
            with open(out_file, "rb") as f:
                task_data = orjson.loads(f.read())
            output_dict[task] = task_data
        else:
            output_dict[task] = None  # indicate failure / no data
    
    # write final output json
    # write into cwd, will be copied by parent process
    with open("output.json", "wb") as f:
        f.write(orjson.dumps(output_dict))
    print("Output written for task", id)
    print("done")
    return