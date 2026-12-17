"""Split UTF-8 Markdown into bounded paragraphs for local review."""

from collections.abc import Iterator
import re


MAX_BYTES = 1024


def chunks(data: bytes) -> Iterator[tuple[int, str]]:
    """Yield one-based start lines and text, normalizing line endings to LF."""
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError('invalid UTF-8') from None
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', text):
        raise ValueError('binary input')

    pending = b''
    start = 1
    for number, line in enumerate(text.replace('\r\n', '\n').replace('\r', '\n').split('\n'), 1):
        raw = line.encode() if line.strip() else b''
        if pending and (not raw or len(pending) + 1 + len(raw) > MAX_BYTES):
            yield start, pending.decode()
            pending = b''
        if not raw:
            continue
        if pending:
            pending += b'\n' + raw
            continue

        start = number
        offset = 0
        while len(raw) - offset > MAX_BYTES:
            end = offset + MAX_BYTES
            # Move the cut before any partial UTF-8 character.
            while raw[end] & 0xC0 == 0x80:
                end -= 1
            part = raw[offset:end].decode()
            if part.strip():
                yield start, part
            offset = end
        pending = raw[offset:]
        if not pending.decode().strip():
            pending = b''
    if pending:
        yield start, pending.decode()
