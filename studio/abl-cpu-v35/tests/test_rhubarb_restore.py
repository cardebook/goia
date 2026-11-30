"""Offline regression tests; mock restore is not a real Rhubarb inference."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
SKILLS=ROOT/'plugin'/'skills'
sys.path.insert(0,str(SKILLS/'director-forge'))
from autonomous import Project

class RhubarbTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.cache=self.root/'cache'
        self.skills=self.root/'skills'
        model=self.skills/'model-vault'
        model.mkdir(parents=True)
        self.expected={'sha256':'a'*64,'tag':'pinned-rhubarb'}
        (model/'MODELS.json').write_text(json.dumps({'portable_media':{'rhubarb':self.expected}}))
        self.p=Project(self.root/'project',{'skills_root':str(self.skills),'rhubarb':str(self.root/'missing'),'rhubarb_runtime_root':str(self.cache)},'test')
    def populate(self,relative='nested/rhubarb',**override):
        self.cache.mkdir(exist_ok=True)
        if relative=='nested/rhubarb':
            (self.cache/'nested').mkdir(exist_ok=True)
            (self.cache/relative).write_text('fixture')
        (self.cache/'ABL_RUNTIME.json').write_text(json.dumps({'engine':'rhubarb','relative_executable':relative,**self.expected,**override}))
    def test_existing_binary(self):
        path=self.root/'existing'
        path.write_text('fixture')
        self.p.cfg['rhubarb']=str(path)
        with patch.object(self.p,'run') as run:
            self.p.ensure_rhubarb_runtime()
            run.assert_not_called()
    def test_missing_restore(self):
        with patch.object(self.p,'run',side_effect=lambda *a,**k:self.populate()) as run:
            self.p.ensure_rhubarb_runtime()
            self.assertEqual(run.call_args.args[0],'restore_rhubarb_runtime')
            self.assertIn('--download',run.call_args.args[1])
            self.assertEqual(Path(self.p.cfg['rhubarb']),self.cache/'nested/rhubarb')
    def test_offline_managed_cache(self):
        self.populate()
        self.p.cfg['auto_restore_cpu']=False
        with patch.object(self.p,'run') as run:
            self.p.ensure_rhubarb_runtime()
            run.assert_not_called()
    def test_disabled_missing(self):
        self.p.cfg['auto_restore_cpu']=False
        with patch.object(self.p,'run') as run:
            with self.assertRaises(FileNotFoundError):self.p.ensure_rhubarb_runtime()
            run.assert_not_called()
    def test_wrong_manifest(self):
        self.populate(engine='wrong')
        with self.assertRaises(ValueError):self.p.ensure_rhubarb_runtime()
    def test_path_escape(self):
        (self.root/'rhubarb').write_text('fixture')
        self.populate('../rhubarb')
        with self.assertRaises(ValueError):self.p.ensure_rhubarb_runtime()
    def test_unmanaged_existing_directory(self):
        self.cache.mkdir()
        with patch.object(self.p,'run') as run:
            with self.assertRaises(FileNotFoundError):self.p.ensure_rhubarb_runtime()
            run.assert_not_called()
if __name__=='__main__':unittest.main(verbosity=2)
