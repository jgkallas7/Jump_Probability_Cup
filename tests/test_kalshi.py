"""Kalshi reader: accent folding + score-or-assist pricing.

price_question is pure given a pre-fetched `book`, so these need no network."""
import kalshi_wc as kw


def test_norm_name_folds_accents():
    # the bug these guard: '[^a-z]' alone drops the umlaut entirely, so the
    # question key and Kalshi's ascii subtitle key diverged and never matched.
    assert kw._norm_name("Viktor Gyökeres") == kw._norm_name("Viktor Gyokeres")
    assert kw._norm_name("Darwin Núñez") == "darwinnunez"
    assert kw._norm_name("Orkun Kökçü") == kw._norm_name("Orkun Kokcu")


def test_score_or_assist_matches_accented_name():
    book = {"soa": {kw._norm_name("Viktor Gyokeres"): 0.41}}
    res = kw.price_question(
        "Will Viktor Gyökeres score or assist a goal (excluding own goals)?", book)
    assert res is not None and abs(res[0] - 0.41) < 1e-9


# ---- spread-aware mid (2026-07-02): a wide book's mid is not a probability ----

def _client_with_book(monkeypatch, yes_bid_c, no_bid_c):
    import kalshi_wc
    c = kalshi_wc.KalshiRO()
    monkeypatch.setattr(c, "_get", lambda path, params=None: {
        "orderbook_fp": {
            "yes_dollars": [[f"{yes_bid_c / 100:.4f}", "100.00"]] if yes_bid_c else [],
            "no_dollars": [[f"{no_bid_c / 100:.4f}", "100.00"]] if no_bid_c else []}})
    return c


def test_mid_tight_book_passes_spread_guard(monkeypatch):
    c = _client_with_book(monkeypatch, 57, 42)      # bid .57 / ask .58
    assert abs(c.mid("T", max_spread=0.08) - 0.575) < 1e-9


def test_mid_wide_book_rejected(monkeypatch):
    c = _client_with_book(monkeypatch, 10, 20)      # bid .10 / ask .80
    assert c.mid("T") is not None                    # legacy: mid still returned
    assert c.mid("T", max_spread=0.08) is None       # guarded: rejected


def test_mid_one_sided_book_rejected_under_guard(monkeypatch):
    c = _client_with_book(monkeypatch, 10, None)     # no ask side at all
    assert c.mid("T", max_spread=0.08) is None       # spread unknowable


def test_derive_soa_passthrough_semantics(monkeypatch):
    import derive
    q = "Will Kevin De Bruyne (Belgium) score or assist a goal?"
    monkeypatch.setattr(derive, "KALSHI_NO_SOA", True)
    monkeypatch.setattr(derive, "KALSHI_SOA_MAXSPREAD", None)
    assert derive._kalshi_price(None, {"match_id": "M", "home": "A", "away": "B"}, q) is None
    # with the threshold set, the blanket skip no longer fires (the call would
    # proceed into the guarded kalshi path; here it just errors out to None
    # through the try/except because there's no client/network)
    monkeypatch.setattr(derive, "KALSHI_SOA_MAXSPREAD", 0.08)
    monkeypatch.setattr(derive, "_KALSHI_CLIENT", None)
    monkeypatch.setattr(derive, "_KALSHI_BOOK", {"M": {}})
    assert derive._kalshi_price(None, {"match_id": "M", "home": "A", "away": "B"}, q) is None
