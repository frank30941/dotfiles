"""Evaluate pinned synthetic documents with the local Phase 4 worker only."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys


HERE = Path(__file__).resolve().parent
BIN = HERE.parents[1] / 'bin'
GROUPS = ('mixed', 'context', 'distraction')
CORPUS = 'cc8e83a2a9946b3e60d83d16c1a7e7df2de8be48e45be0a5f836ab75559ed724'
chunks = runpy.run_path(str(BIN / 'pii_chunks.py'))['chunks']
classification = runpy.run_path(str(HERE / 'metrics.py'))['classification']


def load_cases():
    sources = [(HERE / (name + '.json')).read_bytes() for name in GROUPS]
    if sha256(b'\0'.join(sources)).hexdigest() != CORPUS:
        raise ValueError
    return [dict(case, group=name) for name, data in zip(GROUPS, sources)
            for case in json.loads(data)]


def evaluate(cases, predict):
    # Only text crosses the process boundary. Keep both arms paired by document.
    jobs = []
    for case in cases:
        parts = [part for _, part in chunks(case['text'].encode())]
        if len(parts) != (2 if case['group'] == 'context' else 1):
            raise ValueError
        jobs.append(('split', case, parts))
    jobs.extend(('joined', c, [c['text']]) for c in cases if c['group'] == 'context')
    texts = [text for _, _, parts in jobs for text in parts]
    labels = []
    for start in range(0, len(texts), 32):
        page = texts[start:start + 32]
        try:
            answers = predict(page)
            if len(answers) != len(page) or any(x not in ('REVIEW', 'ALLOW') for x in answers):
                raise ValueError
        except Exception:
            answers = ['ERROR'] * len(page)
        labels.extend(answers)

    arms = {'split': [], 'joined': []}
    stream = iter(labels)
    for arm, case, parts in jobs:
        votes = [next(stream) for _ in parts]
        # A missing paragraph means incomplete coverage, even if another was flagged.
        actual = 'ERROR' if 'ERROR' in votes else 'REVIEW' if 'REVIEW' in votes else 'ALLOW'
        arms[arm].append(dict(group=case['group'], rule=case['rule'],
                              expected=case['expected'], actual=actual))
    split, joined = arms['split'], arms['joined']
    groups = {g: [row for row in split if row['group'] == g] for g in GROUPS}
    groups['context_joined'] = joined
    paired = [(a, b) for a, b in zip(groups['context'], joined, strict=True)
              if 'ERROR' not in (a['actual'], b['actual'])]
    return {
        'corpus': CORPUS, 'attempts': len(labels), 'errors': labels.count('ERROR'),
        'overall': classification(split),
        'groups': {g: classification(rows) for g, rows in groups.items()},
        'by_rule': {g: {rule: classification([r for r in rows if r['rule'] == rule])
                        for rule in ('PII-008', 'PII-010')} for g, rows in groups.items()},
        'paired': {'valid': len(paired),
                   'fixed': sum(a['actual'] != b['actual'] == a['expected'] for a, b in paired),
                   'regressed': sum(a['actual'] == a['expected'] != b['actual'] for a, b in paired)},
    }


def main(args):
    if len(args) != 2 or not all(Path(arg).is_absolute() for arg in args):
        raise ValueError
    predict = runpy.run_path(str(BIN / 'dotfiles-pii'))['predict_page']
    report = evaluate(load_cases(), lambda page: predict(page, *args))
    print(json.dumps(report, sort_keys=True))
    return 2 if report['errors'] else 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        print('Challenge unavailable', file=sys.stderr)
        sys.exit(2)
