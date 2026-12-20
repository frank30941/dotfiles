#!/bin/zsh -f
# Exercise only the reviewed backup fragment, never the surrounding host commands.
set -eu
export PATH=/opt/homebrew/bin:/usr/bin:/bin
root=${0:A:h:h:h}
fragment=$(python3 -IB - "$root" <<'PYTHON'
import runpy
import sys
from pathlib import Path

root = Path(sys.argv[1])
extract = runpy.run_path(str(root / "lib/backup_example.py"))["extract"]
guide = (root / "docs/setup/macos-migration.md").read_bytes().decode()
sys.stdout.write(extract(guide))
PYTHON
)
digest=$(printf %s "$fragment" | /usr/bin/shasum -a 256)
[[ ${digest%% *} == cebe564ed362a53e06f1370bdaa42e9b2a47cf1b34c0a3f73ca470506dfc085e ]] ||
  { print -u2 'Review migration backup before updating its digest'; exit 1; }

fixture=$(/usr/bin/mktemp -d /private/tmp/migration-backup.XXXXXXXX)
trap '/bin/rm -rf -- "$fixture"' EXIT
fresh_home() {
  export HOME="$fixture/$1"
  /bin/mkdir "$HOME"
}
backup() {
  /usr/bin/env -i HOME="$HOME" PATH="$PATH" /bin/zsh -f -c "$fragment"
}
fresh_home 'home with spaces'
print -r -- 'fixture' > "$HOME/.zshenv"
first=$(backup)
second=$(backup)
[[ $first == "$HOME"/.dotfiles-migration.* && $first != "$second" ]]
/usr/bin/cmp "$HOME/.zshenv" "$first/.zshenv"
[[ ! -L "$first/.zshenv" && -f "$first/.zprofile.absent" && -f "$second/.zprofile.absent" ]]

fresh_home empty
empty=$(backup)
[[ -f "$empty/.zshenv.absent" && -f "$empty/.zprofile.absent" ]]

expect_failure() {
  local output
  if output=$(backup 2>/dev/null); then
    print -u2 'Unexpected backup success'
    exit 1
  fi
  [[ -z $output ]]
}
fresh_home link
/bin/ln -s missing "$HOME/.zprofile"
expect_failure
fresh_home fifo
/usr/bin/mkfifo "$HOME/.zshenv"
expect_failure
HOME="$fixture/nonexistent"
expect_failure

# Replace the source after lstat, immediately before open. A timeout is a failure.
body=$(printf '%s\n' "$fragment" | /usr/bin/sed '1d;$d')
for scenario in fifo link replace late; do
  fresh_home "race-$scenario"
  print -r -- 'fixture' > "$HOME/.zshenv"
  /usr/bin/env -i HOME="$HOME" PATH="$PATH" python3 -IB - "$scenario" "$body" <<'PY'
import errno
import os
import signal
import sys
from pathlib import Path
from unittest.mock import patch

scenario, body = sys.argv[1:]
entry = Path.home() / ".zshenv"
original = os.open

def swap(path, flags, *args, **kwargs):
    if path == entry:
        entry.rename(entry.with_suffix(".original"))
        if scenario == "fifo":
            os.mkfifo(entry)
        elif scenario == "link":
            entry.symlink_to(entry.with_suffix(".original"))
        else:
            entry.write_text("fixture\n")
    return original(path, flags, *args, **kwargs)

def late(path, *args, **kwargs):
    if str(path).endswith(".zprofile.absent"):
        entry.write_text("changed\n")
    return original_path_open(path, *args, **kwargs)

original_path_open = Path.open
hook = patch.object(Path, "open", late) if scenario == "late" else patch.object(os, "open", swap)
signal.alarm(5)
with hook:
    try:
        exec(body, {})
    except OSError as error:
        if scenario != "link" or error.errno != errno.ELOOP:
            raise
    except SystemExit as error:
        expected = {
            "fifo": "備份只接受一般檔案",
            "replace": "備份來源已變更",
            "late": "備份期間來源已變更",
        }
        if error.code != expected[scenario]:
            raise
    else:
        raise RuntimeError(f"Backup accepted concurrent change: {scenario}")
PY
done
print 'PASS: migration backup'
