import asyncio
import os
import orjson
from pathlib import Path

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

def run_scraping(id: str, username: str, password: str, tasks: list[str], output_dir: Path):
    # ensure output directory exists
    output_dir.mkdir(parents=True, exist_ok=True)

    # set cwd
    os.chdir(output_dir)
    write_env(username, password, tasks)

    with open("log.txt", "w") as log_file:
        # redirect stdout and stderr to log file
        os.dup2(log_file.fileno(), 1)  # stdout
        os.dup2(log_file.fileno(), 2)  # stderr

    # start the scraping process
    print("Starting scraping task...", id, username, tasks)
    asyncio.run(
        scraping.mainRunner()
    )
    print("Scraping task done.", id)

    # # wait for 10 seconds
    # i = randint(3, 40)
    # await asyncio.sleep(i)

    # # write a file with the output
    # output_data = {
    #     "username": username,
    #     "password": password,
    #     "tasks": tasks,
    #     "output_dir": str(output_dir),
    #     "status": "done",
    #     "id": id,
    #     "time": i
    # }
    
    # with open(output_dir / "output.json", "wb") as f:
    #     f.write(orjson.dumps(output_data))
    
    # # we're done for the demo.
    # return True