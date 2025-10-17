# Managing logging in the application
import datetime

from colorama import just_fix_windows_console

just_fix_windows_console()

ANSI_COLOR_CODES = {
    "red": "\u001b[31m",
    "yellow": "\u001b[33m",
    "green": "\u001b[32m",
    "white": "\u001b[37m",

    "blue": "\u001b[34m",
    "purple": "\u001b[35m",
    "cyan": "\u001b[36m",

    "reset": "\u001b[0m",
    "bold": "\u001b[1m",
    "underline": "\u001b[4m",
    "italic": "\u001b[3m",
}

RESERVED_COLS = ["red", "yellow", "green", "white"]

LOG_STYLES = {
    "fatal": ["red", "italic"],
    "error": ["red"],
    "warning": ["yellow"],
    "info": [],
    "debug": ["purple", "italic"],
    "good": ["green"],
}


def colorize(text, mods, endcode="reset"):
    return "".join([ANSI_COLOR_CODES[mod] for mod in mods]) + text + ANSI_COLOR_CODES[endcode]


FORMAT = colorize("HAC", ["white"]) + " [{time}] {level} {source}: {message}"


def timestamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S:%f")


# meta = [modulename, *formatting]
# meta is used to define the source of the log, which will be colored
def log_fatal(meta, msg):
    time = colorize(timestamp(), ["white"])
    level = colorize("FATAL", LOG_STYLES["fatal"])
    source = colorize(meta[0], meta[1:])
    message = colorize(msg, LOG_STYLES["fatal"])
    print(FORMAT.format(time=time, level=level, source=source, message=message))


def log_error(meta, msg):
    time = colorize(timestamp(), ["white"])
    level = colorize("ERROR", LOG_STYLES["error"])
    source = colorize(meta[0], meta[1:])
    message = colorize(msg, LOG_STYLES["error"])
    print(FORMAT.format(time=time, level=level, source=source, message=message))


def log_warning(meta, msg):
    time = colorize(timestamp(), ["white"])
    level = colorize("WARN ", LOG_STYLES["warning"])
    source = colorize(meta[0], meta[1:])
    message = colorize(msg, LOG_STYLES["warning"])
    print(FORMAT.format(time=time, level=level, source=source, message=message))


def log_info(meta, msg):
    time = colorize(timestamp(), ["white"])
    level = colorize("INFO ", LOG_STYLES["info"])
    source = colorize(meta[0], meta[1:])
    message = colorize(msg, LOG_STYLES["info"])
    print(FORMAT.format(time=time, level=level, source=source, message=message))


def log_good(meta, msg):
    time = colorize(timestamp(), ["white"])
    level = colorize("GOOD ", LOG_STYLES["good"])
    source = colorize(meta[0], meta[1:])
    message = colorize(msg, LOG_STYLES["good"])
    print(FORMAT.format(time=time, level=level, source=source, message=message))


def log_debug(meta, msg):
    time = colorize(timestamp(), ["white"])
    level = colorize("DEBUG", LOG_STYLES["debug"])
    source = colorize(meta[0], meta[1:])
    message = colorize(msg, LOG_STYLES["debug"])
    print(FORMAT.format(time=time, level=level, source=source, message=message))


if __name__ == "__main__":
    demo_meta = ["logger_demo", "cyan"]
    other_meta = ["other_demo", "purple"]
    log_fatal(demo_meta, "this is a fatal error")
    log_error(demo_meta, "this is a (non-fatal) error")
    log_warning(demo_meta, "this is a warning")
    log_info(demo_meta, "this is an info message")
    log_good(demo_meta, "this is a success message")
    log_info(other_meta, "this is a message from another source")
