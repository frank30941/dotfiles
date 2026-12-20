#!/bin/zsh -f
set -eu

root=${0:A:h:h:h}
source "$root/tests/governance/alint-fixture.zsh"
mkdir "$fixture/repo"
cd "$fixture/repo"
mkdir -p agent-config docs bin/mise-cli bin/mise-only
cp "$root/.alint.yml" .
mkdir -p governance/alint
cp "$root"/governance/alint/{core,agent,supply-chain,project}.yml governance/alint/
cp "$root/bin/lint" bin/
mkdir -p .codex .pi/extensions config/mise
cp "$root/.codex/hooks.json" .codex/
print 'Synthetic license' > LICENSE
touch docs/README.md .pi/extensions/dotfiles-context.ts
print -l '# Dotfiles 操作邊界' '## 修改範圍' '## 驗證與授權' > AGENTS.md
print -l '# 共用工作規則' '## 最少知識原則' '## 公私分離' '## 技能管理' '## 提交與推送' > agent-config/AGENTS.md
cat > config/mise/development-tools.toml <<'TOML'
tools.skaffold = "2.26.0"
tools.uv = "0.14.0"
tools.pnpm = "12.30.1"
tool_alias.pnpm.backend = "npm:pnpm"
TOML
print 'settings.shims.exclude = ["other"]' > config/mise/config.toml
print '# 初始化指南' > docs/agent-bootstrap.md
valid_link='[指南](docs/agent-bootstrap.md#初始化指南)'
print -r -- "$valid_link" > README.md
for cli in bin/dotfiles bin/pre-push bin/mise-only-exec bin/mise-cli/sample; do
  print -r -- '#!/bin/sh' > "$cli"
  chmod +x "$cli"
done
ln -s ../mise-only-exec bin/mise-only/uv

adapter=integrations/openviking-mcp-readonly
mkdir -p "$adapter/vendor"
print 'Synthetic license' > "$adapter/vendor/LICENSE"
touch "$adapter/vendor/sample.mjs"
cat > "$adapter/UPSTREAM.txt" <<'UPSTREAM'
Upstream: https://github.com/volcengine/OpenViking
Commit: 0123456789abcdef0123456789abcdef01234567
Vendor license: Apache-2.0
UPSTREAM
cat > THIRD_PARTY_NOTICES.md <<'NOTICE'
[Apache-2.0](integrations/openviking-mcp-readonly/vendor/LICENSE)
[Origin](integrations/openviking-mcp-readonly/UPSTREAM.txt)
- [Sample](integrations/openviking-mcp-readonly/vendor/sample.mjs)
NOTICE

writing=agent-config/skills/zh-tw-technical-writing
mkdir -p "$writing/references"
touch "$writing/SKILL.md"
print -r -- '[Notices](third-party-notices.md)' > "$writing/references/sources.md"
for author in A B C D; do
  print -l 'MIT License' "Copyright (c) Sample $author" 'Permission is hereby granted, ...' 'SOFTWARE.'
done > "$writing/references/third-party-notices.md"

# Exercise the real wrapper before mutating its own fixture.
env -i HOME="$fixture/home" PATH="${tool:h}:$PATH" "$zsh_bin" -f bin/lint --repo > "$fixture/wrapper.log" || {
  cat "$fixture/wrapper.log" >&2
  exit 1
}
# Exercise root, nested and hidden paths, including scripts and symlinks.
mkdir -p integrations/tool-v2/vendor docs/api/v1 .github/workflows docs/.local-tools lib/tools
touch .editorconfig docs/api/v1/tool-v2.example.json bin/run-task \
  lib/tools/{__init__.py,tool_commands.py} tests_placeholder.py \
  integrations/tool-v2/{queue_test.go,pi_gui_test.mjs}
check_policy
for invalid in Bad.md docs/api/bad_name.md docs/.bad_name bin/BadCommand \
  docs/api/bad..json docs/api/bad.JSON bad--name.txt 'bad name' \
  tests__broken.py mixed-name_test.py README.txt; do
  touch "./$invalid"
  check_policy repo-filename
  mv "./$invalid" "$fixture/"
done
ln -s README.md bad_link
check_policy repo-filename
mv bad_link "$fixture/"
check_policy
for invalid in bad_name integrations/bad_name docs/api/Bad .github/Bad \
  docs/api/-bad docs/api/bad- docs/api/bad--name docs/api/bad.name \
  docs/.bad_name docs/.-bad 'docs/bad name'; do
  mkdir "./$invalid"
  check_policy repo-directory-kebab
  rmdir "./$invalid"
done
for invalid in lib/tools/bad-module.py integrations/tool-v2/bad-name.go; do
  touch "$invalid"
  check_policy repo-source-snake
  mv "$invalid" "$fixture/"
done
touch docs/nul.txt
check_policy repo-portable-names
mv docs/nul.txt "$fixture/"
mkdir docs/aux
touch docs/aux/index.md
check_policy repo-portable-names
mv docs/aux "$fixture/"
# Only a case-sensitive filesystem can represent both names at once.
if [[ ! -e docs/readme.md ]]; then
  touch docs/readme.md
  check_policy repo-case-conflicts
  mv docs/readme.md "$fixture/"
else
  print 'SKIP: case collision fixture requires a case-sensitive filesystem'
fi
check_policy

# The root configuration must load Supply Chain, not just the standalone tests.
mkdir -p .github/workflows
cat > .github/workflows/sample.yml <<'YAML'
on: push
jobs:
  sample:
    runs-on: ubuntu-latest
    steps:
      - uses: example/action@v1
YAML
check_policy actions-pinned
mv .github/workflows/sample.yml "$fixture/"
for entry rule in \
  bin/lint cli-lint-file bin/dotfiles cli-dotfiles-file bin/pre-push cli-pre-push-file \
  bin/mise-only-exec cli-mise-only-exec-file bin/mise-cli/sample cli-wrappers \
  AGENTS.md project-agents agent-config/AGENTS.md shared-agents \
  README.md repo-readme LICENSE repo-license docs/README.md docs-index \
  docs/agent-bootstrap.md agent-bootstrap .pi/extensions/dotfiles-context.ts pi-context-extension \
  config/mise/config.toml mise-config config/mise/development-tools.toml mise-tools \
  .codex/hooks.json codex-hooks-file THIRD_PARTY_NOTICES.md third-party-notices \
  "$adapter/UPSTREAM.txt" vendor-upstream "$adapter/vendor/LICENSE" vendor-license; do
  mv "$entry" "$fixture/removed"
  check_policy "$rule"
  mv "$fixture/removed" "$entry"
done
print -r -- '[指南](docs/missing.md)' > README.md
check_policy docs-links
print -r -- '[指南](docs/agent-bootstrap.md#失效)' > README.md
check_policy docs-fragments
print -r -- "$valid_link" > README.md
chmod -x bin/mise-cli/sample
check_policy cli-executable
chmod +x bin/mise-cli/sample
print 'exit 0' > bin/mise-cli/sample
check_policy cli-shebang
print -r -- '#!/bin/sh' > bin/mise-cli/sample
check_policy

for entry rule in AGENTS.md project-agent-sections agent-config/AGENTS.md shared-agent-sections; do
  mv "$entry" "$fixture/original"
  : > "$entry"
  check_policy "$rule"
  sed '/^## 修改範圍$/d; /^## 公私分離$/d' "$fixture/original" > "$entry"
  check_policy "$rule"
  if [[ $entry == agent-config/AGENTS.md ]]; then
    sed '/^## 最少知識原則$/d' "$fixture/original" > "$entry"
    check_policy "$rule"
  fi
  mv "$fixture/original" "$entry"
done
check_policy

mv .codex/hooks.json "$fixture/hooks.json"
for change in matcher timeout command type duplicate extra-event missing; do
  "$python_bin" -IB - "$fixture/hooks.json" "$change" > .codex/hooks.json <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as source:
    config = json.load(source)
group = config["hooks"]["SessionStart"][0]
commands = group["hooks"]
change = sys.argv[2]
if change == "matcher":
    group["matcher"] = ".*"
elif change == "timeout":
    commands[0]["timeout"] = 6
elif change == "command":
    commands[0]["command"] = "sample"
elif change == "type":
    commands[0]["type"] = "sample"
elif change == "missing":
    del config["hooks"]
elif change == "duplicate":
    commands.append(commands[0])
elif change == "extra-event":
    config["hooks"]["Stop"] = []
else:
    raise ValueError(change)
json.dump(config, sys.stdout)
PY
  check_policy codex-session-start
done
mv "$fixture/hooks.json" .codex/hooks.json
check_policy

mv config/mise/development-tools.toml "$fixture/valid-tools"
for field rule in \
  tools.skaffold mise-skaffold tools.uv mise-uv tools.pnpm mise-pnpm \
  tool_alias.pnpm.backend mise-pnpm-backend; do
  for value in '' '"wrong"' '["wrong"]' '{version = "wrong"}' 42; do
    awk -v key="$field" '$1 != key' "$fixture/valid-tools" > config/mise/development-tools.toml
    if [[ -n $value ]]; then
      print -r -- "$field = $value" >> config/mise/development-tools.toml
    fi
    check_policy "$rule"
  done
done
mv "$fixture/valid-tools" config/mise/development-tools.toml
check_policy

for shim in uv uvx pnpm pnpx; do
  print -r -- "settings.shims.exclude = [\"other\", \"$shim\"]" > config/mise/config.toml
  check_policy mise-required-shims
done
print 'settings.shims.exclude = []' > config/mise/config.toml
check_policy

mv "$adapter/UPSTREAM.txt" "$fixture/upstream"
for mutation rule in \
  's/volcengine/unrelated/' vendor-origin \
  's/^Commit:.*/Commit: 0123456/' vendor-revision \
  's/Apache-2.0/MIT/' vendor-license-id; do
  sed "$mutation" "$fixture/upstream" > "$adapter/UPSTREAM.txt"
  check_policy "$rule"
done
mv "$fixture/upstream" "$adapter/UPSTREAM.txt"

mv THIRD_PARTY_NOTICES.md "$fixture/notices"
for target rule in LICENSE notice-license-link UPSTREAM.txt notice-upstream-link \
  sample.mjs notice-vendor-files; do
  grep -Fv "$target" "$fixture/notices" > THIRD_PARTY_NOTICES.md
  check_policy "$rule"
done
sed 's|^- .*|<!-- & -->|' "$fixture/notices" > THIRD_PARTY_NOTICES.md
check_policy notice-visible
sed 's|^- .*|`&`|' "$fixture/notices" > THIRD_PARTY_NOTICES.md
check_policy notice-vendor-files
mv "$fixture/notices" THIRD_PARTY_NOTICES.md
check_policy

touch "$adapter/vendor/unlisted.mjs"
check_policy notice-vendor-files
mv "$adapter/vendor/unlisted.mjs" "$fixture/"

for entry missing invalid in \
  sources.md writing-skill-sources writing-skill-notice-link \
  third-party-notices.md writing-skill-notices writing-skill-mit; do
  mv "$writing/references/$entry" "$fixture/removed"
  check_policy "$missing"
  print 'Placeholder' > "$writing/references/$entry"
  check_policy "$invalid"
  mv "$fixture/removed" "$writing/references/$entry"
done
check_policy
mv "$writing/references/third-party-notices.md" "$fixture/complete"
sed '1,4d' "$fixture/complete" > "$writing/references/third-party-notices.md"
check_policy writing-skill-mit
mv "$fixture/complete" "$writing/references/third-party-notices.md"
check_policy
print -r -- '[Missing](absent.md)' >> agent-config/AGENTS.md
check_policy shared-agent-links
print 'PASS: alint repo, naming, Agent context, hooks, CLI, mise and third-party notices'
