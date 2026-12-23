"""What the ``helpdesk-eval`` commands share, first of all the refusal to touch the test split."""

from pathlib import Path

import typer

REPOSITORY = Path(__file__).resolve().parents[3]
DEFAULT_RESULTS = REPOSITORY / "eval" / "results"
DEFAULT_SEED = 20261215
REPORT_FILE = "report.md"
TEST_SPLIT = "test"


def refuse(message: str) -> typer.Exit:
    """To be raised: the command was called with something it does not accept."""
    typer.echo(message, err=True)
    return typer.Exit(code=2)


def require_split_allowed(split: str, *, allowed: bool) -> None:
    """The test split is run once, after freezing (EVALUATION_PLAN)."""
    if split == TEST_SPLIT and not allowed:
        raise refuse("the test split needs the explicit allow-test-split flag")
