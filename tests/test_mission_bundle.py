"""Verify an output directory can be safely reused for another mission."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.preparer_mission_collaborative import _install_bundle, prepare, read_current_bundle, _exclusive_writer


class BundleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / 'result'
        self.out.mkdir()
        self.old = {'plan-enseignant.json':'old', 'cartes.json':'old', 'cartes-impression.html':'old'}
        self.new = {'plan-enseignant.json':'new', 'cartes.json':'new'}
        _install_bundle(self.out, self.old)

    def test_install_error_restores_all_old_files(self):
        rename = Path.replace
        def fail_plan(path, target):
            if path.name == 'plan-enseignant.json' and path.parent.name == '.ekole-preparation':
                raise OSError('échec de remplacement simulé')
            return rename(path, target)
        with patch.object(Path, 'replace', fail_plan), self.assertRaises(OSError):
            _install_bundle(self.out, self.new)
        self.assertEqual({p.name:p.read_text(encoding='utf8') for p in self.out.iterdir() if p.is_file() and p.name != 'courant.json'}, self.old)

    def test_no_stale_html_and_unrelated_files_untouched(self):
        note = self.out / 'note.txt'
        note.write_text('note', encoding='utf8')
        _install_bundle(self.out, self.new)
        self.assertEqual({p.name:p.read_text(encoding='utf8') for p in self.out.iterdir() if p.is_file() and p.name != 'courant.json'},
                         {**self.new, 'note.txt':'note'})

    def test_existing_recovery_directory_prevents_writes(self):
        (self.out / '.ekole-preparation').mkdir()
        with self.assertRaises(FileExistsError):
            _install_bundle(self.out, self.new)
        for name in self.old:
            self.assertEqual((self.out/name).read_text(encoding='utf8'), 'old')

    def test_missing_kamel_does_not_mix_missions(self):
        base = Path(__file__).resolve().parents[2]
        candidates = (base.parent/'Kamel'/'Kamel', base/'Kamel')
        kamel = next((p for p in candidates if p.is_dir()), None)
        if not kamel or not all((base/n).is_dir() for n in ('Kontexte','Kompose')):
            self.skipTest('Dépôts voisins de préparation indisponibles')
        args = dict(kontexte=base/'Kontexte', kompose=base/'Kompose', out=self.out)
        prepare(**args, mission_id='fete-sorciere', kamel=kamel)
        before = {p.name:p.read_bytes() for p in self.out.iterdir() if p.is_file() and p.name != 'courant.json'}
        with self.assertRaises(ValueError):
            prepare(**args, mission_id='randonnee-a-velo', kamel=self.out/'absent')
        self.assertEqual({p.name:p.read_bytes() for p in self.out.iterdir() if p.is_file() and p.name != 'courant.json'}, before)
        prepare(**args, mission_id='randonnee-a-velo')
        self.assertFalse((self.out/'cartes-impression.html').exists())
        for name in self.new:
            self.assertEqual(json.loads((self.out/name).read_bytes())['mission_ref'], 'randonnee-a-velo')

    def test_snapshot_valid_during_update_and_on_pointer_failure(self):
        before = (self.out / 'courant.json').read_bytes()
        replace = Path.replace
        def fail_commit(path, target):
            if path.name == 'courant.json':
                self.assertEqual(read_current_bundle(self.out)['cartes.json'], b'old')
                self.assertEqual((self.out / 'cartes.json').read_bytes(), b'new')
                raise OSError('commit interrompu')
            return replace(path, target)
        with patch.object(Path, 'replace', fail_commit), self.assertRaises(OSError):
            _install_bundle(self.out, self.new)
        self.assertEqual(before, (self.out / 'courant.json').read_bytes())
        self.assertEqual(read_current_bundle(self.out), {k:b'old' for k in self.old})

    def test_hard_exit_during_legacy_upgrade_and_retry(self):
        legacy = self.out / 'legacy'
        legacy.mkdir()
        for k, v in self.old.items():
            (legacy/k).write_text(v, encoding='utf8')
        self._kill_before_plan(legacy)
        self.assertEqual(read_current_bundle(legacy), {k:b'old' for k in self.old})
        _install_bundle(legacy, self.new)
        self.assertEqual(read_current_bundle(legacy), {k:b'new' for k in self.new})
        self.assertFalse((legacy/'cartes-impression.html').exists())

    def test_first_preparation_interrupted_and_retried(self):
        target = self.out / 'first'
        self._kill_before_plan(target)
        with self.assertRaises(FileNotFoundError):
            read_current_bundle(target)
        _install_bundle(target, self.old)
        self.assertEqual(read_current_bundle(target), {k:b'old' for k in self.old})

    def test_first_preparation_interrupted_and_modified(self):
        target = self.out / 'first'
        self._kill_before_plan(target)
        (target/'cartes.json').write_bytes(b'external')
        with self.assertRaises(ValueError):
            _install_bundle(target, self.old)
        self.assertEqual((target/'cartes.json').read_bytes(), b'external')

    def _kill_before_plan(self, legacy):
        script = """
import os, sys
from pathlib import Path
from tools.preparer_mission_collaborative import _install_bundle
replace = Path.replace
def interrupt(path, target):
    if path.name == 'plan-enseignant.json':
        os._exit(72)
    return replace(path, target)
Path.replace = interrupt
_install_bundle(Path(sys.argv[1]), {'plan-enseignant.json':'new','cartes.json':'new'})
"""
        status = subprocess.run([sys.executable, '-B', '-c', script, str(legacy)],
                                cwd=Path(__file__).resolve().parents[1], timeout=15)
        self.assertEqual(status.returncode, 72)

    def test_second_writer_cannot_change_pointer(self):
        with _exclusive_writer(self.out / '.ekole-generations'), self.assertRaises(OSError):
            _install_bundle(self.out, self.new)
        self.assertEqual(read_current_bundle(self.out), {k:b'old' for k in self.old})

    def test_hash_mismatch_never_falls_back_to_mirror(self):
        ref = json.loads((self.out / 'courant.json').read_bytes())
        path = self.out / '.ekole-generations' / ref['generation'] / 'cartes.json'
        path.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            read_current_bundle(self.out)
        with self.assertRaises(ValueError):
            _install_bundle(self.out, self.new)
