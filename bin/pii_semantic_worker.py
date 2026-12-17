"""One offline advisory batch, invoked by the scanner with python -IB."""
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile


EVALUATOR = Path(__file__).resolve().parents[1] / 'experiments/pii-semantic/evaluate.py'
MODEL = 'Intern-Decision-0.8B'
MAX_REQUEST = 256 * 1024  # Includes JSON escaping of 32 KiB of text.


def deny_network(event, args):
    # Defense in depth for Python clients, not a sandbox for native code.
    if event in ('socket.connect', 'socket.sendto', 'socket.sendmsg',
                 'socket.getaddrinfo', 'socket.gethostbyname', 'socket.gethostbyaddr'):
        raise PermissionError


def classify(directory, stream):
    if not directory.is_absolute():
        raise ValueError
    raw = stream.read(MAX_REQUEST + 1)
    if len(raw) > MAX_REQUEST:
        raise ValueError
    batch = json.loads(raw.decode('utf-8'))
    if not isinstance(batch, list) or not 1 <= len(batch) <= 32 or any(
            not isinstance(text, str) or not 1 <= len(text.encode('utf-8')) <= 1024
            for text in batch):
        raise ValueError

    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                      HF_HUB_DISABLE_TELEMETRY='1', HF_HUB_DISABLE_PROGRESS_BARS='1')
    sys.addaudithook(deny_network)
    evaluator = runpy.run_path(str(EVALUATOR))
    with tempfile.TemporaryDirectory(prefix='semantic-') as tmp:
        path = evaluator['checked_directory'](directory, MODEL, Path(tmp) / MODEL)
        predict = evaluator['predictor'](MODEL, path, 'cpu', reverse=False)
        labels = []
        for text in batch:
            answer = predict(text)
            if type(answer) is not str or answer not in ('ALLOW', 'REVIEW'):
                raise ValueError
            labels.append(answer)
        return labels


def main():
    # Silence native writes and shutdown handlers as well as Python logging.
    with os.fdopen(os.dup(1), 'wb') as output, open(os.devnull, 'wb') as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)
        if len(sys.argv) != 2:
            raise ValueError
        labels = classify(Path(sys.argv[1]), sys.stdin.buffer)
        output.write(json.dumps(labels).encode('ascii') + b'\n')


if __name__ == '__main__':
    try:
        main()
    except BaseException:
        sys.exit(2)
