import asyncio
import orjson
from pathlib import Path

from random import randint


async def run_scraping(id: str, username: str, password: str, tasks: str, output_dir: Path):
    # placeholder

    # wait for 10 seconds
    i = randint(3, 40)
    await asyncio.sleep(i)

    # write a file with the output
    output_data = {
        "username": username,
        "password": password,
        "tasks": tasks,
        "output_dir": str(output_dir),
        "status": "done",
        "id": id,
        "time": i
    }
    
    with open(output_dir / "output.json", "wb") as f:
        f.write(orjson.dumps(output_data))
    
    # we're done for the demo.
    return True