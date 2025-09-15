# make an order, query every X seconds for status. if status completed, download the result, exit

import time
import requests
import random
import orjson
from colorama import Fore, Style

url = r"http://localhost:{port}/{endpoint}"
port = 5301

def submit_order(constructed_url: str, order_data: dict, timeout_seconds: int = 10) -> str | None:
    # sends order and returns uid on success
    try:
        response = requests.post(constructed_url, data=orjson.dumps(order_data), timeout=timeout_seconds)
    except requests.RequestException as exc:
        print(f"{Fore.RED}request failed: {exc}{Fore.RESET}")
        return None

    if response.status_code != 200:
        print(f"{Fore.RED}unexpected status {response.status_code}: {response.text}{Fore.RESET}")
        return None
    
    print(response.json())
    return response.json()


def poll_until_complete(query_url: str, uid: str, interval_seconds: int = 10, timeout_seconds: int = 5) -> bool:
    # polls status endpoint; returns True when completed, False otherwise
    print(f"{Fore.CYAN}Querying status every {interval_seconds} seconds{Fore.RESET}")
    while True:
        try:
            response = requests.get(query_url, params={"uid": uid}, timeout=timeout_seconds)
        except requests.RequestException as exc:
            print(f"{Fore.RED}status request failed: {exc}{Fore.RESET}")
            return False

        # this response will be a status code, which is all we care about
        if response.status_code == 200:
            print(f"{Fore.GREEN}Completed{Fore.RESET}")
            return True
        if response.status_code == 404:
            print(f"{Fore.RED}Not found{Fore.RESET}")
            return False
        if response.status_code == 202:
            print(f"{Fore.YELLOW}Processing{Fore.RESET}")
        else:
            print(f"{Fore.RED}Error {response.status_code}: {response.text}{Fore.RESET}")
            return False

        time.sleep(interval_seconds)


def download_result(download_url: str, uid: str, username: str, timeout_seconds: int = 20) -> bool:
    # downloads result file for uid
    print(f"{Fore.CYAN}Downloading result{Fore.RESET}")
    try:
        response = requests.get(download_url, params={"uname": username, "uid": uid}, timeout=timeout_seconds)
    except requests.RequestException as exc:
        print(f"{Fore.RED}download failed: {exc}{Fore.RESET}")
        return False

    if response.status_code != 200:
        print(f"{Fore.RED}download error {response.status_code}: {response.text}{Fore.RESET}")
        return False

    try:
        with open(f"result_{uid}.txt", "wb") as f:
            f.write(response.content)
    except OSError as exc:
        print(f"{Fore.RED}failed to save file: {exc}{Fore.RESET}")
        return False

    print(f"{Fore.GREEN}Result saved to result_{uid}.txt{Fore.RESET}")
    return True


def main() -> None:
    # craft an order
    data = {
        "u": "123456",
        "p": "thisIsPassword",
        "t": [
            f"t{random.randint(1, 1000000)}" for _ in range(random.randint(1, 3))
        ],
    }

    # print the order
    print(f"{Fore.CYAN}Order:{Fore.RESET}")
    print(data)

    constructed_url = url.format(port=port, endpoint="order/submit")
    query_url = url.format(port=port, endpoint="order/status")
    download_url = url.format(port=port, endpoint="download")

    print(f"{Fore.CYAN}Sending request to {constructed_url}{Fore.RESET}")
    uid = submit_order(constructed_url, data)
    if not uid:
        return

    print(f"{Fore.GREEN}UID:{uid}{Fore.RESET}")

    if not poll_until_complete(query_url, uid):
        return

    download_result(download_url, uid, data["u"])


if __name__ == "__main__":
    main()
