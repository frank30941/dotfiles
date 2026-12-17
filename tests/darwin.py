#!/usr/bin/env python3
"""Evaluate the real Darwin configuration without activating or installing tools."""
import json
from pathlib import Path
import re
import runpy
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
manager = runpy.run_path(str(ROOT / 'bin/dotfiles'))
EXPRESSION = '''c: {
  inherit (c.homebrew) enable brewfile taps masApps;
  inherit (c.homebrew) enableBashIntegration enableZshIntegration enableFishIntegration;
  inherit (c.homebrew.onActivation) autoUpdate upgrade cleanup extraEnv;
  nixEnabled = c.nix.enable;
  pamEnabled = c.security.pam.services.sudo_local.enable;
  caCertsEnabled = c.security.pki.installCACerts;
  hostKeys = c.services.openssh.hostKeys;
  sshEnabled = c.services.openssh.enable;
  managedEtc = builtins.attrNames (builtins.removeAttrs c.environment.etc
    (builtins.filter (n: !c.environment.etc.${n}.enable) (builtins.attrNames c.environment.etc)));
  bashEnabled = c.programs.bash.enable;
  zshEnabled = c.programs.zsh.enable;
  primaryUser = c.system.primaryUser;
  hmIntegrated = c ? home-manager;
  packages = map (p: p.pname or p.name) c.environment.systemPackages;
  omlx = c.launchd.user.agents.dotfiles-omlx.serviceConfig.ProgramArguments;
  diskWatch = c.launchd.user.agents.dotfiles-disk-watch.serviceConfig;
}'''
def evaluate(source, target, expression):
    return json.loads(subprocess.check_output([
        manager['NIX'], 'eval', '--offline', '--json', '--no-update-lock-file', '--no-write-lock-file',
        f'path:{source}#{target}.config', '--apply', expression,
    ], text=True))


def check_account(source, account):
    hm = evaluate(source, 'homeConfigurations.local', 'c: { inherit (c.home) username homeDirectory; }')
    assert hm == account
    config = evaluate(source, 'darwinConfigurations.local', EXPRESSION)
    assert config['primaryUser'] == account['username']
    args = config['omlx']
    base = account['homeDirectory'] + '/.omlx'
    assert f'OMLX_BASE_PATH={base}' in args and f'OMLX_MODEL_DIR={base}/models' in args
    assert args[-1] == account['homeDirectory'] + '/Applications/oMLX.app'
    guard = shlex.split(args[2])
    assert guard[3] == account['username']
    assert guard[7] == base + '/models/Qwen3.8-27B-4bit/config.json'
    assert guard[11] == args[-1] and guard[-2:] == ['exec', '$@']
    return config


with manager['nix_source']() as source:
    c = check_account(source, manager['local_account']())
    other = {'username': 'fixture-user', 'homeDirectory': "/Volumes/Test Drive/User's Home"}
    (source / 'account.json').write_text(json.dumps(other))
    check_account(source, other)
print('PASS: Home Manager, Darwin and oMLX use the same local or synthetic account')
manifest = json.loads(subprocess.check_output([
    '/nix/var/nix/profiles/default/bin/nix-instantiate', '--eval', '--strict', '--json',
    str(ROOT / 'homebrew/manifest.nix'),
], text=True))
entries = [line.strip() for line in c['brewfile'].splitlines()
           if line.strip() and not line.lstrip().startswith('#')]
expected = [f'brew "{name}"' for name in manifest['system'] + manifest['bootstrap']]
expected += [f'cask "{name}"' for name in manifest['casks']]
for entry in manifest['external']:
    expected += [f'tap "{entry["tap"]}", "{entry["url"]}"', f'brew "{entry["tap"]}/{entry["formula"]}"']
assert sorted(entries) == sorted(expected), entries
assert c['enable']
assert not c['nixEnabled'] and not c['hmIntegrated']
assert not c['pamEnabled'] and not c['caCertsEnabled'] and not c['hostKeys']
assert c['sshEnabled'] is None
assert c['managedEtc'] == ['terminfo'], c['managedEtc']
assert not c['autoUpdate'] and not c['upgrade'] and c['cleanup'] == 'none'
assert len(c['taps']) == len(manifest['external']) and not c['masApps']
for key in ('enableBashIntegration', 'enableZshIntegration', 'enableFishIntegration',
            'bashEnabled', 'zshEnabled'):
    assert not c[key], key
for key in ('HOMEBREW_NO_ANALYTICS', 'HOMEBREW_NO_INSTALL_CLEANUP',
            'HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK'):
    assert c['extraEnv'][key] == '1', key
assert not any(re.match(r'^(nodejs|go|uv|pnpm)(-|$)', p) for p in c['packages']), c['packages']
print(f'PASS: Darwin Brewfile matches all {len(expected)} declared entries; no upgrade, cleanup, extra taps, HM or Nix daemon management')
job = c['diskWatch']
assert job['Label'] == 'org.nixos.dotfiles-disk-watch'
assert job['ProgramArguments'] == [
    '/usr/bin/perl', '-e', (ROOT / 'nix/modules/darwin/disk-watch.pl').read_bytes().decode(),
]
assert {key: value for key, value in job['StartCalendarInterval'].items() if value is not None} == {
    'Weekday': 1, 'Hour': 10, 'Minute': 0,
}
assert job['ProcessType'] == 'Background'
assert not job.get('RunAtLoad') and not job.get('KeepAlive')
print('PASS: Darwin declares the weekly background disk-watch LaunchAgent with the repo collector')
