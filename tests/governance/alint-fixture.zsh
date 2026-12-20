# Sourced only by the two isolated alint suites.
export MISE_NO_ENV=1 MISE_NO_HOOKS=1 MISE_AUTO_INSTALL=0 MISE_OFFLINE=1
for required in alint python3 zsh; do
  (( $+commands[$required] )) || { print -u2 "Missing required tool: $required"; exit 127; }
done
python_bin=${commands[python3]:a}
zsh_bin=${commands[zsh]:a}
tool=${commands[alint]:a}
if [[ $tool == */shims/alint ]]; then
  tool=$(mise which alint)
fi
PATH=/usr/bin:/bin
fixture=$(mktemp -d /tmp/dotfiles-alint.XXXXXXXX)
trap 'rm -rf -- "$fixture"' EXIT
mkdir "$fixture/home"

# An expected violation must be from this exact rule, not a parser or I/O error.
check_policy() {
  local result=0
  env -i HOME="$fixture/home" PATH="$PATH" "$tool" check --untrusted \
    --config .alint.yml --format json > "$fixture/report.json" || result=$?
  if (( $# == 0 && result == 0 )); then return 0; fi
  if (( $# == 1 && result == 1 )) && "$python_bin" -IB -c '
import json, sys
report = json.load(sys.stdin)
found = any(r["id"] == sys.argv[1] and r["level"] == "error" and r["violations"]
            for r in report["results"])
sys.exit(0 if found and not report["summary"]["total_analysis_failures"] else 1)
' "$1" < "$fixture/report.json"; then
    return 0
  fi
  print -u2 "FAIL: ${PWD:t} expected ${1-success}, got exit $result"
  exit 1
}
