"""Render the finished models, exactly as exported, to look them over."""
import math

import bpy
import numpy as np
from mathutils import Vector


def _material(double):
    m = bpy.data.materials.new('game')
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n['Principled BSDF']
    c = n.new('ShaderNodeVertexColor'); c.layer_name = 'Col'
    l.new(c.outputs['Color'], b.inputs['Base Color'])
    a = n.new('ShaderNodeVertexColor'); a.layer_name = 'RM'
    s = n.new('ShaderNodeSeparateColor')
    l.new(a.outputs['Color'], s.inputs['Color'])
    l.new(s.outputs[0], b.inputs['Roughness']); l.new(s.outputs[1], b.inputs['Metallic'])
    m.use_backface_culling = not double
    return m


def render(models, path, views, level=0, size=(1400, 900), spacing=1.5):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.view_settings.view_transform = 'AgX'
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.75, 0.8, 0.8, 1)
    w.node_tree.nodes['Background'].inputs[1].default_value = 0.45
    x = 0
    for m in models:
        pos, nor, col, idx = m.levels[level]
        me = bpy.data.meshes.new(m.name)
        me.from_pydata(pos.tolist(), [], idx.tolist())
        lin = np.where(col[:, :3] <= 0.04045, col[:, :3] / 12.92, ((col[:, :3] + 0.055) / 1.055) ** 2.4)
        a = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
        a.data.foreach_set('color', np.c_[lin, np.ones(len(lin))].ravel().astype(np.float32))
        a = me.color_attributes.new('RM', 'FLOAT_COLOR', 'POINT')
        a.data.foreach_set('color', np.c_[col[:, 3], col[:, 4], np.zeros(len(lin)), np.ones(len(lin))].ravel().astype(np.float32))
        for p in me.polygons:
            p.use_smooth = True
        me.normals_split_custom_set_from_vertices(nor.tolist())
        me.materials.append(_material(m.double))
        ob = bpy.data.objects.new(m.name, me)
        ob.location.x = x
        x += spacing
        sc.collection.objects.link(ob)
    bpy.ops.mesh.primitive_plane_add(size=30)
    fm = bpy.data.materials.new('floor'); fm.use_nodes = True
    fm.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.5, 0.52, 0.51, 1)
    bpy.context.object.data.materials.append(fm)
    for loc, e in (((1.5, -2.5, 3), 90), ((-2.5, 1, 2.8), 45)):
        ld = bpy.data.lights.new('l', 'AREA'); ld.energy = e; ld.size = 1.4
        lo = bpy.data.objects.new('l', ld); lo.location = Vector(loc) + Vector(((len(models) - 1) * spacing / 2, 0, 0))
        lo.rotation_euler = (Vector(((len(models) - 1) * spacing / 2, 0, 0.6)) - lo.location).to_track_quat('-Z', 'Y').to_euler()
        sc.collection.objects.link(lo)
    cd = bpy.data.cameras.new('c'); cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam
    for i, (eye, at, lens) in enumerate(views):
        cd.lens = lens
        cam.location = eye
        cam.rotation_euler = (Vector(at) - Vector(eye)).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = f'{path}_{i}.png'
        bpy.ops.render.render(write_still=True)
