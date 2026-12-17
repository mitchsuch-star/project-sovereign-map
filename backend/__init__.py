"""The backend package.

ROOM FOR THE PARSER'S PATTERNS (Row FUN, S16 — December 15, 2026).

The parser reads a typed line with several hundred regular expressions, most
of them written inline (``re.search("…", text)``), which leans on the ``re``
module's own cache of compiled patterns. CPython keeps 512 of them. One order
asks for more than that — 535 different patterns for "Soult, support Davout",
555 for "everyone fortify" (measured on the shipped board) — and a cache that
is one pattern too small throws out exactly what the next reading needs: every
reading compiled hundreds of patterns over again. The read-back that follows
the player's typing took 1.0 s for "everyone fortify" (0.57 s at the commit
before; 0.1 s with room in the cache), and each order paid the same.

So the cache is given room, once, here, before any module of the package is
imported. `tests/test_s16_the_typed_line_is_quick.py` pins the EFFECT — a
second reading of a line compiles nothing — and not this attribute, so a
Python that keeps its cache some other way fails that test by name instead of
going slow in silence.
"""
import re as _re

#: Many times one reading's own need (about 600 different patterns), with room
#: for the names of a long campaign's marshals and courts.
REGEX_CACHE_ROOM = 8192

if getattr(_re, "_MAXCACHE", 0) < REGEX_CACHE_ROOM:
    _re._MAXCACHE = REGEX_CACHE_ROOM
