import importlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
import unittest

try:
    forge3d = importlib.import_module('forge3d')
except ModuleNotFoundError as exc:
    if exc.name != 'forge3d':
        raise
    forge3d = None


class EnvironmentTests(unittest.TestCase):
    def test_supported_request_creates_a_bounded_scene_plan(self):
        self.assertIsNotNone(forge3d, '3D director is not implemented yet')
        plan = forge3d.plan_environment('Un parc avec des arbres et une allée')
        self.assertEqual(plan['preset'], 'park')
        self.assertEqual(plan['planner'], 'rules')

    def test_unknown_environment_is_rejected(self):
        with self.assertRaises(ValueError):
            forge3d.plan_environment('Un sous-marin dans les abysses')

    def test_natural_language_routing_does_not_substitute_a_video(self):
        self.assertTrue(forge3d.environment_requested('Crée un décor 3D western avec une rue'))
        self.assertFalse(forge3d.environment_requested('Une vidéo avec un personnage dans un décor western'))

    def test_specific_landmark_request_is_not_substituted_with_generic_scene(self):
        with self.assertRaises(ValueError):
            forge3d.plan_environment('Un décor fidèle du parc Foucaud à Gaillac')

    def test_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                forge3d.resolve_input(Path(tmp), '../secret.glb')

    def test_sf3d_is_explicit_and_requires_license(self):
        task = {'kind': 'image_to_3d', 'source': 'portrait.png', 'backend': 'sf3d'}
        self.assertEqual(forge3d.validate_task(task)['backend'], 'sf3d')
        with self.assertRaisesRegex(ValueError, 'licence'):
            forge3d.validate_backend(task, {})

    def test_unknown_3d_backend_is_rejected(self):
        with self.assertRaises(ValueError):
            forge3d.validate_task({'kind': 'image_to_3d', 'source': 'x.png', 'backend': 'pretend'})

    def test_triposr_texture_option_is_explicit(self):
        task = {'kind':'image_to_3d','source':'x.png','backend':'triposr','texture':True}
        self.assertTrue(forge3d.validate_task(task)['texture'])
        with self.assertRaises(ValueError):
            forge3d.validate_task({**task,'texture':'yes'})

    @unittest.skipUnless(shutil.which('blender'), 'Blender unavailable')
    def test_real_blender_environment_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = root / 'inputs'
            inputs.mkdir()
            config = {'blender': shutil.which('blender'), 'inputs_root': str(inputs),
                      'preview_width': 320, 'preview_height': 180, 'samples': 4}
            scene = root / 'scene'
            forge3d.execute({'kind': 'environment', 'request': 'Un parc avec arbres'}, config, scene)
            status = json.loads((scene / 'status.json').read_text())
            self.assertEqual(status['state'], 'COMPLETED')
            self.assertEqual(status['result']['path'], 'scene.glb')
            self.assertEqual(len(status['artifacts']), 4)
            for name in ('scene.glb', 'scene.blend', 'preview.png', 'report.json'):
                self.assertGreater((scene / name).stat().st_size, 100)
            self.assertEqual((scene / 'scene.glb').read_bytes()[:4], b'glTF')
            self.assertGreater(forge3d.check_glb(scene / 'scene.glb')['images'], 0,
                               'Le décor doit contenir ses textures')

            source = inputs / 'scene.glb'
            shutil.copyfile(scene / 'scene.glb', source)
            before = hashlib.sha256(source.read_bytes()).hexdigest()
            cleaned = root / 'cleaned'
            forge3d.execute({'kind': 'mesh_cleanup', 'source': 'scene.glb', 'smooth_shading': True,
                             'smooth_iterations': 1}, config, cleaned)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), before)
            clean_status = json.loads((cleaned / 'status.json').read_text())
            self.assertEqual(clean_status['state'], 'COMPLETED')
            report = json.loads((cleaned / 'report.json').read_text())
            self.assertGreater(report['before']['faces'], 0)
            self.assertGreater(report['after']['faces'], 0)
            self.assertTrue(report['smooth_shading'])
            self.assertEqual(report['smooth_iterations'],1)
            self.assertEqual((cleaned / 'asset.glb').read_bytes()[:4], b'glTF')

    @unittest.skipUnless(shutil.which('blender'), 'Blender unavailable')
    def test_preview_keeps_vertex_colors_from_glb(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'red.glb'
            script = root / 'fixture.py'
            script.write_text("""import bpy
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add()
o=bpy.context.object
a=o.data.color_attributes.new(name='Color',type='BYTE_COLOR',domain='CORNER')
for x in a.data: x.color=(1.0,0.02,0.02,1.0)
bpy.ops.export_scene.gltf(filepath=""" + repr(str(source)) + """,export_format='GLB')
""")
            subprocess.run([shutil.which('blender'), '--background', '--factory-startup', '--python', str(script)],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
            out = root / 'cleaned'
            forge3d.execute({'kind': 'mesh_cleanup', 'source': 'red.glb'},
                            {'inputs_root': str(root), 'blender': shutil.which('blender'),
                             'preview_width': 320, 'preview_height': 180, 'samples': 8}, out)
            pixels = Image.open(out / 'preview.png').convert('RGB').tobytes()
            self.assertGreater(sum(pixels[i] > 80 and pixels[i] > pixels[i+1]*1.5 and pixels[i] > pixels[i+2]*1.5
                                   for i in range(0,len(pixels),3)), 200)

    @unittest.skipUnless(shutil.which('blender'), 'Blender unavailable')
    def test_cleanup_keeps_embedded_texture_and_uv(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'textured.glb'; script=root/'texture_fixture.py'
            script.write_text("""import bpy
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add()
o=bpy.context.object
m=bpy.data.materials.new('paint'); m.use_nodes=True
i=bpy.data.images.new('swatch',width=2,height=2)
i.generated_color=(0.5,0.2,0.1,1.0)
n=m.node_tree.nodes.new('ShaderNodeTexImage'); n.image=i
m.node_tree.links.new(n.outputs['Color'],m.node_tree.nodes.get('Principled BSDF').inputs['Base Color'])
o.data.materials.append(m)
bpy.ops.export_scene.gltf(filepath="""+repr(str(source))+""",export_format='GLB')
""")
            subprocess.run([shutil.which('blender'),'--background','--factory-startup','--python',str(script)],
                           check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
            self.assertGreater(forge3d.check_glb(source)['images'],0)
            out=root/'cleaned'
            forge3d.execute({'kind':'mesh_cleanup','source':'textured.glb'},
                            {'inputs_root':str(root),'blender':shutil.which('blender'),
                             'preview_width':320,'preview_height':180,'samples':4},out)
            self.assertGreater(forge3d.check_glb(out/'asset.glb')['images'],0)
            report=json.loads((out/'report.json').read_text())
            self.assertGreater(report['after']['uv_layers'],0)

    @unittest.skipUnless(shutil.which('blender'), 'Blender unavailable')
    def test_unified_api_accepts_3d_and_returns_glb(self):
        with tempfile.TemporaryDirectory() as tmp:
            import socket
            root = Path(tmp)
            cfg = root / 'config.json'
            cfg.write_text(json.dumps({'blender': shutil.which('blender'), 'preview_width': 320,
                                       'preview_height': 180, 'samples': 4}))
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            token = 'example-test-token-long-enough-1234'
            env = {**os.environ, 'ABL_DIRECTOR_TOKEN': token}
            server = subprocess.Popen([sys.executable, 'studio_api.py', '--config', str(cfg), '--jobs',
                                       str(root / 'jobs'), '--port', str(port), '--accept-model-licenses'],
                                      cwd=Path(__file__).resolve().parent, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            url = f'http://127.0.0.1:{port}'
            headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
            try:
                for _ in range(60):
                    try:
                        with urllib.request.urlopen(urllib.request.Request(url+'/v1/health', headers=headers), timeout=2):
                            break
                    except OSError:
                        time.sleep(.1)
                payload = json.dumps({'task': {'kind': 'environment', 'request': 'un parc avec des arbres'}}).encode()
                with urllib.request.urlopen(urllib.request.Request(url+'/v1/jobs', data=payload, headers=headers), timeout=5) as response:
                    job_id = json.load(response)['id']
                for _ in range(300):
                    with urllib.request.urlopen(urllib.request.Request(url+'/v1/jobs/'+job_id, headers=headers), timeout=5) as response:
                        job = json.load(response)
                    if job['state'] in ('COMPLETED', 'BLOCKED'):
                        break
                    time.sleep(.1)
                self.assertEqual(job['state'], 'COMPLETED', job)
                with urllib.request.urlopen(urllib.request.Request(url+'/v1/jobs/'+job_id+'/result', headers=headers), timeout=5) as response:
                    self.assertEqual(response.read(4), b'glTF')
                with urllib.request.urlopen(urllib.request.Request(url+'/v1/jobs/'+job_id+'/artifacts/preview', headers=headers), timeout=5) as response:
                    self.assertEqual(response.read(8), b'\x89PNG\r\n\x1a\n')
            finally:
                server.terminate()
                server.wait(timeout=5)

    @unittest.skipUnless(shutil.which('blender'), 'Blender unavailable')
    def test_natural_language_entry_runs_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); cfg=root/'config.json'; out=root/'project'
            cfg.write_text(json.dumps({'blender':shutil.which('blender'),'preview_width':320,
                                       'preview_height':180,'samples':4}))
            result=subprocess.run([sys.executable,'music_director.py','Crée un décor 3D western avec une rue',
                                   '--config',str(cfg),'--output',str(out),'--accept-model-licenses'],
                                  cwd=Path(__file__).resolve().parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  text=True,timeout=90)
            self.assertEqual(result.returncode,0,result.stdout)
            self.assertEqual(json.loads((out/'status.json').read_text())['result']['path'],'scene.glb')

    @unittest.skipUnless(shutil.which('blender'), 'Blender unavailable')
    def test_rotated_western_buildings_keep_roofs_aligned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); out=root/'project'; normals=root/'normals.json'
            forge3d.execute({'kind':'environment','request':'Un décor western'},
                            {'blender':shutil.which('blender'),'preview_width':320,'preview_height':180,'samples':4},out)
            code=("import bpy,json; from mathutils import Vector; "
                  "v=[list(o.matrix_world.to_3x3() @ Vector((0,0,1))) for o in bpy.context.scene.objects if o.name.startswith('Roof slope')]; "
                  "open("+repr(str(normals))+",'w').write(json.dumps(v))")
            subprocess.run([shutil.which('blender'),'--background',str(out/'scene.blend'),'--python-expr',code],
                           check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
            values=json.loads(normals.read_text())
            self.assertGreaterEqual(len(values),2)
            self.assertTrue(all(abs(v[0])<.01 and abs(v[1])>.3 for v in values),values)


if __name__ == '__main__':
    unittest.main()
