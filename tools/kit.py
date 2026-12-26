"""kit.py - modelling, light-baking and export helpers for build_models.py.

Runs inside Blender. Models are authored in Blender's axes (z up, the front of
a thing faces -y) and written out in the game's (y up, front faces +z).

Every model becomes one mesh with no image textures: colour, roughness,
metalness and soft contact shading are stored on the vertices.
"""
import json
import math
import random
import struct

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree


def srgb(h):
    return ((h >> 16 & 255) / 255, (h >> 8 & 255) / 255, (h & 255) / 255)


def mix(a, b, t):
    t = min(1.0, max(0.0, t))
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def fbm(p, scale, seed=0.0):
    return noise.fractal(Vector((p[0] * scale + seed, p[1] * scale, p[2] * scale)), 1.0, 2.0, 3)


# ------------------------------------------------------------------- finishes
class Finish:
    """What a part is made of. tint(co, normal) may vary the colour over it."""

    def __init__(self, color, rough=0.6, metal=0.0, wear=0.05, wear_scale=9.0, tint=None):
        self.color = srgb(color) if isinstance(color, int) else color
        self.rough, self.metal = rough, metal
        self.wear, self.wear_scale, self.tint = wear, wear_scale, tint

    def at(self, co, no):
        c = self.tint(co, no) if self.tint else self.color
        k = 1 + fbm(co, self.wear_scale) * self.wear
        return tuple(min(1.0, max(0.0, v * k)) for v in c)


STEEL = Finish(0xc6cccd, 0.3, 0.6, 0.03)
DARK_STEEL = Finish(0x6c7579, 0.45, 0.45, 0.04)
RUBBER = Finish(0x2a2c2d, 0.85, 0, 0.06)
PLASTIC = Finish(0xd9dad4, 0.5, 0, 0.025)


# ------------------------------------------------------------------- scene
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def link(mesh, name='part'):
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def evaluated(ob):
    """A plain mesh copy of an object with its modifiers applied."""
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
    me.transform(ob.matrix_world)
    return me


def bake(ob):
    me = evaluated(ob)
    name = ob.name
    bpy.data.objects.remove(ob)
    return link(me, name)


def smooth(ob, angle=None):
    me = ob.data
    for p in me.polygons:
        p.use_smooth = True
    if angle is not None:
        me.set_sharp_from_angle(angle=math.radians(angle))
    return ob


def modify(ob, kind, **settings):
    m = ob.modifiers.new(kind, kind)
    for k, v in settings.items():
        setattr(m, k, v)
    return m


def place(ob, loc=(0, 0, 0), rot=(0, 0, 0)):
    ob.data.transform(Matrix.Translation(loc) @ Matrix.Rotation(rot[2], 4, 'Z')
                      @ Matrix.Rotation(rot[1], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X'))
    return ob


def copy(ob, matrix=None):
    c = link(ob.data.copy(), ob.name)
    if matrix is not None:
        c.data.transform(matrix)
        if matrix.determinant() < 0:
            c.data.flip_normals()
    return c


MIRROR_X = Matrix.Scale(-1, 4, (1, 0, 0))


# ------------------------------------------------------------------- shapes
def from_pydata(verts, faces, name='part'):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.validate()
    return link(me, name)


def box(size, loc=(0, 0, 0), bevel=0.004, segs=2, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, min(size) * 0.49), segments=segs,
                        profile=0.5, affect='EDGES', clamp_overlap=True)
    me = bpy.data.meshes.new('box')
    bm.to_mesh(me)
    bm.free()
    ob = smooth(link(me, 'box'), 40 if segs < 2 else None)
    if bevel and segs >= 2:
        weighted(ob)
    return place(ob, loc, rot)


def weighted(ob):
    """Keep big faces flat-looking and let the bevels carry the curve."""
    modify(ob, 'WEIGHTED_NORMAL', keep_sharp=True, weight=90)
    return ob


def lathe(profile, seg=24, loc=(0, 0, 0), rot=(0, 0, 0), sharp=40):
    """profile: [(radius, height), ...] from bottom to top."""
    verts, faces, rows = [], [], []
    for r, z in profile:
        if r < 1e-6:
            rows.append([len(verts)])
            verts.append((0, 0, z))
        else:
            rows.append(list(range(len(verts), len(verts) + seg)))
            verts += [(math.cos(i / seg * math.tau) * r, math.sin(i / seg * math.tau) * r, z) for i in range(seg)]
    for a, b in zip(rows, rows[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                faces.append((a[0], b[j], b[i]))
            elif len(b) == 1:
                faces.append((a[i], a[j], b[0]))
            else:
                faces.append((a[i], a[j], b[j], b[i]))
    return place(smooth(from_pydata(verts, faces, 'lathe'), sharp), loc, rot)


def cylinder(r, h, loc=(0, 0, 0), rot=(0, 0, 0), seg=16, bevel=0.002):
    b = min(bevel, r * 0.4, h * 0.4)
    return lathe([(0, -h / 2), (r - b, -h / 2), (r, -h / 2 + b), (r, h / 2 - b), (r - b, h / 2), (0, h / 2)],
                 seg, loc, rot, 50)


def _fillet(pts, bend, n):
    out = [Vector(pts[0])]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        a, b, c = Vector(a), Vector(b), Vector(c)
        u, v = (a - b), (c - b)
        r = min(bend, u.length * 0.49, v.length * 0.49)
        if r < 1e-4 or u.angle(v) > math.pi - 0.02:
            out.append(b)
            continue
        p, q = b + u.normalized() * r, b + v.normalized() * r
        for i in range(n + 1):
            t = i / n
            out.append(p.lerp(b, t).lerp(b.lerp(q, t), t))
    out.append(Vector(pts[-1]))
    return out


def tube(pts, r, bend=0.04, seg=8, bend_segs=4, closed=False, flat=1.0, caps=True):
    """A bent metal tube through the given points."""
    if closed:
        pts = [Vector(p) for p in pts]
        start = (pts[0] + pts[-1]) / 2
        path = _fillet([start, *pts, start], bend, bend_segs)[:-1]
    else:
        path = _fillet(pts, bend, bend_segs)
    n = len(path)
    tan = []
    for i in range(n):
        a = path[(i - 1) % n] if closed or i else path[0]
        b = path[(i + 1) % n] if closed or i < n - 1 else path[-1]
        tan.append((b - a).normalized())
    up = Vector((0, 0, 1)) if abs(tan[0].z) < 0.9 else Vector((0, 1, 0))
    side = tan[0].cross(up).normalized()
    verts, faces = [], []
    for i in range(n):
        if i:
            side = (tan[i - 1].rotation_difference(tan[i]) @ side)
            side = (side - tan[i] * side.dot(tan[i])).normalized()
        nrm = side.cross(tan[i])
        for k in range(seg):
            a = k / seg * math.tau
            verts.append(path[i] + side * math.cos(a) * r + nrm * math.sin(a) * r * flat)
    for i in range(n if closed else n - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg
            j = (i + 1) % n
            faces.append((a, b, j * seg + (k + 1) % seg, j * seg + k))
    if not closed and caps:
        faces += [tuple(reversed(range(seg))), tuple(range((n - 1) * seg, n * seg))]
    ob = from_pydata(verts, faces, 'tube')
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    return smooth(ob, 50)


def softbox(size, r, n=(8, 8, 3), loc=(0, 0, 0), rot=(0, 0, 0), crown=0.0, shape=None):
    """An upholstered block: rounded by r all over, swollen by crown on top."""
    hx, hy, hz = (s / 2 for s in size)
    bm = bmesh.new()
    seen = {}

    def vert(u, v, w):
        key = (round(u, 5), round(v, 5), round(w, 5))
        if key not in seen:
            p = Vector((u * hx, v * hy, w * hz))
            q = Vector((max(-hx + r, min(hx - r, p.x)), max(-hy + r, min(hy - r, p.y)), max(-hz + r, min(hz - r, p.z))))
            d = p - q
            if d.length > 1e-9:
                p = q + d.normalized() * r
            if w > 0:
                p.z += crown * (1 - abs(u) ** 2.5) * (1 - abs(v) ** 2.5) * w
            if shape:
                p = Vector(shape(p, u, v, w))
            seen[key] = bm.verts.new(p)
        return seen[key]

    def spread(k):                     # crowd the divisions towards the edges, where the rounding is
        g = [-1 + 2 * i / k for i in range(k + 1)]
        return [math.copysign(1 - (1 - abs(t)) ** 1.5, t) for t in g]
    gu, gv, gw = spread(n[0]), spread(n[1]), spread(n[2])
    for s in (-1, 1):
        for A, B, f in ((gu, gv, lambda a, b: (a, b, s)), (gv, gw, lambda a, b: (s, a, b)), (gw, gu, lambda a, b: (b, s, a))):
            for a0, a1 in zip(A, A[1:]):
                for b0, b1 in zip(B, B[1:]):
                    q = [vert(*f(a0, b0)), vert(*f(a1, b0)), vert(*f(a1, b1)), vert(*f(a0, b1))]
                    bm.faces.new(q if s > 0 else q[::-1])
    me = bpy.data.meshes.new('soft')
    bm.to_mesh(me)
    bm.free()
    return place(smooth(link(me, 'soft')), loc, rot)


def grid(fn, nu, nv, name='grid'):
    """A sheet of nu x nv quads; fn(u, v) with u, v in 0..1 gives the points."""
    verts = [fn(i / nu, j / nv) for j in range(nv + 1) for i in range(nu + 1)]
    w = nu + 1
    faces = [(j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i) for j in range(nv) for i in range(nu)]
    return smooth(from_pydata(verts, faces, name))


# ------------------------------------------------------------------- cloth
def solid(ob, gap=0.004, friction=30):
    m = modify(ob, 'COLLISION')
    ob.collision.thickness_outer = gap
    ob.collision.cloth_friction = friction
    return m


def drape(ob, frames, pin=None, self_collide=False, pressure=0.0, stiffness=15, bending=0.5, mass=0.3,
          quality=8, gap=0.004, damping=5.0, shrink=0.0, gravity=1.0):
    """Drop a sheet of cloth onto whatever is solid and keep where it lands."""
    m = modify(ob, 'CLOTH')
    s, c = m.settings, m.collision_settings
    s.quality, s.mass = quality, mass
    s.tension_stiffness = s.compression_stiffness = stiffness
    s.shear_stiffness, s.bending_stiffness = stiffness / 3, bending
    s.tension_damping = s.compression_damping = damping
    s.air_damping = 2
    s.shrink_min = shrink
    s.effector_weights.gravity = gravity
    if pressure:
        s.use_pressure = True
        s.uniform_pressure_force = pressure
    if pin:
        g = ob.vertex_groups.new(name='pin')
        for i, w in pin.items():
            g.add([i], w, 'REPLACE')
        s.vertex_group_mass = 'pin'
    c.use_collision, c.collision_quality, c.distance_min = True, 4, gap
    c.use_self_collision, c.self_distance_min = self_collide, gap
    m.point_cache.frame_start, m.point_cache.frame_end = 1, frames
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, frames
    for f in range(1, frames + 1):
        scene.frame_set(f)
    return bake(ob)


# ------------------------------------------------------------------- signed distance modelling
class Clay:
    """Smoothly blended solids on a voxel grid, for bodies."""

    def __init__(self, lo, hi, voxel):
        self.lo, self.v = np.array(lo, float), voxel
        self.n = np.ceil((np.array(hi) - self.lo) / voxel).astype(int) + 1
        ax = [self.lo[i] + np.arange(self.n[i]) * voxel for i in range(3)]
        self.X, self.Y, self.Z = np.meshgrid(*ax, indexing='ij', sparse=True)
        self.d = np.full(self.n, 9.0, np.float32)

    # A solid is (its corner, its opposite corner, a distance function), so that
    # adding one only touches the part of the grid it can reach.
    def cone(self, a, b, ra, rb, stop=None):
        """A capsule whose radius changes from ra to rb; stop cuts it off square."""
        a, b = np.array(a, float), np.array(b, float)
        ba, r = b - a, max(ra, rb)
        L = max(1e-9, math.sqrt(ba @ ba))

        def f(X, Y, Z):
            px, py, pz = X - a[0], Y - a[1], Z - a[2]
            along = px * ba[0] + py * ba[1] + pz * ba[2]
            t = np.clip(along / (L * L), 0, 1)
            d = np.sqrt((px - ba[0] * t) ** 2 + (py - ba[1] * t) ** 2 + (pz - ba[2] * t) ** 2) - (ra + (rb - ra) * t)
            return d if stop is None else np.maximum(d, along / L - stop)
        return np.minimum(a, b) - r, np.maximum(a, b) + r, f

    def egg(self, c, r):
        c, r = np.array(c, float), np.array(r, float)

        def f(X, Y, Z):
            k0 = np.sqrt(((X - c[0]) / r[0]) ** 2 + ((Y - c[1]) / r[1]) ** 2 + ((Z - c[2]) / r[2]) ** 2)
            k1 = np.sqrt(((X - c[0]) / r[0] ** 2) ** 2 + ((Y - c[1]) / r[1] ** 2) ** 2 + ((Z - c[2]) / r[2] ** 2) ** 2)
            return k0 * (k0 - 1) / np.maximum(k1, 1e-6)
        return c - r, c + r, f

    def _near(self, solid, k):
        lo, hi, f = solid
        i0 = np.clip(np.floor((np.array(lo) - k - self.lo) / self.v).astype(int) - 2, 0, self.n - 1)
        i1 = np.clip(np.ceil((np.array(hi) + k - self.lo) / self.v).astype(int) + 3, 1, self.n)
        x, y, z = (slice(p, q) for p, q in zip(i0, i1))
        return (x, y, z), f(self.X[x], self.Y[:, y], self.Z[:, :, z])

    def add(self, solid, k=0.02):
        at, d = self._near(solid, k)
        h = np.maximum(k - np.abs(self.d[at] - d), 0) / k
        self.d[at] = np.minimum(self.d[at], d) - h * h * k / 4
        return self

    def cut(self, solid, k=0.02):
        at, d = self._near(solid, k)
        h = np.maximum(k - np.abs(self.d[at] + d), 0) / k
        self.d[at] = np.maximum(self.d[at], -d) + h * h * k / 4
        return self

    def mesh(self, name='clay', iso=0.0):
        import openvdb
        g = openvdb.FloatGrid(background=1.0)
        g.copyFromArray(np.minimum(self.d - iso, 1.0))
        pts, quads = g.convertToQuads(isovalue=0.0)
        verts = self.lo + np.asarray(pts, float) * self.v
        ob = from_pydata(verts, [tuple(int(i) for i in q) for q in quads], name)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(ob.data)
        bm.free()
        return smooth(ob)


# ------------------------------------------------------------------- a finished model
class Model:
    def __init__(self, name, double=False, shadow=True):
        self.name, self.double, self.shadow = name, double, shadow
        self.parts = []                 # (object, finish, how much of it to keep up close / far away)

    def add(self, ob, finish, near=1.0, far=0.35):
        self.parts.append((ob, finish, near, far))
        return ob

    def _gather(self, level):
        pos, nor, col, face = [], [], [], []
        base = 0
        for ob, fin, near, far in self.parts:
            keep = near if level == 0 else near * far
            if keep <= 0:
                continue
            m = None
            if keep < 0.999:
                m = modify(ob, 'DECIMATE', ratio=keep)
                while len(ob.modifiers) > 1 and ob.modifiers[0] != m:
                    bpy.context.view_layer.objects.active = ob
                    ob.modifiers.move(len(ob.modifiers) - 1, 0)
                    m = ob.modifiers[0]
            me = evaluated(ob)
            if m:
                ob.modifiers.remove(m)
            me.calc_loop_triangles()
            vs = [v.co.copy() for v in me.vertices]
            ns = me.corner_normals
            cache = {}
            for tri in me.loop_triangles:
                f = []
                for li, vi in zip(tri.loops, tri.vertices):
                    n = ns[li].vector
                    key = (vi, round(n.x, 2), round(n.y, 2), round(n.z, 2))
                    if key not in cache:
                        cache[key] = base + len(cache)
                        pos.append(vs[vi])
                        nor.append(n.copy())
                        col.append((*fin.at(vs[vi], n), fin.rough, fin.metal))
                    f.append(cache[key])
                face.append(f)
            base += len(cache)
            bpy.data.meshes.remove(me)
        return pos, nor, col, face

    def _rays(self, n):
        random.seed(7)
        out = []
        for i in range(n):              # cosine-weighted, evenly spread
            r, a = math.sqrt((i + 0.5) / n), i * 2.399963
            out.append(Vector((r * math.cos(a), r * math.sin(a), math.sqrt(max(0, 1 - r * r)))))
        return out

    def _occlusion(self, tree, p, n, rays, reach, floor):
        q = Vector((0, 0, 1)).rotation_difference(n)
        o = p + n * 0.003
        dark = 0.0
        for r in rays:
            d = q @ r
            hit = tree.ray_cast(o, d, reach)
            far = hit[3] if hit[0] is not None else reach
            if floor and d.z < -1e-4:
                far = min(far, max(0.0, o.z / -d.z))
            dark += (1 - far / reach) ** 1.5 if far < reach else 0
        return 1 - dark / len(rays)

    def build(self):
        self.levels = []
        rays = self._rays(56)
        for level in (0, 1):
            pos, nor, col, face = self._gather(level)
            tree = BVHTree.FromPolygons(pos, face)
            if level == 0:
                self.tree, self.pos = tree, pos
            out = []
            for p, n, c in zip(pos, nor, col):
                k = self._occlusion(tree, p, n, rays, 0.35, True)
                if self.double:         # thin things are lit from either side
                    k = max(k, self._occlusion(tree, p, -n, rays[::2], 0.35, True))
                k = 0.22 + 0.78 * k
                out.append((c[0] * k, c[1] * k, c[2] * k, c[3], c[4]))
            self.levels.append((np.array(pos, np.float32).reshape(-1, 3), np.array(nor, np.float32).reshape(-1, 3),
                                np.array(out, np.float32).reshape(-1, 5), np.array(face, np.uint32).reshape(-1, 3)))
        if self.shadow:
            self._floor()
        print('MODEL', self.name, 'reach %.2f' % max(abs(c) for p in self.pos for c in p[:2]), [(len(l[0]), len(l[3])) for l in self.levels], flush=True)
        return self

    def _floor(self):
        """How dark the floor under it is, as a small greyscale picture."""
        P, N, rays = np.array(self.pos), 40, self._rays(72)
        pad = 0.3
        lo, hi = P.min(0)[:2] - pad, P.max(0)[:2] + pad
        img = np.zeros((N, N), np.float32)
        for j in range(N):
            for i in range(N):
                x, y = lo[0] + (i + 0.5) / N * (hi[0] - lo[0]), lo[1] + (j + 0.5) / N * (hi[1] - lo[1])
                edge = min(i, j, N - 1 - i, N - 1 - j) / 5
                img[j, i] = (1 - self._occlusion(self.tree, Vector((x, y, 0.0)), Vector((0, 0, 1)), rays, 1.1, False)) * min(1, edge)
        for _ in range(2):
            p = np.pad(img, 1, mode='edge')
            img = (p[1:-1, 1:-1] * 4 + (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) * 2
                   + p[:-2, :-2] + p[:-2, 2:] + p[2:, :-2] + p[2:, 2:]) / 16
        img[0] = img[-1] = img[:, 0] = img[:, -1] = 0
        self.floor = (lo, hi, img)


# ------------------------------------------------------------------- export
def export(models, path):
    """[u32 header length][json header][data]; see src/models.js for the reader."""
    blob, head = bytearray(), {}

    def put(a):
        while len(blob) % 4:
            blob.append(0)
        at = len(blob)
        blob.extend(a.tobytes())
        return at
    for m in models:
        e = {'double': m.double, 'lods': []}
        for pos, nor, col, idx in m.levels:
            # Blender (x, y, z) -> game (x, z, -y)
            p = pos[:, [0, 2, 1]] * [1, 1, -1]
            n = nor[:, [0, 2, 1]] * [1, 1, -1]
            lo, size = p.min(0), float((p.max(0) - p.min(0)).max())
            q = np.zeros((len(p), 4), np.uint16)
            q[:, :3] = np.round((p - lo) / size * 65535)
            nm = np.zeros((len(p), 4), np.int8)
            nm[:, :3] = np.round(n * 127)
            nm[:, 3] = np.round(col[:, 4] * 127)                 # metalness rides with the normal
            c = np.round(np.clip(col[:, :4], 0, 1) * 255).astype(np.uint8)   # roughness rides with the colour
            e['lods'].append({'verts': len(p), 'tris': len(idx), 'lo': [round(float(v), 5) for v in lo], 'size': round(size, 5),
                              'pos': put(q), 'nor': put(nm), 'col': put(c), 'idx': put(idx.astype(np.uint16).ravel())})
        if m.shadow:
            lo, hi, img = m.floor
            N = img.shape[0]
            # rows run towards +z in the game, which is -y here
            e['shadow'] = {'n': N, 'x0': float(lo[0]), 'x1': float(hi[0]), 'z0': float(-hi[1]), 'z1': float(-lo[1]),
                           'at': put(np.round(np.clip(img[::-1], 0, 1) * 255).astype(np.uint8))}
        head[m.name] = e
    h = json.dumps(head, separators=(',', ':')).encode()
    h += b' ' * (-len(h) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<I', len(h)) + h + bytes(blob))
    print('WROTE', path, 4 + len(h) + len(blob), 'bytes', flush=True)
