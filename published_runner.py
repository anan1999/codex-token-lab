"""Rebuild the exact source of the published trials, before the CLI gate was added."""
from pathlib import Path

GATE = "        from budget_report import require_unprotected\n        try:\n            require_unprotected()\n        except ValueError as error:\n            parser.error(str(error))\n"


def published_source(module):
    source = Path(module.__file__).read_text(encoding="utf-8")
    if source.count(GATE) != 1:
        raise ValueError("Unexpected live runner gate")
    # The original file must still hash to the digest in every historical receipt.
    return source.replace(GATE, "", 1)
