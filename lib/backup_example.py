# Copyright (c) 2026 frank30941
"""Extract the reviewed migration backup without running the guide."""

START = "<!-- migration-backup:start -->"
END = "<!-- migration-backup:end -->"


def extract(text: str) -> str:
    """Require exactly one marked Zsh block containing the Python heredoc."""
    lines = text.split("\n")
    markers = [line.strip() for line in lines]
    if markers.count(START) != 1 or markers.count(END) != 1:
        msg = "expected one pair of backup example markers"
        raise ValueError(msg)
    block = lines[markers.index(START) + 1 : markers.index(END)]
    if (
        block[:3] != ["", "   ```zsh", "   python3 -IB - <<'PY'"]
        or block[-3:] != ["   PY", "   ```", ""]
        or "   PY" in block[3:-3]
        or any(line and not line.startswith("   ") for line in block)
    ):
        msg = "invalid or out-of-order backup example"
        raise ValueError(msg)
    return "\n".join(line[3:] for line in block[2:-2])
