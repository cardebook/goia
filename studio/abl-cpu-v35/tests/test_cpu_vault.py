import hashlib
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve().parents[1] / 'plugin/skills/model-vault/cpu_vault.py'

def load():
    spec = importlib.util.spec_from_file_location('cpu_vault', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

class VaultTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.data = b'a known model component' * 100
        self.src = self.root / 'upstream'
        self.src.write_bytes(self.data)
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.vault = load()

    def test_atomic_download_and_idempotent_reuse(self):
        out = self.root / 'cache' / 'model.bin'
        self.assertEqual(self.vault.ensure_file(self.src.as_uri(), out, self.sha), 'downloaded')
        self.assertEqual(out.read_bytes(), self.data)
        self.src.unlink()
        self.assertEqual(self.vault.ensure_file(self.src.as_uri(), out, self.sha), 'cached')

    def test_bad_hash_leaves_no_target(self):
        out = self.root / 'model.bin'
        with self.assertRaises(ValueError):
            self.vault.ensure_file(self.src.as_uri(), out, '0' * 64)
        self.assertFalse(out.exists())
        self.assertEqual(sorted(x.name for x in self.root.iterdir()), ['upstream'])

    def test_never_overwrites_bad_existing_file(self):
        out = self.root / 'model.bin'
        out.write_bytes(b'user data')
        with self.assertRaises(ValueError):
            self.vault.ensure_file(self.src.as_uri(), out, self.sha)
        self.assertEqual(out.read_bytes(), b'user data')

    def test_triposp_restore_config_and_weights(self):
        m = self.vault
        config = self.root / 'triposr_config.yaml'
        config.write_text('model: test\n')
        with mock.patch.object(m, 'TRIPOSR', {'url': self.src.as_uri(), 'sha256': self.sha}), \
             mock.patch.object(m, 'TRIPOSR_CONFIG', config):
            result = m.restore_triposr(self.root / 'weights')
        self.assertEqual((result / 'model.ckpt').read_bytes(), self.data)
        self.assertEqual((result / 'config.yaml').read_bytes(), config.read_bytes())

    def test_moss_verifies_all_files_and_preserves_structure(self):
        m = self.vault
        entries = {'MOSS-Audio-Tokenizer-Nano-ONNX/a.bin': self.sha,
                   'MOSS-TTS-Nano-100M-ONNX/b.bin': self.sha}
        with mock.patch.object(m, 'moss_entries', return_value=entries), \
             mock.patch.object(m, 'moss_url', return_value=self.src.as_uri()):
            m.restore_moss(self.root / 'models')
        for item in entries:
            self.assertEqual((self.root / 'models' / item).read_bytes(), self.data)

    def test_moss_rejects_path_traversal(self):
        with mock.patch.object(self.vault, 'moss_entries', return_value={'../evil': self.sha}):
            with self.assertRaises(ValueError):
                self.vault.restore_moss(self.root / 'models')
        self.assertFalse((self.root / 'evil').exists())

    def test_director_restores_missing_triposr_once(self):
        path = SCRIPT.parent.parent / 'director-forge' / 'forge3d.py'
        spec = importlib.util.spec_from_file_location('forge3d', path)
        director = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(director)
        cfg = {'skills_root': str(SCRIPT.parent.parent), 'triposr_weights': str(self.root / 'models')}
        with mock.patch.object(director.subprocess, 'run') as run:
            director.ensure_triposr_weights(cfg)
        args, kwargs = run.call_args
        self.assertEqual(args[0][-2:], ['triposr', str(self.root / 'models')])
        self.assertTrue(kwargs['check'])
        (self.root / 'models').mkdir()
        (self.root / 'models/model.ckpt').write_text('present')
        (self.root / 'models/config.yaml').write_text('present')
        with mock.patch.object(director.subprocess, 'run') as run:
            director.ensure_triposr_weights(cfg)
        run.assert_not_called()

    def test_director_respects_offline_setting(self):
        path = SCRIPT.parent.parent / 'director-forge' / 'forge3d.py'
        spec = importlib.util.spec_from_file_location('forge3d', path)
        director = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(director)
        cfg = {'skills_root': str(SCRIPT.parent.parent), 'triposr_weights': str(self.root / 'models'), 'auto_restore_cpu': False}
        with mock.patch.object(director.subprocess, 'run') as run:
            director.ensure_triposr_weights(cfg)
        run.assert_not_called()

    def test_image_director_restores_only_when_missing(self):
        path = SCRIPT.parent.parent / 'director-forge' / 'autonomous.py'
        spec = importlib.util.spec_from_file_location('autonomous', path)
        director = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(director)
        project = director.Project.__new__(director.Project)
        project.root = self.root
        project.cfg = {'skills_root': str(SCRIPT.parent.parent)}
        project.run = mock.Mock()
        weight = self.root / 'dream.gguf'
        project.ensure_cpu_model('dreamshaper', weight)
        self.assertEqual(project.run.call_args.args[0], 'restore_dreamshaper')
        project.run.reset_mock()
        weight.write_bytes(b'existing')
        project.ensure_cpu_model('dreamshaper', weight)
        project.run.assert_not_called()

    def test_moss_synthesis_requests_missing_model_restore(self):
        path = SCRIPT.parent.parent / 'voiceforge' / 'moss_clone.py'
        spec = importlib.util.spec_from_file_location('moss_clone', path)
        voice = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(voice)
        with mock.patch.object(voice.subprocess, 'run') as run:
            voice.ensure_moss_models(self.root / 'models', True)
        args, kwargs = run.call_args
        self.assertEqual(args[0][-2:], ['moss', str(self.root / 'models')])
        self.assertTrue(kwargs['check'])
        with mock.patch.object(voice.subprocess, 'run') as run:
            voice.ensure_moss_models(self.root / 'models', False)
        run.assert_not_called()

    def test_verified_source_restore(self):
        manifest = {'source': [{'path': 'tsr/system.py', 'sha256': self.sha, 'size': len(self.data)}]}
        with mock.patch.object(self.vault, 'source_manifest', return_value=manifest), \
             mock.patch.object(self.vault, 'source_url', return_value=self.src.as_uri()):
            self.vault.restore_triposr_source(self.root / 'repo')
        self.assertEqual((self.root / 'repo/tsr/system.py').read_bytes(), self.data)

    def test_source_rejects_escape(self):
        manifest = {'source': [{'path': '../escape', 'sha256': self.sha, 'size': len(self.data)}]}
        with mock.patch.object(self.vault, 'source_manifest', return_value=manifest):
            with self.assertRaises(ValueError):
                self.vault.restore_triposr_source(self.root / 'repo')

    def test_moss_wheels_use_pinned_metadata(self):
        item = {'filename': 'example-1.0-py3-none-any.whl', 'sha256': self.sha, 'size': len(self.data)}
        with mock.patch.object(self.vault, 'moss_wheels_manifest', return_value=[item]), \
             mock.patch.object(self.vault, 'pypi_wheel_url', return_value=self.src.as_uri()):
            self.vault.restore_moss_wheels(self.root / 'wheels')
        self.assertEqual((self.root / 'wheels' / item['filename']).read_bytes(), self.data)

    def test_runtime_install_refuses_an_unrelated_existing_venv(self):
        root = self.root / 'runtime'
        (root / 'venv').mkdir(parents=True)
        with self.assertRaises(FileExistsError):
            self.vault.setup_triposr(root)

    def test_director_auto_installs_in_configured_runtime(self):
        path = SCRIPT.parent.parent / 'director-forge' / 'forge3d.py'
        spec = importlib.util.spec_from_file_location('forge3d', path)
        director = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(director)
        cfg = {'skills_root': str(SCRIPT.parent.parent), 'triposr_runtime_root': str(self.root / 'runtime'),
               'triposr_python': str(self.root / 'missing-python'), 'triposr_repo': str(self.root / 'missing-source')}
        with mock.patch.object(director.subprocess, 'run') as run:
            director.ensure_triposr_runtime(cfg)
        self.assertEqual(run.call_args.args[0][-2:], ['setup-triposr', str(self.root / 'runtime')])
        self.assertEqual(cfg['triposr_python'], str(self.root / 'runtime/venv/bin/python'))
        self.assertEqual(cfg['triposr_repo'], str(self.root / 'runtime/source/TripoSR'))

    def test_image_director_restores_missing_runtime(self):
        path = SCRIPT.parent.parent / 'director-forge' / 'autonomous.py'
        spec = importlib.util.spec_from_file_location('autonomous', path)
        director = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(director)
        project = director.Project.__new__(director.Project)
        project.root = self.root
        project.cfg = {'skills_root': str(SCRIPT.parent.parent), 'sd_cli': str(self.root/'runtime/sd-cli'),
                       'imageforge_runtime_root': str(self.root/'runtime')}
        def restore(*args):
            runtime = self.root/'runtime'
            runtime.mkdir()
            (runtime/'ABL_RUNTIME.json').write_text('{"relative_executable": "sd-cli"}')
            (runtime/'sd-cli').write_text('fixture')
        project.run = mock.Mock(side_effect=restore)
        project.ensure_image_runtime()
        self.assertEqual(project.run.call_args.args[0], 'restore_image_runtime')
        self.assertEqual(project.cfg['sd_cli'], str(self.root/'runtime/sd-cli'))

    def test_restore_rigby_engine_and_reject_escape(self):
        manifest = {'commit':'a'*40, 'files':[{'path':'moteur/core.js', 'sha256':self.sha, 'size':len(self.data)}]}
        with mock.patch.object(self.vault, 'rigby_manifest', return_value=manifest), \
             mock.patch.object(self.vault, 'rigby_url', return_value=self.src.as_uri()):
            self.vault.restore_rigby(self.root / 'rigby')
        self.assertEqual((self.root/'rigby/moteur/core.js').read_bytes(), self.data)
        manifest['files'][0]['path'] = '../escape'
        with mock.patch.object(self.vault, 'rigby_manifest', return_value=manifest):
            with self.assertRaises(ValueError):
                self.vault.restore_rigby(self.root/'other')

    def test_director_restores_rigby_if_missing(self):
        path = SCRIPT.parent.parent / 'director-forge' / 'autonomous.py'
        spec = importlib.util.spec_from_file_location('autonomous', path)
        director = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(director)
        project = director.Project.__new__(director.Project)
        project.root = self.root
        project.cfg = {'skills_root': str(SCRIPT.parent.parent), 'rigby_studio': str(self.root/'rigby')}
        project.run = mock.Mock()
        project.ensure_rigby()
        self.assertEqual(project.run.call_args.args[0], 'restore_rigby')

    def test_supertonic_restores_verified_runtime(self):
        archive = self.root/'voice.tar.bz2'
        with tarfile.open(archive,'w:bz2') as tar:
            info = tarfile.TarInfo('./voice/runtime.data')
            info.size = len(self.data)
            tar.addfile(info, io.BytesIO(self.data))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        meta = {'url': archive.as_uri(), 'sha256': digest, 'size': archive.stat().st_size,
                'files': {'runtime.data': {'sha256': self.sha, 'size': len(self.data)}}}
        with mock.patch.object(self.vault, 'SUPERTONIC', meta):
            self.vault.restore_supertonic(self.root/'voice')
        self.assertEqual((self.root/'voice/runtime/runtime.data').read_bytes(), self.data)
        self.assertEqual(json.loads((self.root/'voice/SHA256.json').read_text()), {'runtime.data':self.sha})

    def test_supertonic_does_not_overwrite_existing_directory(self):
        dest = self.root/'voice'
        dest.mkdir()
        (dest/'existing').write_text('private')
        with self.assertRaises(FileExistsError):
            self.vault.restore_supertonic(dest)
        self.assertEqual((dest/'existing').read_text(), 'private')

    def test_director_restores_voice_runtime(self):
        path = SCRIPT.parent.parent / 'director-forge' / 'autonomous.py'
        spec = importlib.util.spec_from_file_location('autonomous', path)
        director = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(director)
        project = director.Project.__new__(director.Project)
        project.root = self.root
        project.cfg = {'skills_root': str(SCRIPT.parent.parent), 'voice_runtime': str(self.root/'voice')}
        project.run = mock.Mock()
        project.ensure_voice_runtime()
        self.assertEqual(project.run.call_args.args[0], 'restore_supertonic')

    def test_blender_installer_refuses_existing_folder(self):
        dest = self.root/'blender'
        dest.mkdir()
        with self.assertRaises(FileExistsError):
            self.vault.setup_blender(dest)

    def test_director_restores_blender_when_configured(self):
        path = SCRIPT.parent.parent / 'director-forge' / 'forge3d.py'
        spec = importlib.util.spec_from_file_location('forge3d', path)
        director = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(director)
        cfg = {'skills_root': str(SCRIPT.parent.parent), 'blender': str(self.root/'missing-blender'),
               'blender_runtime_root': str(self.root/'blender')}
        with mock.patch.object(director.subprocess, 'run') as run:
            director.ensure_blender(cfg)
        self.assertEqual(run.call_args.args[0][-2:], ['setup-blender', str(self.root/'blender')])
        self.assertEqual(cfg['blender'], str(self.root/'blender/blender'))

if __name__ == '__main__':
    unittest.main()
