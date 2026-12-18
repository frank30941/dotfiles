# Copyright (c) 2026 frank30941
"""Exercise the scanner's Git batch protocol with synthetic objects."""

import runpy
from pathlib import Path
from unittest.mock import Mock, call

import pytest
from hamcrest import assert_that, equal_to

scanner = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "bin/dotfiles-secrets"),
)
read_object = scanner["read_object"]
GitObjectError = scanner["GitObjectError"]
OID = b"a" * 40
OTHER = b"b" * 40


def _frame(oid: bytes, kind: bytes, data: bytes) -> bytes:
    header = b" ".join([oid, kind, str(len(data)).encode()])
    return header + b"\n" + data + b"\n"


@pytest.mark.parametrize("oid", [OID, b"c" * 64])
@pytest.mark.parametrize("data", [b"", b"\0\xffbinary\n\n"])
def test_batch_blob(oid: bytes, data: bytes) -> None:
    """Transmit only the complete object ID via stdin and preserve all bytes."""
    query = Mock(return_value=_frame(oid, b"blob", data))
    assert_that(read_object(query, oid, b"blob"), equal_to(data))
    query.assert_called_once_with("cat-file", "--batch", data=oid + b"\n")


@pytest.mark.parametrize("oid", [OID[:12], OID + b"\n" + OTHER, b"HEAD", OID + b"^{}"])
def test_invalid_input(oid: bytes) -> None:
    """Reject revision expressions and extra queries before starting Git."""
    query = Mock()
    with pytest.raises(GitObjectError):
        read_object(query, oid, b"blob")
    query.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [
        OID + b" missing\n",
        _frame(OTHER, b"blob", b""),
        _frame(OID, b"tree", b""),
        OID + b" blob -1\n\n",
        OID + b" blob 20000000000000000000\n\n",
        OID + b" blob 1\na",
        _frame(OID, b"blob", b"") + b"x",
        _frame(OID, b"tag", b"object " + OID + b"\n"),
    ],
)
def test_invalid_output(response: bytes) -> None:
    """Reject missing objects, mismatched headers, framing errors and tag cycles."""
    with pytest.raises(GitObjectError):
        read_object(Mock(return_value=response), OID, b"blob")


def test_tag_peeling() -> None:
    """Preserve typed cat-file behavior for tags pointing at blobs."""
    tag = _frame(OID, b"tag", b"object " + OTHER + b"\ntype blob\n")
    query = Mock(side_effect=[tag, _frame(OTHER, b"blob", b"value")])
    assert_that(read_object(query, OID, b"blob"), equal_to(b"value"))
    query.assert_has_calls(
        [call("cat-file", "--batch", data=oid + b"\n") for oid in (OID, OTHER)],
    )
