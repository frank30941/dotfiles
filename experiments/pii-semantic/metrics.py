"""Aggregate synthetic classification results without exposing individual inputs."""

from collections import Counter
from sys import float_info


LANGUAGES = ('zh', 'en')
RULES = ('PII-008', 'PII-010')
LABELS = ('REVIEW', 'ALLOW')


def classification(rows):
    # REVIEW is positive. ERROR reduces coverage and has no predicted class.
    pairs = Counter((row['expected'], row['actual']) for row in rows)
    tp = pairs['REVIEW', 'REVIEW']
    tn = pairs['ALLOW', 'ALLOW']
    fp = pairs['ALLOW', 'REVIEW']
    fn = pairs['REVIEW', 'ALLOW']
    classified = tp + tn + fp + fn
    total = len(rows)
    return {
        'total': total,
        'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn,
        'errors': total - classified,
        'coverage': classified / total if total else None,
        'precision': tp / (tp + fp) if tp + fp else None,
        'recall': tp / (tp + fn) if tp + fn else None,
    }


def _metrics(rows):
    total = len(rows)
    latencies = sorted(row['ms'] for row in rows)

    def percentile(p):
        # Nearest rank over all attempts, including errors and timeouts.
        return latencies[(p * total - 1) // 100] if total else None

    return {
        **classification(rows),
        'p50_ms': percentile(50),
        'p95_ms': percentile(95),
    }


def summarize(rows: list[dict]) -> dict:
    """Return overall counts and a stable language/rule grid, including empty groups."""
    if not isinstance(rows, list):
        raise ValueError('Invalid evaluation rows')
    groups = {f'{lang}/{rule}': [] for lang in LANGUAGES for rule in RULES}
    for row in rows:
        if (not isinstance(row, dict)
                or row.get('lang') not in LANGUAGES
                or row.get('rule') not in RULES
                or row.get('expected') not in LABELS
                or row.get('actual') not in (*LABELS, 'ERROR')
                or type(row.get('ms')) not in (int, float)
                or not 0 <= row['ms'] <= float_info.max):
            raise ValueError('Invalid evaluation row')
        groups[f"{row['lang']}/{row['rule']}"].append(row)
    return {'overall': _metrics(rows), 'groups': {key: _metrics(group) for key, group in groups.items()}}
