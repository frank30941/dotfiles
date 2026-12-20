#!/bin/zsh -f
set -eu

root=${0:A:h:h:h}
source "$root/tests/governance/alint-fixture.zsh"

# Each consumer gets only its chosen YAML files and a root config.
consumer() {
  mkdir -p "$fixture/$1/policies"
  cd "$fixture/$1"
  shift
  print -l 'version: 1' 'extends:' > .alint.yml
  for scope in "$@"; do
    if [[ $scope == project ]]; then
      cp "$root/governance/examples/project.yml" policies/
    else
      cp "$root/governance/alint/$scope.yml" policies/
    fi
    print -r -- "  - ./policies/$scope.yml" >> .alint.yml
  done
}

consumer core core
check_policy repo-readme
print ' ' > README.md
check_policy repo-readme-content
print '# Welcome' > README.md
check_policy
mkdir docs
print -r -- '[Broken](missing.md)' > docs/start.md
check_policy docs-links
print -r -- '[Broken](../README.md#missing)' > docs/start.md
check_policy docs-fragments

consumer agent agent
check_policy project-agents
print ' ' > AGENTS.md
check_policy agent-content
print '# Local guidance' > AGENTS.md
check_policy
print -r -- '[Broken](missing.md)' >> AGENTS.md
check_policy agent-links

consumer supply supply-chain
check_policy
print ' ' > LICENSE
check_policy license-content
print 'Sample' > LICENSE
mkdir -p .github/workflows
for ext in yml yaml; do
  workflow=".github/workflows/test.$ext"
  for ref in v1 1234567 0123456789abcdef0123456789abcdef01234567; do
    cat > "$workflow" <<YAML
on: push
jobs:
  sample:
    runs-on: ubuntu-latest
    steps:
      - uses: ./local
      - uses: example/action@$ref
YAML
    if (( ${#ref} == 40 )); then check_policy; else check_policy actions-pinned; fi
  done
done
print -r -- '[Broken](missing.md)' > THIRD_PARTY_NOTICES.md
check_policy notices-links

# Exercise each combination with and without a consumer-owned project policy.
for choice in core+agent core+supply-chain agent+supply-chain core+agent+supply-chain \
  project core+project agent+project supply-chain+project core+agent+project \
  core+supply-chain+project agent+supply-chain+project core+agent+supply-chain+project; do
  consumer "$choice" ${(s:+:)choice}
  if [[ $choice == *core* ]]; then print '# Sample' > README.md; fi
  if [[ $choice == *agent* ]]; then print '# Local guidance' > AGENTS.md; fi
  if [[ $choice == *project* ]]; then
    check_policy sample-guide
    print '# Guide' > GUIDE.md
  fi
  check_policy
done
print 'PASS: 15 combinations of Core, Agent, Supply Chain and a sample Project'
