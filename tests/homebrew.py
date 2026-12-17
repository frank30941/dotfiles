#!/usr/bin/env python3
import importlib.machinery
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import subprocess

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("brew_manager", str(ROOT / "bin/dotfiles-homebrew"))
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

class HomebrewTests(unittest.TestCase):
    def test_render_only_managed_categories(self):
        self.assertEqual(m.render({"system": ["git", "jq"], "bootstrap": ["mise"], "casks": ["ghostty"], "legacy": ["terraform"]}),
                         '# Generated from dotfiles Homebrew Nix manifest; do not edit.\nbrew "git"\nbrew "jq"\nbrew "mise"\ncask "ghostty"\n')
    def test_render_external_formula_without_tap_trust(self):
        manifest = {
            "system": [], "bootstrap": [], "casks": [],
            "external": [{
                "tap": "jundot/omlx", "url": "https://github.com/jundot/omlx",
                "formula": "omlx",
            }],
        }
        self.assertEqual(
            m.render(manifest).splitlines()[1:],
            ['tap "jundot/omlx", "https://github.com/jundot/omlx"',
             'brew "jundot/omlx/omlx"'],
        )

    def test_reject_external_source_mismatch(self):
        manifest = {
            "system": [], "bootstrap": [], "casks": [],
            "external": [{
                "tap": "jundot/omlx", "url": "https://github.com/other/repo",
                "formula": "omlx",
            }],
        }
        with self.assertRaises(ValueError):
            m.render(manifest)

    def test_reject_code_in_names(self):
        for name in ['x"; system("bad")', 'owner/tap/tool', '../bad', 'thing\nother', '-unsafe']:
            with self.assertRaises(ValueError):
                m.render({"system": [name], "bootstrap": [], "casks": []})
    def test_reject_duplicates(self):
        with self.assertRaises(ValueError):
            m.render({"system": ["mise"], "bootstrap": ["mise"], "casks": []})
    def test_environment_disables_automatic_mutation(self):
        with patch.dict(m.os.environ, {'HOMEBREW_BUNDLE_INSTALL_CLEANUP': '1', 'HOMEBREW_BUNDLE_FILE': '/bad'}):
            e=m.brew_environment()
        self.assertNotIn('HOMEBREW_BUNDLE_INSTALL_CLEANUP',e)
        self.assertNotIn('HOMEBREW_BUNDLE_FILE',e)
        self.assertEqual(e['HOMEBREW_NO_AUTO_UPDATE'],'1')
        self.assertEqual(e['HOMEBREW_NO_INSTALL_CLEANUP'],'1')
        self.assertEqual(e['HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK'],'1')
    def test_apply_satisfied_is_noop(self):
        with patch.object(m, 'run_brew', return_value=0) as call:
            self.assertEqual(m.reconcile(Path('/tmp/Brewfile'), True),0)
        self.assertEqual(call.call_count,1)
        self.assertEqual(call.call_args.args[0],['bundle','check','--no-upgrade','--file=/tmp/Brewfile'])
    def test_check_never_installs(self):
        with patch.object(m, 'run_brew', return_value=1) as call:
            self.assertEqual(m.reconcile(Path('/tmp/Brewfile'), False),1)
        self.assertEqual(call.call_count,1)
    def test_apply_installs_only_with_no_upgrade(self):
        with patch.object(m, 'run_brew', side_effect=[1,0,0]) as call:
            self.assertEqual(m.reconcile(Path('/tmp/Brewfile'), True),0)
        self.assertEqual(call.call_args_list[1].args[0],['bundle','install','--no-upgrade','--file=/tmp/Brewfile'])
        self.assertEqual(call.call_count,3)
    def test_no_install_on_abnormal_check(self):
        with patch.object(m, 'run_brew', return_value=2) as call:
            self.assertEqual(m.reconcile(Path('/tmp/Brewfile'), True),2)
        self.assertEqual(call.call_count,1)
if __name__ == '__main__': unittest.main()
