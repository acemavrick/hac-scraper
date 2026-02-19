import datetime

# ansi codes — keeping it simple, no external deps
_CODES = {
    "red": "\033[31m",
    "yellow": "\033[33m",
    "green": "\033[32m",
    "blue": "\033[34m",
    "purple": "\033[35m",
    "cyan": "\033[36m",
    "white": "\033[37m",
    "gray": "\033[90m",
    "bold": "\033[1m",
    "italic": "\033[3m",
    "dim": "\033[2m",
    "reset": "\033[0m",
}


def _c(text: str, *mods: str) -> str:
    """wrap text in ansi codes"""
    prefix = "".join(_CODES.get(m, "") for m in mods)
    return f"{prefix}{text}{_CODES['reset']}"


def _ts() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]


_FMT = "{tag} {time} {level} {src} {msg}"
_TAG = _c("HAC", "bold", "white")

# level styles: (label, *mods)
_LEVELS = {
    "fatal": ("FATAL", "red", "bold"),
    "error": ("ERROR", "red"),
    "warn": ("WARN ", "yellow"),
    "info": ("INFO ", "white"),
    "good": ("GOOD ", "green"),
    "debug": ("DEBUG", "gray", "italic"),
}


def _log(level: str, source: str, msg: str, src_color: str = "cyan"):
    label, *mods = _LEVELS[level]
    print(
        _FMT.format(
            tag=_TAG,
            time=_c(_ts(), "gray"),
            level=_c(label, *mods),
            src=_c(source, src_color),
            msg=_c(msg, *mods) if level in ("fatal", "error", "warn", "good") else msg,
        )
    )


# public api — source is a plain string (e.g. "api", "scraper:jdoe")
def fatal(source: str, msg: str, **kw):
    _log("fatal", source, msg, **kw)


def error(source: str, msg: str, **kw):
    _log("error", source, msg, **kw)


def warn(source: str, msg: str, **kw):
    _log("warn", source, msg, **kw)


def info(source: str, msg: str, **kw):
    _log("info", source, msg, **kw)


def good(source: str, msg: str, **kw):
    _log("good", source, msg, **kw)


def debug(source: str, msg: str, **kw):
    _log("debug", source, msg, **kw)
