"""The text of an unexpected error, for a bug report."""

import platform
import re
import traceback
from pathlib import Path

from .update import NAME, VERSION


def details(error: BaseException, versions: dict[str, str], secrets: list[str]) -> str:
    """What the user can send. Without the secrets, Steam IDs and the name of the home folder."""
    system = {"System": platform.platform(), "Python": platform.python_version(), **versions}
    head = [f"{NAME} {VERSION}", *(f"{name}: {text}" for name, text in system.items() if text)]
    trace = "".join(traceback.format_exception(error))
    return clean("\n".join(head) + "\n\n" + trace, secrets).rstrip() + "\n"


def clean(text: str, secrets: list[str]) -> str:
    for secret in sorted(filter(None, secrets), key=len, reverse=True):
        for form in {secret, repr(secret)[1:-1]}:  # as in the message of an error
            text = re.sub(rf"(?<!\w){re.escape(form)}(?!\w)", "•••••", text)
    text = re.sub(r"(?<!\d)7656\d{13}(?!\d)", "(Steam ID)", text)
    home = str(Path.home())
    forms = {home, home.replace("\\", "/"), home.replace("/", "\\")}
    forms |= {form.replace("\\", "\\\\") for form in forms}
    for form in sorted(forms, key=len, reverse=True):
        if len(form) > 3:  # not a bare / or C:\
            text = re.sub(rf"{re.escape(form)}(?![\w.-])", "~", text, flags=re.IGNORECASE)
    return text
