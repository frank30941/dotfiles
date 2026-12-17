"""Compare Phase 4 with and without an activity signal on pinned synthetic text."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
BIN = HERE.parents[1] / 'bin'
SPLITS = {
    'dev': ('mixed.json', '9bc0f1e0ec5c2af9f1ab3b28a8c0a5b9607bb80145cd19c95567c7845dc83270'),
    'holdout': ('switch-holdout.json', 'cc79ed070d0e296af913a06a155cb7452fecd656bf6f9bea6c561ca747be5281'),
}
chunks = runpy.run_path(str(BIN / 'pii_chunks.py'))['chunks']
classification = runpy.run_path(str(HERE / 'metrics.py'))['classification']


def load_cases(split):
    if split not in SPLITS:
        raise ValueError
    name, digest = SPLITS[split]
    data = (HERE / name).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError
    cases = json.loads(data)
    if len(cases) != 36 or len({case['id'] for case in cases}) != 36:
        raise ValueError
    for case in cases:
        if (set(case) != {'id', 'rule', 'expected', 'text'}
                or case['rule'] not in ('PII-008', 'PII-010')
                or case['expected'] not in ('ALLOW', 'REVIEW')
                or list(chunks(case['text'].encode())) != [(1, case['text'])]):
            raise ValueError
    return cases


def scores(rows):
    result = {arm: classification([dict(expected=r['expected'], actual=r[arm]) for r in rows])
              for arm in ('model', 'signal', 'combined')}
    for key in ('tp', 'fp'):
        result['added_' + key] = result['combined'][key] - result['model'][key]
    return result


def evaluate(cases, prepare, activity, predict):
    texts = [prepare(case['text']) for case in cases]
    signals = [activity(text) for text in texts]
    if any(type(value) is not bool for value in signals):
        raise ValueError

    labels = []
    for start in range(0, len(texts), 32):
        page = texts[start:start + 32]
        try:
            answers = predict(page)
            if (not isinstance(answers, list) or len(answers) != len(page)
                    or any(label not in ('REVIEW', 'ALLOW') for label in answers)):
                raise ValueError
        except Exception:
            answers = ['ERROR'] * len(page)
        labels.extend(answers)

    rows = []
    for case, model, hit in zip(cases, labels, signals, strict=True):
        # Only upgrade valid negative predictions. No signal can restore missing coverage.
        rows.append(dict(rule=case['rule'], expected=case['expected'], model=model,
                         signal='REVIEW' if hit else 'ALLOW',
                         combined='REVIEW' if hit and model == 'ALLOW' else model))
    return {
        'attempts': len(labels), 'errors': labels.count('ERROR'),
        'modified': sum(case['text'] != text for case, text in zip(cases, texts, strict=True)),
        'overall': scores(rows),
        'by_rule': {rule: scores([r for r in rows if r['rule'] == rule])
                    for rule in sorted({r['rule'] for r in rows})},
    }


def main(args):
    if len(args) != 3 or not all(Path(arg).is_absolute() for arg in args[1:]):
        raise ValueError
    split, python, directory = args
    cases = load_cases(split)
    sources = {'defense': BIN / 'pii_instruction.py', 'detector': BIN / 'pii_activity.py'}
    hashes = {key: sha256(path.read_bytes()).hexdigest() for key, path in sources.items()}
    prepare = runpy.run_path(str(sources['defense']))['prepare']
    activity = runpy.run_path(str(sources['detector']))['activity']
    predict = runpy.run_path(str(BIN / 'dotfiles-pii'))['predict_page']
    report = evaluate(cases, prepare, activity, lambda page: predict(page, python, directory))
    if any(sha256(path.read_bytes()).hexdigest() != hashes[key] for key, path in sources.items()):
        raise ValueError
    report.update(split=split, corpus=SPLITS[split][1], **hashes)
    print(json.dumps(report, sort_keys=True))
    return 2 if report['errors'] else 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        print('Switch evaluation unavailable', file=sys.stderr)
        sys.exit(2)
