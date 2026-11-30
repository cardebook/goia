"""Typed Blender worker for CPU environments and conservative mesh cleanup."""
import json
import math
from pathlib import Path
import random
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector


def material(name, rgb, roughness=0.75, metallic=0.0, pattern=None):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*rgb, 1)
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metallic
    if pattern:
        # Small deterministic baked images survive glTF export and require no external assets.
        size = 256
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
        rng = np.random.default_rng(sum((i+1)*ord(c) for i,c in enumerate(name)))
        grain = rng.normal(0, .035, (size,size)).astype(np.float32)
        if pattern == 'wood':
            grain += .07*np.sin(yy*95 + 2*np.sin(xx*14)) + .025*np.sin(yy*310)
        elif pattern == 'roof':
            grain += .04*np.sin(yy*90) + .025*np.sin(xx*45)
        elif pattern == 'foliage':
            grain += .08*np.sin(xx*40)*np.sin(yy*35)
        else:
            grain += .025*np.sin(xx*42)*np.cos(yy*38)
        rgba = np.empty((size,size,4), dtype=np.float32)
        for channel in range(3):
            rgba[:,:,channel] = np.clip(rgb[channel]*(1+grain), 0, 1)
        rgba[:,:,3] = 1
        img = bpy.data.images.new(name + ' texture', width=size, height=size, alpha=True)
        img.pixels.foreach_set(rgba.ravel())
        img.pack()
        tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
        tex.image = img
        mat.node_tree.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    return mat


def cube(name, location, scale, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new('Soft edges', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
        obj.modifiers.new('Weighted normals', 'WEIGHTED_NORMAL')
    return obj


def sphere(name, location, scale, mat, subdivisions=2):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdivisions, radius=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj


def trunk(name, pos, height, radius, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=radius, depth=height,
                                       location=(pos[0], pos[1], height / 2))
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)


def tree(x, y, factor, bark, foliage, rng):
    h = 2.7 * factor
    trunk('Tree trunk', (x, y), h, .15 * factor, bark)
    for i in range(3):
        sphere('Tree foliage', (x + (i-1)*.35*factor, y + rng.uniform(-.2, .2), h + .55*factor + i*.16*factor),
               (1.15*factor, .90*factor, 1.0*factor), foliage[i % len(foliage)])


def building(x, y, width, depth, h, wall, roof, glass, trim, western=False):
    cube('House', (x, y, h/2), (width, depth, h), wall, .05)
    # Two roof slopes; small bevels make highlights readable even at preview size.
    for sign in (-1, 1):
        part = cube('Roof slope', (x + sign*width*.25, y, h + width*.13),
                    (width*.58, depth+.35, .16), roof, .025)
        part.rotation_euler[1] = sign * .45
    face_y = y - depth/2 - .035
    cube('Door', (x, face_y, .75), (.85, .08, 1.5), trim, .025)
    for offset in (-.28, .28):
        for level in (1.1, 2.1):
            if level < h-.15:
                cube('Window frame', (x+offset*width, face_y, level), (.65, .09, .72), trim, .015)
                cube('Window glass', (x+offset*width, face_y-.055, level), (.49, .03, .54), glass, .01)
    if western:
        cube('Veranda', (x, face_y-.65, .08), (width+.25, 1.2, .16), trim, .025)
        cube('Veranda roof', (x, face_y-.65, 2.2), (width+.3, 1.3, .12), roof, .025)
        for dx in (-width*.43, width*.43):
            cube('Veranda post', (x+dx, face_y-1.15, 1.1), (.12, .12, 2.2), trim, .02)
        for z in (.3, .65, 1.0, 1.35, 1.7, 2.05, 2.4, 2.75):
            if z < h:
                cube('Wood siding', (x, face_y-.008, z), (width-.04, .025, .025), trim)
        cube('Shop sign', (x, face_y-.13, 2.45), (1.35, .12, .38), trim, .025)
        for z in (.04,.08,.12):
            cube('Porch step', (x, face_y-1.25-(.12-z), z), (width*.55, .22, .08), trim)


def make_environment(preset):
    rng = random.Random(20261130)
    grass = material('Grass', (.20,.34,.16), pattern='ground')
    sand = material('Ground', (.52,.37,.23) if preset == 'western' else (.36,.34,.30), pattern='ground')
    path = material('Path', (.54,.48,.37), pattern='ground')
    bark = material('Bark', (.20,.095,.045), pattern='wood')
    leaves = [material('Leaves '+str(i), c, pattern='foliage') for i,c in enumerate([(.12,.29,.12),(.18,.38,.15),(.25,.43,.18)])]
    roof = material('Roof', (.25,.12,.07), pattern='roof')
    wood = material('Wood', (.34,.18,.09), pattern='wood')
    glass = material('Glass', (.32,.56,.65), .22)
    walls = [material('Wall '+str(i), c, pattern='wood' if preset == 'western' else 'ground') for i,c in enumerate([(.68,.48,.29),(.54,.34,.20),(.71,.59,.43)])]
    cube('Terrain', (0,0,-.20), (22,22,.4), grass if preset == 'park' else sand)
    cube('Walkway', (0,0,.012), (3.0,22,.025), path)
    if preset == 'park':
        for side in (-1, 1):
            for y in (-8,-5,-2,1,4,7):
                tree(side*rng.uniform(3.4,7.2), y+rng.uniform(-.5,.5), rng.uniform(.8,1.2), bark, leaves, rng)
        building(0, 9, 3.8, 2.5, 3.0, walls[2], roof, glass, wood)
    else:
        for side in (-1, 1):
            for i,y in enumerate((-5,0,5)):
                previous = set(bpy.context.scene.objects)
                building(side*5.1, y, 3.5, 3.4, 3.1+rng.uniform(-.3,.4), walls[i], roof, glass, wood,
                         western=preset == 'western')
                # Orient shop fronts towards the street, not towards the camera.
                angle = -side * math.pi / 2
                center = Vector((side*5.1, y, 0))
                transform = Matrix.Translation(center) @ Matrix.Rotation(angle, 4, 'Z') @ Matrix.Translation(-center)
                for obj in set(bpy.context.scene.objects) - previous:
                    obj.matrix_world = transform @ obj.matrix_world
        if preset == 'street':
            for x,y in ((-2.8,-6),(2.8,3)):
                tree(x,y,.65,bark,leaves,rng)


def metrics(objects):
    totals = {'objects': 0, 'vertices': 0, 'faces': 0, 'boundary_edges': 0,
              'nonmanifold_edges': 0, 'uv_layers': 0, 'materials': 0}
    for obj in objects:
        if obj.type != 'MESH':
            continue
        mesh = obj.data
        totals['objects'] += 1
        totals['vertices'] += len(mesh.vertices)
        totals['faces'] += len(mesh.polygons)
        totals['uv_layers'] += len(mesh.uv_layers)
        totals['materials'] += len(mesh.materials)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        totals['boundary_edges'] += sum(e.is_boundary for e in bm.edges)
        totals['nonmanifold_edges'] += sum(not e.is_manifold for e in bm.edges)
        bm.free()
    return totals


def cleanup(objects, ratio, smooth_shading, smooth_iterations):
    for obj in objects:
        if obj.type != 'MESH':
            continue
        if obj.data.shape_keys or any(m.type == 'ARMATURE' for m in obj.modifiers):
            raise ValueError('Maillage animé ou riggé : nettoyage automatique refusé')
        mesh = obj.data
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.000001)
        bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=0.0000001)
        if bm.faces:
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        if smooth_iterations:
            bpy.context.view_layer.objects.active = obj
            obj.select_set(True)
            mod = obj.modifiers.new('Gentle surface smoothing', 'SMOOTH')
            mod.factor = .2
            mod.iterations = smooth_iterations
            bpy.ops.object.modifier_apply(modifier=mod.name)
            obj.select_set(False)
        if smooth_shading:
            for poly in mesh.polygons:
                poly.use_smooth = True
        if ratio < 1:
            bpy.context.view_layer.objects.active = obj
            obj.select_set(True)
            mod = obj.modifiers.new('Optional simplification', 'DECIMATE')
            mod.ratio = ratio
            bpy.ops.object.modifier_apply(modifier=mod.name)
            obj.select_set(False)


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def setup_camera(objects, environment):
    if environment:
        target = Vector((0, 1, .8))
        location = (14, -20, 14)
        lens = 40
    else:
        corners = [obj.matrix_world @ Vector(corner) for obj in objects if obj.type == 'MESH' for corner in obj.bound_box]
        if not corners:
            raise ValueError('Aucun maillage')
        low = Vector(tuple(min(p[i] for p in corners) for i in range(3)))
        high = Vector(tuple(max(p[i] for p in corners) for i in range(3)))
        target = (low + high) / 2
        radius = max((high-low).length / 2, .01)
        location = target + Vector((2.4, -3.5, 2.2)) * radius
        lens = 50
    bpy.ops.object.camera_add(location=location)
    camera = bpy.context.object
    camera.data.lens = lens
    point_at(camera, target)
    bpy.context.scene.camera = camera
    for location, power, size in [((4,-8,13), 1800, 8),((-9,-3,7), 900, 7),((2,8,10),1300,6)]:
        # Adapt light distance and strength to assets at arbitrary scales.
        loc = Vector(location) if environment else target + Vector(location) * (radius / 4)
        bpy.ops.object.light_add(type='AREA', location=loc)
        light = bpy.context.object
        light.data.energy = power if environment else power * (radius / 4) ** 2
        light.data.shape = 'DISK'
        light.data.size = size if environment else max(size * radius / 4, .05)
        point_at(light, target)
    world = bpy.context.scene.world
    world.color = (.2,.2,.2)


def setup_vertex_colors(objects):
    # glTF permits vertex colors without a material; Cycles needs a node to show them.
    for obj in objects:
        if obj.type != 'MESH' or obj.data.materials or not obj.data.color_attributes.active_color:
            continue
        mat = material('Vertex color preview', (1, 1, 1))
        node = mat.node_tree.nodes.new('ShaderNodeVertexColor')
        node.layer_name = obj.data.color_attributes.active_color.name
        mat.node_tree.links.new(node.outputs['Color'], mat.node_tree.nodes.get('Principled BSDF').inputs['Base Color'])
        obj.data.materials.append(mat)


def main():
    task = json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_text(encoding='utf-8'))
    root = Path(task['root'])
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    environment = task['kind'] == 'environment'
    if environment:
        make_environment(task['plan']['preset'])
        meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        before = after = metrics(meshes)
    else:
        bpy.ops.import_scene.gltf(filepath=task['source'])
        imported = list(bpy.context.scene.objects)
        if any(o.type == 'ARMATURE' or o.animation_data for o in imported):
            raise ValueError('Scène animée ou riggée : nettoyage automatique refusé')
        meshes = [o for o in imported if o.type == 'MESH']
        if not meshes:
            raise ValueError('GLB sans maillage')
        before = metrics(meshes)
        cleanup(meshes, task['ratio'], task['smooth_shading'], task['smooth_iterations'])
        after = metrics(meshes)
    if not after['faces']:
        raise ValueError('Nettoyage : le résultat est vide')
    bpy.ops.object.select_all(action='DESELECT')
    for obj in meshes:
        obj.select_set(True)
    output = root / ('scene.glb' if environment else 'asset.glb')
    bpy.ops.export_scene.gltf(filepath=str(output), export_format='GLB', use_selection=True)
    setup_vertex_colors(meshes)
    setup_camera(meshes, environment)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = task['samples']
    # Some CPU-only Blender builds omit OpenImageDenoise entirely.
    scene.cycles.use_denoising = False
    scene.render.resolution_x = task['width']
    scene.render.resolution_y = task['height']
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = str(root / 'preview.png')
    bpy.ops.wm.save_as_mainfile(filepath=str(root / 'scene.blend'))
    bpy.ops.render.render(write_still=True)
    report = {'kind': task['kind'], 'device': 'CPU', 'before': before, 'after': after,
              'ratio': task['ratio'], 'smooth_shading': task['smooth_shading'],
              'smooth_iterations': task['smooth_iterations'], 'preset': task.get('plan'),
              'limitations': ['Ne crée pas de détails manquants', 'Ne garantit pas une topologie fermée ou une qualité artistique',
                              'Contrôler textures et apparence après export']}
    (root / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
