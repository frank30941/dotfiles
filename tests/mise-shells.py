"""Controlled shell integration; does not load private .zshrc or install packages."""
from pathlib import Path
import os, subprocess, tempfile
h=Path.home(); root=h/'.dotfiles'
def check(flags, code, cwd, expected):
 p=subprocess.run(['/bin/zsh',flags,code],cwd=cwd,text=True,capture_output=True,env={**os.environ,'MISE_TRUSTED_CONFIG_PATHS':str(cwd),'MISE_AUTO_INSTALL':'0'})
 assert p.returncode==0,(flags,p.stderr,p.stdout)
 for fragment in expected: assert fragment in p.stdout,(flags,fragment,p.stdout)
 assert '/nix/store/' not in p.stdout,p.stdout
 return p.stdout
modes={'-c':'','-lc':'','-fic':f'source {root}/shell/zshenv; source {root}/shell/mise-interactive.zsh; '}
cmd='command -v uv uvx pnpm pnpx; uv --version; uvx --version; pnpm --version'
for flags,setup in modes.items():
 check(flags,setup+cmd,h,['uv 0.13.7','uvx 0.13.7','10.34.10'])
print('PASS: global versions and four executable paths in noninteractive/login/controlled interactive shells')
with tempfile.TemporaryDirectory(prefix='dotfiles-mise-test-') as d:
 p=Path(d);(p/'mise.toml').write_text('[tools]\nuv = "0.12.1"\npnpm = "10.33.2"\n')
 for flags,setup in modes.items():
  check(flags,setup+cmd,p,['uv 0.12.1','uvx 0.12.1','10.33.2'])
 print('PASS: project overrides for uv/uvx/pnpm across all three shell modes')
 # npm-backed pnpm must use the caller-selected Node, not an embedded executable.
 bindir=p/'bin';bindir.mkdir();n=bindir/'node';n.write_text('#!/bin/sh\nprintf "CALLER_NODE\\n"\n');n.chmod(0o755)
 for tool in ('pnpm', 'pnpx'):
  binary=subprocess.check_output(['/opt/homebrew/bin/mise','which',tool],cwd=h,text=True).strip()
  q=subprocess.run([binary,'--version'],text=True,capture_output=True,env={**os.environ,'PATH':str(bindir)+':/usr/bin:/bin'})
  assert q.returncode==0 and q.stdout.strip()=='CALLER_NODE',(tool,q.stdout,q.stderr)
 print('PASS: pnpm/pnpx launchers use caller-selected Node (stubbed, offline)')
