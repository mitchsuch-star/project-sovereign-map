"""Row FUN, Session FUN-4 — FUNB6-37: a read that got no answer reads again.

Owner: `docs/BUG_FIXES.md` §"Row FUN, Session FUN-4" (FUNB6-37 and its
siblings); the rules `docs/SYSTEMS_REFERENCE.md` §249.

Under the commit's gate (December 7, 2026) the list drawn again after "Stand
down Ney (free) and list again" got no answer in the 30 s a request is given,
and the card stood with no rows, Give shut and no way on but Cancel. A request
that got no answer now SAYS so (`api_client.gd`: its failure reply carries
`lost`), and each read-only reader of a card reads once more by itself, then
says so in plain words:

    the list         `_on_directive_quote` — and offers "Read the list again"
    an order's price `_on_order_quote` — not kept, so the next look asks again
    a day of battle  `_on_battle_day_fetched` — a line says so (the press did
                     nothing at all)

The BEHAVIOUR of the first two is driven in the real client, a read lost on
purpose (`fail_next`, the walk's seam): `tests/test_dd_b_the_client_hands.py`
— `TestRowIC12AnArmysTask::test_the_count_full_offers_the_stand_down_and_the_list_stands_still`
(lost once: read again, the list stands), `TestRowICDirectives::test_a_list_whose_read_is_lost_twice_says_so_and_reads_again`
and `TestRowIC7TheButtons::test_an_order_whose_price_is_lost_twice_says_so_and_is_asked_again`.
No walk reaches a day of battle on the 1805 opening, so the third reader is
pinned here by its source: the same `_read_lost` road, the same one re-read.
"""
from __future__ import annotations

import re
from pathlib import Path
from tests._main_gd import gd_files, read_gd  # CODE-6 (December 18, 2026): main.gd reads as the whole chain it extends

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "godot-client" / "project-sovereign" / "scripts"


def _src(name: str) -> str:
    return read_gd(SCRIPTS / name, encoding="utf-8")


def _body(src: str, func: str) -> str:
    start = src.index(f"func {func}(")
    nxt = src.find("\nfunc ", start + 1)
    return src[start:nxt if nxt >= 0 else len(src)]


class TestALostReadReadsAgain:

    def test_every_failure_reply_says_how_the_request_was_lost(self):
        api = _src("api_client.gd")
        done = _body(api, "_on_request_completed")
        assert '"message": "Server timeout - please try again", "lost": "timeout"' in done
        assert '"message": Utils.server_lost_hint(), "lost": "down"' in done
        assert '"message": "JSON parse error", "lost": "error"' in done
        assert '"message": Utils.server_error_hint(response_code), "lost": "error"' in done
        assert '"message": "Request failed to send", "lost": "down"' in _body(api, "_start_next_request")

    def test_the_walks_seam_answers_by_a_real_timeouts_road_and_is_empty_in_every_game(self):
        api = _src("api_client.gd")
        assert re.search(r"^var fail_next: Dictionary = \{\}", api, re.M)
        start = _body(api, "_start_next_request")
        assert "_on_request_completed(HTTPRequest.RESULT_TIMEOUT" in start
        # only the walk's client writes it: no script of the game does
        writers = [p.name for p in gd_files(SCRIPTS)
                   if p.name != "api_client.gd" and "fail_next" in read_gd(p, encoding="utf-8")]
        assert writers == [], writers
        assert "fail_next" in (REPO / "tools" / "dd_b_client.gd").read_text(encoding="utf-8")

    def test_each_reader_of_a_card_reads_once_more_then_says_so(self):
        main = _src("main.gd")
        lost = _body(main, "_read_lost")
        assert 'd.get("lost", "")' in lost and 'd.has("error")' in lost
        listing = _body(main, "_on_directive_quote")
        assert "_read_lost(response)" in listing and "not again" in listing
        assert "_on_directive_quote(serial, answer, line, click, true)" in listing
        assert '"label": "Read the list again"' in listing
        price = _body(main, "_on_order_quote")
        assert "_read_lost(response)" in price and "_on_order_quote(serial, key, answer, true)" in price
        assert 'if lost == "":\n\t\t_order_quotes[key] = quote' in price          # a lost price is not kept
        day = _body(main, "_on_battle_day_fetched")
        assert "_read_lost(response)" in day and "_on_battle_day_fetched(enemy, answer, true)" in day
        assert "The day could not be read, Sire — the answer did not come. Press it again." in day

    def test_a_list_read_again_keeps_how_it_was_asked(self):
        """'Read the list again' on a group's march reads it by each man's own
        click order, as the first read did."""
        offer = _body(_src("main.gd"), "_on_directive_offer")
        assert 'bool(offer.get("click", false))' in offer

    def test_a_lost_price_is_refused_by_nobody_and_a_rowless_list_teaches_no_ticks(self):
        card = _src("order_confirm_card.gd")
        terms = _body(card, "_terms")
        assert '("" if bool(q.get("lost", false)) else "Refused — ")' in terms
        assert "if not reading and not rows.is_empty():" in _body(card, "_build_directive")
