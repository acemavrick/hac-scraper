import requests
import orjson
import yaml
from colorama import Fore, Style

port = 5301
endpoint = "order/submit"

url = r"http://localhost:{port}/{endpoint}"

# prepare request data with credentials and tasks
data = {
    "u": "123456",
    "p": "thisIsPassword",
    "t": ["t1", "t2", "t3"],
    "key": "1412134a12"
}

# response = requests.post(url.format(port=port, endpoint="order/submit"), data=orjson.dumps(data))
response = requests.get(url.format(port=port, endpoint="allstatus"), data=orjson.dumps(data))
# response = requests.get(url.format(port=port, endpoint="order/status"), params={"uid": ""})

print(f"{Fore.CYAN}Response:{Fore.RESET}")
# color code json response by nesting levels
def print_colored_json(data, indent=0):
    colors = [Fore.WHITE, Fore.CYAN, Fore.YELLOW, Fore.MAGENTA, Fore.GREEN, Fore.RED]
    color = colors[indent % len(colors)]
    spacing = "  " * indent
    
    if isinstance(data, dict):
        for key, value in data.items():
            print(f"{color}{spacing}{key}:{Fore.RESET}", end="")
            if isinstance(value, (dict, list)):
                print()
                print_colored_json(value, indent + 1)
            else:
                print(f" {value}")
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                print_colored_json(item, indent + 1)
            else:
                print(f"{color}{spacing}{item}{Fore.RESET}")

print_colored_json(response.json())