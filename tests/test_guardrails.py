"""Source checks for past breakages that no pricing test can see. Each names the commit that fixed it."""
import ast
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FLAGS = (REPO / "routines" / "flags.sh").read_text(encoding="utf-8")
# Settings, not feature flags.
SETTINGS = {"WC_DB_PATH", "WC_NTFY_TOPIC", "WC_TRACKER_ENV"}
# Built, never switched on: the gate rejected them (see the comment beside each one in the code).
NEVER_ENABLED = {"WC_APIF_PRIOR", "WC_CARDS_DOM"}


def modules():
    return {p.name: p.read_text(encoding="utf-8") for p in REPO.glob("*.py")}


def strings(tree):
    """Every string in a file, an f-string as its fixed parts joined by {}."""
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            yield n.lineno, n.value
        elif isinstance(n, ast.JoinedStr):
            yield n.lineno, "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)


@pytest.mark.parametrize("script", sorted(p.name for p in (REPO / "routines").glob("*.sh")))
def test_a_routine_that_prices_loads_the_flags(script):
    """239447b, d55875b: sentinel.sh set no flags and overwrote flagged prices just before the close."""
    text = (REPO / "routines" / script).read_text(encoding="utf-8")
    prices = re.search(r"^\s*(?!#).*\b(forecast|derive|placeholders|sentinel|submit|review_report)\.py", text, re.M)
    if prices:
        loaded = re.search(r'^source "\$REPO/routines/flags\.sh"', text, re.M)
        assert loaded and loaded.start() < prices.start()


def test_every_flag_the_code_reads_is_in_flags_sh():
    """A flag that flags.sh never names is off in every routine, and nobody can see that it is."""
    read = {name for text in modules().values()
            for name in re.findall(r"""environ(?:\.get\(|\[)\s*["'](WC_\w+)""", text)}
    assert read
    assert sorted(f for f in read - SETTINGS - NEVER_ENABLED if f not in FLAGS) == []


def test_a_price_query_never_reads_past_its_own_time():
    """50db3ef: no upper bound, so back-tests priced matches from odds quoted while they were played."""
    queries = [(name, line, s) for name, text in modules().items() for line, s in strings(ast.parse(text))
               if "market_snapshots" in s and re.search(r"\bts\s*>=\s*\?", s)]
    assert queries
    assert [q[:2] for q in queries if not re.search(r"\bts\s*<=\s*\?", q[2])] == []


def test_match_statistics_are_never_read_from_the_download_cache():
    """2615647: the cached season page was served for 18 days, so half the teams had no numbers."""
    calls = [(name, n) for name, text in modules().items() for n in ast.walk(ast.parse(text))
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "FBref"]
    assert calls
    assert [(name, n.lineno) for name, n in calls
            if not any(k.arg == "no_cache" and getattr(k.value, "value", None) is True for k in n.keywords)] == []
