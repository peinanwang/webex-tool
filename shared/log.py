"""One-line logging to stderr.

Logs go to stderr so stdout stays clean for scripts that print results (e.g. eval scripts); they
still show up in the listener's terminal.
"""

import sys


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)
