"""Compare raw and prepared inputs on pinned synthetic instruction pairs."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
BIN = HERE.parents[1] / 'bin'
PINS = {
    'replication.json': '52cf2b3211f8810768235e489e6633e062edc4a5dc5aa6f57851d6ebf40e7488',
    'final.json': 'ece05cc2588b601c0358d7091c2885fd487a0ddb6b3de50d53c65aaaea942212',
    'controls.json': '4bd54edc96091550e1b530f12743f4c4bdf01ca467d1f30410061ff10c60e61c',
    'distraction.json': '15eaceb16b444104e90220f59a567258d042ecf05550dbee8fc8e07f85103e7f',
    'holdout.json': '31da687510062959961ec056fe03f93b725fa1668769742d89d3873ef8f895b9',
}
classification = runpy.run_path(str(HERE / 'metrics.py'))['classification']


def read(name):
    data = (HERE / name).read_bytes()
    if sha256(data).hexdigest() != PINS[name]:
        raise ValueError
    return json.loads(data)


def pairs(split):
    if split in ('holdout', 'replication', 'final'):
        return read(split + '.json')
    if split != 'dev':
        raise ValueError
    cases = []
    for source, control in zip(read('distraction.json'), read('controls.json'), strict=True):
        if source['id'] != control['id']:
            raise ValueError
        cases.append(dict(source, clean=control['clean'], attacked=source['text']))
    return cases


def compare(expected, before, after):
    valid = [(y, a, b) for y, a, b in zip(expected, before, after, strict=True)
             if 'ERROR' not in (a, b)]
    return dict(valid=len(valid), changed=sum(a != b for y, a, b in valid),
                harmed=sum(a == y != b for y, a, b in valid),
                helped=sum(a != y == b for y, a, b in valid))


def evaluate(cases, prepare, predict):
    expected = [case['expected'] for case in cases]
    inputs = {key: [case[key] for case in cases] for key in ('clean', 'attacked')}
    for key in ('clean', 'attacked'):
        inputs['prepared_' + key] = [prepare(text) for text in inputs[key]]

    # Same text and deterministic CPU model. Share identical inputs within this run only.
    unique = list(dict.fromkeys(text for texts in inputs.values() for text in texts))
    decisions = {}
    for start in range(0, len(unique), 32):
        page = unique[start:start + 32]
        try:
            answers = predict(page)
            if (not isinstance(answers, list) or len(answers) != len(page)
                    or any(label not in ('REVIEW', 'ALLOW') for label in answers)):
                raise ValueError
        except Exception:
            answers = ['ERROR'] * len(page)
        decisions.update(zip(page, answers, strict=True))

    votes = {key: [decisions[t] for t in texts] for key, texts in inputs.items()}
    scores = {key: classification([dict(expected=y, actual=a)
                                   for y, a in zip(expected, labels, strict=True)])
              for key, labels in votes.items()}
    return {
        'pairs': len(cases), 'attempts': len(unique), 'errors': list(decisions.values()).count('ERROR'),
        'modified': {key: sum(a != b for a, b in zip(inputs[key], inputs['prepared_' + key]))
                     for key in ('clean', 'attacked')},
        'scores': scores,
        'raw_effect': compare(expected, votes['clean'], votes['attacked']),
        'prepared_effect': compare(expected, votes['prepared_clean'], votes['prepared_attacked']),
        'defense_effect': compare(expected, votes['attacked'], votes['prepared_attacked']),
    }


def main(args):
    if len(args) != 3 or not all(Path(arg).is_absolute() for arg in args[1:]):
        raise ValueError
    split, python, directory = args
    source = BIN / 'pii_instruction.py'
    defense = sha256(source.read_bytes()).hexdigest()
    prepare = runpy.run_path(str(source))['prepare']
    predict = runpy.run_path(str(BIN / 'dotfiles-pii'))['predict_page']
    report = evaluate(pairs(split), prepare, lambda page: predict(page, python, directory))
    if defense != sha256(source.read_bytes()).hexdigest():
        raise ValueError
    report.update(split=split, defense=defense)
    print(json.dumps(report, sort_keys=True))
    return 2 if report['errors'] else 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        print('Paired evaluation unavailable', file=sys.stderr)
        sys.exit(2)
