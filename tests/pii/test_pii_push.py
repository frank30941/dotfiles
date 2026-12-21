# Copyright (c) 2026 frank30941
"""Exercise the pre-push object protocol using synthetic object identifiers."""

import runpy
from pathlib import Path
from unittest.mock import Mock, call

import pytest
from hamcrest import assert_that, equal_to

push_records = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "lib/pii/push.py"),
)["push_records"]
REF = b"refs/heads/test"


@pytest.mark.parametrize(("algorithm", "size"), [(b"sha1", 40), (b"sha256", 64)])
def test_tag_to_commit(algorithm: bytes, size: int) -> None:
    """Check each object type once, passing only full identifiers on stdin."""
    tag, tip, base = (ch * size for ch in (b"a", b"b", b"c"))
    update = b" ".join((b"HEAD", tag, REF, base))
    git = Mock(
        side_effect=[
            b"false",
            algorithm,
            base + b" missing\n",
            b"tag\n",
            b"commit\n",
            tip + b"\n",
            b"",
            b":000000 100644 " + b"0" * size + b" " + b"e" * size + b" A\0.env\0",
        ],
    )
    annotation = b"object " + tip + b"\n"
    commit = b"tree " + b"d" * size + b"\n\nfixture"
    read = Mock(side_effect=[annotation, commit])
    records = list(push_records(git=git, read_object=read, skip=bool, updates=update))
    assert_that(
        records,
        equal_to(
            [
                ("ref:" + REF.decode(), REF, True),
                ("tag:" + tag.decode(), annotation, True),
                ("commit:" + tip[:12].decode(), commit, True),
                (".env", None, False),
            ],
        ),
    )
    check = "--batch-check=%(objecttype)"
    assert_that(
        git.call_args_list[2:6],
        equal_to(
            [
                call("cat-file", check, data=base + b"\n"),
                call("cat-file", check, data=tag + b"\n"),
                call("cat-file", check, data=tip + b"\n"),
                call("rev-list", "--stdin", "--", data=tip + b"\n"),
            ],
        ),
    )
    assert_that(
        read.call_args_list,
        equal_to([call(git, tag, b"tag"), call(git, tip, b"commit")]),
    )


@pytest.mark.parametrize("rev", [b"a" * 64, b"HEAD", b"a" * 40 + b"^{tree}"])
def test_reject_unexpected_revision(rev: bytes) -> None:
    """Only send object IDs matching the repository hash format to the reader."""
    git = Mock(side_effect=[b"false", b"sha1", b"commit", rev])
    read = Mock()
    update = b" ".join((b"HEAD", b"a" * 40, REF, b"0" * 40))
    with pytest.raises(ValueError, match=r"^$"):
        list(push_records(git=git, read_object=read, skip=bool, updates=update))
    read.assert_not_called()
