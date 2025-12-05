import asyncio
import base64
import os
import orjson
from pathlib import Path
import time
import uvloop

from random import randint
import scrapingMain as scraping
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.fernet import Fernet

def encrypt(password: str, data: bytes) -> bytes:
    # we need to encrypt in a way that the client can decrypt easily
    salt = os.urandom(32)
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        # use cryptographically secure random var for salt
        # we will store the salt
        salt=salt,
        iterations=480000,
    )
    key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
    fernet = Fernet(key)
    encrypted = fernet.encrypt(data)
    # prepend salt to encrypted data for storage
    encrypted_with_salt = salt + encrypted
    return encrypted_with_salt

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
    outJSON = orjson.dumps(output_dict)
    encrypted_output = encrypt(password, outJSON)
    print("Output encrypted for task", id)

    # if enabled, encrypt w/password as key
    with open(f"out.dat", "wb") as f:
        f.write(encrypted_output)
    print("Output written for task", id)
    print("done")
    exit(0)