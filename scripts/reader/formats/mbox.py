"""Mailbox (.mbox, .mbx; RFC 4155): messages one after another, each after a "From " line, read by mail.py. Each is
a "message" Section, its subject the head and its headers a properties line, then its body; the document's
properties line counts the messages. A body line its writer quoted (">From ", mboxrd ">>From ") loses one ">"."""
import email
import email.policy
import re
from pathlib import Path

from . import mail
from .. import embedded
from ..limits import ReadError
from ..model import Doc, Para, Section, Text

MONTHS = rb"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
CTIME = re.compile(rb"From \S* +(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) +" + MONTHS + rb" +\d")
LOOSE = re.compile(rb"From \S+ [^\n]*\d")
NEXT = re.compile(rb"\nFrom ")
QUOTED = re.compile(rb"(?m)^>(>*From )")


def starts(data, at) -> bool:
    """Whether the "From " line at `at` starts a message: a From_ line with a ctime date, or after an empty line one
    with an address and a digit (an unquoted body line such as "From the top" has neither)."""
    return bool(CTIME.match(data, at)) or data[at - 2:at] == b"\n\n" and bool(LOOSE.match(data, at))


def spans(data) -> list:
    """(start, end) of each message's bytes, its From_ line left out; the whole of `data` when it starts with none."""
    if not data.startswith(b"From "):
        return [(0, len(data))]
    heads = [0] + [m.start() + 1 for m in NEXT.finditer(data) if starts(data, m.start() + 1)]
    out = []
    for a, b in zip(heads, heads[1:] + [len(data)]):
        line = data.find(b"\n", a, b)
        out.append((b if line < 0 else line + 1, b))
    return out


def message(data) -> email.message.Message:
    return email.message_from_bytes(QUOTED.sub(rb"\1", data), policy=email.policy.default)


def parse(path, ctx) -> Doc:
    data = Path(path).read_bytes().removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")
    if not mail.starts(data[:256]):
        raise ReadError("damaged", "not a mailbox")
    found = spans(data)
    doc = Doc(meta={"properties": [("messages", str(len(found)))]})
    for number, (a, b) in enumerate(found, 1):
        if ctx.late():
            break
        with ctx.guard("message"):
            got = mail.Mail(ctx).doc(message(data[a:b]))
            props = got.meta.get("properties")
            head = [Para([Text("; ".join(f"{k}: {v}" for k, v in props))])] if props else []
            section = Section("message", title=got.title, number=number, blocks=head + got.blocks)
            embedded.rekey([section], got.notes, ctx)
            doc.blocks.append(section)
    return doc
