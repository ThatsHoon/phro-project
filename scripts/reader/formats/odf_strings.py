# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not
# distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
# Ported from LibreOffice core ac2c1efd43b5bab310bf98f93e1f41d878d928fb,
# scripting/source/stringresource/stringresource.cxx.
"""The string resources of a LibreOffice Basic dialog library (DialogStrings_<locale>.properties), read as LibreOffice
reads them.

Ported from LibreOffice core (MPL-2.0) at ac2c1efd43b5bab310bf98f93e1f41d878d928fb,
`scripting/source/stringresource/stringresource.cxx`: `implReadPropertiesFile`, `getEscapeChar`, `isWhiteSpace` and
`CheckContinueInNextLine`.
"""
import re

_WHITE = " \t\n\r\f"
_LINES = re.compile(r"\r\n|\r|\n")
_KEY = re.compile(r"((?:\\.|[^\\:= \t\n\r\f])*)(?:[:= \t\n\r\f]|$)", re.S)
_ESCAPE = re.compile(r"\\(?:u+([0-9a-fA-F]{4})|(.))", re.S)
_ESCAPES = {"t": "\t", "n": "\n", "f": "\f", "r": "\r"}


def _unescape(s: str) -> str:
    return _ESCAPE.sub(lambda m: chr(int(m[1], 16)) if m[1] else _ESCAPES.get(m[2], m[2]), s)


def strings(data: bytes) -> dict:
    """{id: string} of a string resource file as stringresource.cxx reads it: ISO-8859-1 lines, `#` and `!`
    comments, a key ended by `:`, `=` or white space, the value after the white space that follows, `\\` escapes
    (`\\uXXXX` too) in both, and a line ending in an unescaped `\\` going on in the next, its leading white space
    dropped."""
    out, rows = {}, _LINES.split(data.decode("latin-1"))
    i = 0
    while i < len(rows):
        line = rows[i].lstrip(_WHITE)
        i += 1
        if not line or line[0] in "#!":
            continue
        while (len(line) - len(line.rstrip("\\"))) % 2:
            line = line[:-1] + (rows[i].lstrip(_WHITE) if i < len(rows) else "")
            i += 1
        m = _KEY.match(line)
        if m[1]:
            out[_unescape(m[1])] = _unescape(line[m.end():].lstrip(_WHITE))
    return out
