"""Collect outgoing Git objects from pre-push input without contacting a remote."""

import os
import re
import subprocess


def _updates(git, updates, oid, zero):
    if not updates:
        return
    for line in updates.removesuffix(b'\n').split(b'\n'):
        local, tip, remote, base = line.split(b' ')
        if not oid.fullmatch(tip) or not oid.fullmatch(base) or not remote.startswith(b'refs/'):
            raise ValueError
        git('check-ref-format', remote)
        if tip == zero:
            if local != b'(delete)':
                raise ValueError
            continue
        if local.startswith(b'refs/'):
            git('check-ref-format', local)
        elif local not in (b'HEAD', tip):
            raise ValueError
        if base != zero:
            # An unknown remote tip is normal after someone else has pushed.
            kind = git('cat-file', '--batch-check=%(objecttype)', data=base + b'\n').strip()
            if kind == base + b' missing':
                base = zero
            elif kind not in (b'commit', b'tag'):
                raise ValueError
        yield remote, tip, None if base == zero else base


def _records(git, skip, updates):
    if git('rev-parse', '--is-shallow-repository').strip() != b'false':
        raise ValueError
    size = {b'sha1': 40, b'sha256': 64}[git('rev-parse', '--show-object-format').strip()]
    oid = re.compile(rb'[0-9a-f]{%d}' % size)
    commits, tags, files = set(), set(), set()
    for remote, tip, base in _updates(git, updates, oid, b'0' * size):
        yield 'ref:' + os.fsdecode(remote), remote, True
        while git('cat-file', '-t', tip).strip() == b'tag':
            data = git('cat-file', 'tag', tip)
            if tip not in tags:
                yield 'tag:' + tip.decode(), data, True
                tags.add(tip)
            target = data.partition(b'\n')[0]
            tip = target.removeprefix(b'object ')
            if target == tip or not oid.fullmatch(tip):
                raise ValueError
        if git('cat-file', '-t', tip).strip() != b'commit':
            raise ValueError
        # Compute ranges separately. One ref's base must not exclude another's commits.
        revision = base + b'^{commit}..' + tip if base else tip
        commits.update(git('rev-list', revision, '--').splitlines())

    for rev in sorted(commits):
        data = git('cat-file', 'commit', rev)
        yield 'commit:' + rev[:12].decode(), data, True
        # Every incoming parent is visited independently. A first-parent diff
        # covers merge resolutions without re-reading unrelated pre-existing files.
        parent = data.split(b'\n', 2)[1]
        before = parent[7:] if parent.startswith(b'parent ') else None
        if before is not None and not oid.fullmatch(before):
            raise ValueError
        rows = git('diff-tree', '--raw', '--no-commit-id', '--no-abbrev', '--no-renames',
                   '--no-ext-diff', '--no-textconv', '--diff-filter=AMT', '-r', '-z',
                   before or '--root', rev, '--').split(b'\0')
        if rows.pop() or len(rows) % 2:
            raise ValueError
        for meta, raw in zip(rows[::2], rows[1::2]):
            _, mode, _, blob, _ = meta.split()
            if mode not in (b'100644', b'100755', b'120000') or not oid.fullmatch(blob):
                raise ValueError
            path = os.fsdecode(raw)
            if (path, blob) not in files:
                files.add((path, blob))
                yield path, None if skip(path) else git('cat-file', 'blob', blob), False


def push_records(readers: dict, skip, updates: bytes):
    try:
        yield from _records(readers['git'], skip, updates)
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, IndexError):
        raise ValueError from None
