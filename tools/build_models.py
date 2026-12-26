"""Build every furniture model for the game and write assets/models.bin.

    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
        -P tools/build_models.py -- [--only chair,bed] [--preview DIR]

With --only, nothing is exported: it is for looking at work in progress.
"""
import argparse
import math
import pathlib
import pickle
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import bpy                                                    # noqa: E402
from mathutils import Matrix, Vector, noise                   # noqa: E402

import kit as K                                               # noqa: E402
from kit import DARK_STEEL, PLASTIC, RUBBER, STEEL, Finish, Model, mix, smoothstep, srgb   # noqa: E402

BUILD = {}


def model(fn):
    BUILD[fn.__name__] = fn
    return fn


# ------------------------------------------------------------------- chair
@model
def chair():
    """A stacking visitor's chair: bent tube, two vinyl pads, a lot of waiting."""
    m = Model('chair')
    vinyl, dark = srgb(0x4a8785), srgb(0x2f5f5e)

    def worn(co, no):                       # paler and shinier where people have sat
        sat = math.exp(-((co.x / 0.15) ** 2 + ((co.y + 0.02) / 0.15) ** 2)) * smoothstep(0.45, 0.5, co.z) * max(0, no.z)
        return mix(vinyl, srgb(0x6b9c98), sat * 0.5)
    pad = Finish(vinyl, 0.42, 0, 0.07, 14, worn)
    trim = Finish(dark, 0.5)
    shell = Finish(0x3a4145, 0.7)

    for s in (-1, 1):
        x = 0.222 * s
        m.add(K.tube([(x, -0.215, 0.012), (x, -0.185, 0.425), (x, 0.16, 0.41), (x, 0.24, 0.012)], 0.0115, 0.05, 10), STEEL)
        m.add(K.tube([(x, 0.10, 0.40), (x, 0.185, 0.43), (x, 0.262, 0.83)], 0.0115, 0.07, 10, 5), STEEL)
        for y in (-0.216, 0.241):
            m.add(K.lathe([(0, 0), (0.015, 0), (0.016, 0.004), (0.0145, 0.03), (0.012, 0.032)], 12, (x, y, 0)), RUBBER)
    m.add(K.tube([(-0.222, -0.15, 0.417), (0.222, -0.15, 0.417)], 0.009, seg=8), STEEL)
    m.add(K.tube([(-0.222, 0.13, 0.404), (0.222, 0.13, 0.404)], 0.009, seg=8), STEEL)

    def seat(p, u, v, w):                   # falls away at the front, dished in the middle
        front = smoothstep(-0.1, -1.0, v)
        dish = 0.012 * math.exp(-((u / 0.55) ** 2 + ((v - 0.1) / 0.6) ** 2) * 1.5) if w > 0 else 0
        return (p.x * (1 - 0.05 * smoothstep(0, 1, v)), p.y, p.z - 0.02 * front ** 2 - dish)
    m.add(K.softbox((0.465, 0.45, 0.06), 0.026, (14, 14, 5), (0, -0.01, 0.459), (math.radians(-2), 0, 0), 0.012, seat), pad, far=0.4)
    m.add(K.softbox((0.43, 0.41, 0.014), 0.006, (6, 6, 2), (0, -0.005, 0.427), (math.radians(-2), 0, 0)), shell, far=0.5)

    def back(p, u, v, w):                   # curves round whoever is sitting there
        return (p.x, p.y, p.z + 0.028 * (u * u) + (0.006 * math.cos(v * math.pi) if w > 0 else 0))
    tilt = math.radians(90 - 11)
    at = (0, 0.215, 0.715)
    m.add(K.softbox((0.45, 0.32, 0.045), 0.02, (14, 10, 5), at, (tilt, 0, 0), 0.01, back), pad, far=0.4)
    m.add(K.softbox((0.425, 0.295, 0.012), 0.005, (8, 6, 2), (0, 0.241, 0.72), (tilt, 0, 0), 0, back), shell, far=0.5)

    # welted seams
    a, b, z = 0.226, 0.218, 0.462
    m.add(K.tube([(-a, -b + 0.0, z - 0.016), (a, -b, z - 0.016), (a * 0.96, b - 0.02, z - 0.006), (-a * 0.96, b - 0.02, z - 0.006)],
                 0.0035, 0.03, 5, 4, True), trim, far=0)
    for y in (-0.055, 0.055):               # stitched channels across the back
        c, s = math.cos(tilt), math.sin(tilt)
        pts = []
        for i in range(9):
            u = -0.93 + 1.86 * i / 8
            h = 0.0225 + 0.028 * u * u + 0.010 * (1 - abs(u) ** 2.5) + 0.003
            pts.append((u * 0.225, at[1] + y * c - h * s, at[2] + y * s + h * c))
        m.add(K.tube(pts, 0.0022, 0.01, 5, 1), trim, far=0)
    return m


def topple(m, name, turn, rest=None):
    """The same thing, lying where it fell, still coloured as it was upright.
    rest: how far to lift it; left out, its lowest point touches the floor."""
    m.name = name
    if rest is None:
        rest = -min((turn @ v.co).z for part in m.parts for v in part[0].data.vertices)
    turn = Matrix.Translation((0, 0, rest)) @ turn
    back = turn.inverted()

    def was(fin):
        return Finish(fin.color, fin.rough, fin.metal, 0, 1, lambda co, no: fin.at(back @ co, back.to_3x3() @ no))
    for ob, *_ in m.parts:
        ob.data.transform(turn)
    m.parts = [(ob, was(fin), near, far) for ob, fin, near, far in m.parts]


@model
def chair_fallen():
    m = chair()
    topple(m, 'chair_fallen', Matrix.Rotation(math.radians(90), 4, 'Y') @ Matrix.Translation((0, 0, -0.4)))
    return m


# ------------------------------------------------------------------- wheelchair
@model
def wheelchair():
    m = Model('wheelchair', double=True)
    frame = Finish(0xa9b2b5, 0.33, 0.6, 0.03)
    sling = Finish(0x27323a, 0.62, 0, 0.1, 12)
    armpad = Finish(0x202426, 0.55, 0, 0.05)
    R = 0.30
    for s in (-1, 1):
        x = 0.215 * s
        # side frame: push handle, back post, seat rail, front post, footrest hanger
        m.add(K.tube([(x, 0.36, 0.895), (x, 0.235, 0.90), (x, 0.2, 0.5), (x, 0.2, 0.16)], 0.0115, 0.05, 8), frame)
        m.add(K.tube([(x, 0.2, 0.49), (x, -0.25, 0.51), (x, -0.27, 0.15)], 0.0115, 0.04, 8), frame)
        m.add(K.tube([(x, 0.2, 0.18), (x, -0.27, 0.18)], 0.0105, seg=8), frame)
        m.add(K.tube([(x, 0.2, 0.7), (x, -0.13, 0.7), (x, -0.16, 0.505)], 0.0105, 0.05, 8), frame)
        m.add(K.softbox((0.045, 0.28, 0.028), 0.012, (4, 8, 3), (x, 0.03, 0.722)), armpad)
        m.add(K.tube([(x, 0.255, 0.899), (x, 0.375, 0.894)], 0.0165, seg=10), RUBBER)
        m.add(K.box((0.003, 0.29, 0.15), (x + 0.004 * s, 0.03, 0.6), 0.001, 1), Finish(0x4b565b, 0.6), far=1)
        # footrest
        m.add(K.tube([(x, -0.25, 0.505), (x * 0.95, -0.33, 0.44), (x * 0.9, -0.42, 0.13), (x * 0.9, -0.43, 0.075)], 0.010, 0.05, 8), frame)
        m.add(K.box((0.15, 0.13, 0.012), (x * 0.52, -0.455, 0.08), 0.005, 2, (math.radians(-10), 0, 0)), Finish(0x33393c, 0.6), far=1)
        # big wheel, very slightly cambered
        wheel = []
        ring = lambda r, t, seg, rnd: K.tube([(0, math.cos(i / seg * math.tau) * r, math.sin(i / seg * math.tau) * r)
                                              for i in range(seg)], t, 0.05, rnd, 1, True)
        wheel.append((ring(R - 0.012, 0.0135, 26, 8), RUBBER, 0.4))
        wheel.append((ring(R - 0.031, 0.0075, 26, 6), STEEL, 0.4))
        handrim = ring(R - 0.045, 0.0065, 26, 6)
        K.place(handrim, (0.045, 0, 0))
        wheel.append((handrim, STEEL, 0.4))
        for i in range(6):
            a = i / 6 * math.tau + 0.2
            p = Vector((0, math.cos(a), math.sin(a)))
            wheel.append((K.tube([p * (R - 0.04), p * (R - 0.045) + Vector((0.045, 0, 0))], 0.0035, seg=5), STEEL, 0))
        hub = K.cylinder(0.024, 0.06, (0, 0, 0), (0, math.pi / 2, 0), 14)
        wheel.append((hub, DARK_STEEL, 0.6))
        for i in range(20):
            a = i / 20 * math.tau
            off = a + (0.32 if i % 2 else -0.32)
            side = 0.022 if i % 4 < 2 else -0.022
            wheel.append((K.tube([(side, math.cos(off) * 0.022, math.sin(off) * 0.022), (0, math.cos(a) * (R - 0.036), math.sin(a) * (R - 0.036))],
                                 0.0014, seg=3, caps=False), STEEL, 1 if i % 2 == 0 else 0))
        T = Matrix.Translation((0.262 * s, 0.17, R)) @ (Matrix.Identity(4) if s > 0 else K.MIRROR_X)
        for ob, fin, far in wheel:
            ob.data.transform(T)
            if s < 0:
                ob.data.flip_normals()
            m.add(ob, fin, far=far)
        # castor
        swing = 0.35 * s
        cx, cy = x, -0.255
        d = Vector((math.sin(swing), math.cos(swing), 0)) * 0.045
        c = Vector((cx, cy, 0.065)) + d
        q = (0, math.pi / 2, math.pi / 2 - swing + math.pi / 2)
        m.add(K.lathe([(0.02, -0.013), (0.058, -0.014), (0.065, -0.007), (0.065, 0.007), (0.058, 0.014), (0.02, 0.013)], 18, c, q), RUBBER, far=0.5)
        m.add(K.cylinder(0.03, 0.03, c, q, 12), PLASTIC, far=0.5)
        side = Vector((math.cos(swing), -math.sin(swing), 0)) * 0.021
        for k in (-1, 1):
            m.add(K.tube([c + side * k, Vector((cx, cy, 0.145)) + side * k * 0.7], 0.0055, seg=5), frame, far=0)
        m.add(K.cylinder(0.016, 0.03, (cx, cy, 0.15), seg=10), DARK_STEEL, far=0.5)
    # crossed braces under the seat
    for s in (-1, 1):
        m.add(K.tube([(-0.2 * s, 0.05 + 0.012 * s, 0.19), (0.2 * s, 0.05 + 0.012 * s, 0.485)], 0.0095, seg=8), frame)
    # sagging sling seat and back
    m.add(K.grid(lambda u, v: ((u - 0.5) * 0.44, -0.25 + v * 0.42, 0.523 - v * 0.018 - 0.045 * (1 - (2 * u - 1) ** 2) * (0.6 + 0.4 * math.sin(v * math.pi))), 12, 8), sling)
    m.add(K.grid(lambda u, v: ((u - 0.5) * 0.44, 0.19 + v * 0.03 + 0.045 * (1 - (2 * u - 1) ** 2) * (0.5 + 0.5 * math.sin(v * math.pi)), 0.5 + v * 0.38), 12, 8), sling)
    for z in (0.875, 0.515):
        m.add(K.tube([((i / 6 - 0.5) * 0.44, 0.19 + (z - 0.5) / 0.38 * 0.03 + 0.024 * (1 - (i / 3 - 1) ** 2), z) for i in range(7)], 0.004, 0.02, 5, 1), sling, far=0)
    return m


# ------------------------------------------------------------------- beds
SHEET = Finish(0xdfe5e4, 0.85, 0, 0.05, 7)
PILLOW = Finish(0xe6e9e6, 0.88, 0, 0.05, 9)
BLANKET = srgb(0x86a8a3)


def castor(m, x, y, r, turn, brake=True):
    c = Vector((x, y, r)) + Vector((math.sin(turn), math.cos(turn), 0)) * r * 0.45
    q = (0, math.pi / 2, math.pi - turn)
    t = r * 0.24
    m.add(K.lathe([(r * 0.55, -t), (r * 0.9, -t), (r, -t * 0.5), (r, t * 0.5), (r * 0.9, t), (r * 0.55, t)], 20, c, q), RUBBER, far=0.5)
    m.add(K.cylinder(r * 0.58, t * 1.7, c, q, 14), PLASTIC, far=0.5)
    side = Vector((math.cos(turn), -math.sin(turn), 0)) * (t + 0.006)
    for k in (-1, 1):
        m.add(K.tube([c + side * k, Vector((x, y, r * 2 + 0.02)) + side * k * 0.8], r * 0.13, seg=6), DARK_STEEL, far=0.4)
    m.add(K.cylinder(r * 0.42, 0.03, (x, y, r * 2 + 0.028), seg=12), DARK_STEEL, far=0.5)
    if brake:
        b = c - Vector((math.sin(turn), math.cos(turn), 0)) * r * -1.05
        m.add(K.box((0.045, 0.05, 0.008), (b.x, b.y, r * 1.55), 0.003, 1, (0.35, 0, -turn)), Finish(0xa8433c, 0.5), far=0)


def pillow(loc, turn, size=(0.62, 0.40), tip=0.0):
    """Two squares of cotton, sewn together and blown up."""
    nx, ny = 26, 18
    verts, faces = [], []
    ids = {}
    for side in (0, 1):
        for j in range(ny + 1):
            for i in range(nx + 1):
                rim = i in (0, nx) or j in (0, ny)
                if side and rim:
                    ids[side, i, j] = ids[0, i, j]
                    continue
                ids[side, i, j] = len(verts)
                u, v = i / nx * 2 - 1, j / ny * 2 - 1
                h = 0.035 * (1 - u ** 4) * (1 - v ** 4) * (1 if side else -1)
                verts.append((u * size[0] / 2, v * size[1] / 2, h))
        for j in range(ny):
            for i in range(nx):
                f = [ids[side, i, j], ids[side, i + 1, j], ids[side, i + 1, j + 1], ids[side, i, j + 1]]
                faces.append(f if side else f[::-1])
    ob = K.smooth(K.from_pydata(verts, faces, 'pillow'))
    ob = K.drape(ob, 40, pressure=2.6, stiffness=25, bending=0.05, mass=0.25, shrink=-0.05, gravity=0)
    for v in ob.data.vertices:              # its own weight: flat underneath, fuller on top
        v.co.z = v.co.z * 0.45 if v.co.z < 0 else v.co.z * 0.95
    low = min(v.co.z for v in ob.data.vertices)
    K.modify(ob, 'SUBSURF', levels=1, render_levels=1)
    ob = K.bake(ob)
    return K.place(K.place(ob, (0, 0, -low)), loc, (tip, 0, turn))


def bedding(m, w, length, top, rumpled, blanket_len):
    """Mattress, pillow and a blanket that has actually been dropped on them."""
    hy = length / 2
    mat = K.softbox((w, length, 0.14), 0.035, (12, 24, 4), (0, 0, top - 0.07), crown=0.008)
    K.solid(mat)
    pil = pillow((0.03 if rumpled else 0, hy - 0.27, top - 0.004), 0.22 if rumpled else 0.0)
    if rumpled:                             # the shape of a head
        for v in pil.data.vertices:
            d = ((v.co.x - 0.0) / 0.13) ** 2 + ((v.co.y - (hy - 0.27)) / 0.12) ** 2
            if v.co.z > top + 0.03:
                v.co.z -= 0.04 * math.exp(-d)
    K.solid(pil)
    nu, nv = 52, 58
    W, L = w + 0.52, blanket_len
    y0 = -hy + 0.02
    fold = 0.24

    def start(u, v):
        x, y = (u - 0.5) * W, y0 + v * L
        z = top + 0.03
        if rumpled:
            k = smoothstep(0.35, 1.0, v)       # flung towards one side of the foot of the bed
            y -= k * 0.42 * (0.35 + u) + 0.05 * math.sin(u * 5 + 1) * k
            x += 0.16 * k * (1 - u) + 0.05
            z += 0.05 + k * (0.09 * math.sin(v * 27 + u * 4) + 0.07 * math.sin(u * 13 - v * 9) + 0.1)
        else:
            z += 0.012 * math.sin(u * 9 + v * 3) * math.sin(v * 11)
        return (x, y, z)
    bl = K.grid(start, nu, nv, 'blanket')
    uv = [(i / nu, j / nv) for j in range(nv + 1) for i in range(nu + 1)]
    bl = K.drape(bl, 75 if rumpled else 55, self_collide=rumpled, stiffness=12, bending=0.6 if rumpled else 1.2,
                 mass=0.45, gap=0.006)
    # the sheet turned down over the top edge, and the blanket's thickness
    tone = {}
    me = bl.data
    for i, v in enumerate(me.vertices):
        u, t = uv[i]
        turned = smoothstep(1 - fold / L - 0.012, 1 - fold / L, t)
        if turned > 0:
            v.co += v.normal * 0.008 * turned * (1 if v.normal.z > -0.2 else 0)
        tone[i] = turned
    tree = K.BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
    polys = [tuple(p.vertices) for p in me.polygons]

    def cloth(co, no):
        hit = tree.find_nearest(co)
        t = sum(tone[i] for i in polys[hit[2]]) / 4
        i = polys[hit[2]][0]
        weave = 0.03 * math.sin(uv[i][1] * L / 0.052 * math.pi) if t < 0.5 else 0
        c = mix(BLANKET, srgb(0xdfe5e4), 1 if t > 0.5 else 0)
        return tuple(x * (1 + weave) for x in c)
    K.modify(bl, 'SUBSURF', levels=1, render_levels=1)
    K.modify(bl, 'SOLIDIFY', thickness=0.007, offset=1)
    bl = K.bake(bl)
    m.add(mat, SHEET, far=0.35)
    m.add(pil, PILLOW, near=0.28, far=0.25)
    m.add(bl, Finish(BLANKET, 0.92, 0, 0.07, 10, cloth), near=0.17, far=0.22)


def hospital_bed(name, rumpled):
    m = Model(name)
    frame = Finish(0xc4c8c6, 0.45, 0.1, 0.05)
    wood = lambda co, no: mix(srgb(0xc9ab84), srgb(0xa98861), 0.5 + 0.9 * noise.fractal(Vector((co.x * 2.5, 1.0, co.z * 38)), 1, 2, 3))
    veneer = Finish(srgb(0xc9ab84), 0.5, 0, 0.03, 9, wood)
    top = 0.62
    # base, lifting arms and deck
    for s in (-1, 1):
        m.add(K.box((0.045, 1.72, 0.05), (0.33 * s, 0, 0.19), 0.006), frame, far=0.6)
        m.add(K.box((0.035, 1.9, 0.045), (0.40 * s, 0, 0.445), 0.006), frame, far=0.6)
        for y0, y1 in ((-0.62, -0.28), (0.28, 0.62)):
            m.add(K.tube([(0.285 * s, y0, 0.2), (0.285 * s, y1, 0.44)], 0.016, seg=8), DARK_STEEL)
    for y in (-0.78, 0.78):
        m.add(K.box((0.70, 0.05, 0.05), (0, y, 0.19), 0.006), frame, far=0.6)
    for y in (-0.93, -0.31, 0.31, 0.93):
        m.add(K.box((0.80, 0.045, 0.03), (0, y, 0.45), 0.005), frame, far=0.6)
    m.add(K.box((0.84, 1.92, 0.012), (0, 0, 0.472), 0.003, 1), Finish(0x9da5a5, 0.6), far=1)
    m.add(K.cylinder(0.028, 0.5, (0.12, 0.05, 0.3), (math.radians(68), 0, 0), 12), DARK_STEEL, far=0.5)      # the motor that lifts it
    m.add(K.softbox((0.16, 0.24, 0.10), 0.02, (4, 4, 3), (0.1, 0.42, 0.24)), Finish(0x4a5154, 0.6), far=0.6)
    for i, (x, y) in enumerate(((-0.35, -0.78), (0.35, -0.78), (-0.35, 0.78), (0.35, 0.78))):
        castor(m, x, y, 0.062, (0.5, 2.2, -0.7, 3.6)[i])
    # head and foot boards: a moulded frame round a veneered panel
    for y, h, lift in ((1.035, 0.50, 0.50), (-1.035, 0.34, 0.50)):
        z = lift + h / 2
        ring = [(-0.445, y, lift - 0.03), (-0.445, y, lift + h), (0.445, y, lift + h), (0.445, y, lift - 0.03)]
        m.add(K.tube(ring, 0.021, 0.09, 12, 6), PLASTIC)
        m.add(K.softbox((0.86, 0.016, h - 0.09), 0.006, (12, 1, 8), (0, y, z - 0.03)), veneer, far=0.3)
        m.add(K.box((0.86, 0.026, 0.03), (0, y, lift + 0.015), 0.006), PLASTIC, far=0.7)
        for s in (-1, 1):
            m.add(K.box((0.045, 0.06, 0.09), (0.37 * s, y - math.copysign(0.035, y), 0.475), 0.005), DARK_STEEL, far=0.6)
            m.add(K.cylinder(0.04, 0.022, (0.468 * s, y, lift + 0.05), (0, math.pi / 2, 0), 14), RUBBER, far=0.5)
    # the chart nobody has filled in
    m.add(K.box((0.23, 0.006, 0.31), (-0.17, -1.066, 0.66), 0.002, 1, (0.05, 0, 0)), Finish(0x59646a, 0.6), far=1)
    m.add(K.box((0.205, 0.003, 0.27), (-0.17, -1.071, 0.65), 0, 1, (0.05, 0, 0)), Finish(0xf1efe6, 0.9), far=1)
    m.add(K.box((0.07, 0.014, 0.018), (-0.17, -1.076, 0.805), 0.004, 1), STEEL, far=0)
    # side rails, one up and one let down
    for s, up in ((-1, True), (1, False)):
        x, z0, lean = 0.487 * s, (0.60 if up else 0.27), 0
        for k in range(3):
            z = z0 + 0.105 * k + 0.02
            ya, yb = 0.80 - 0.02 * k, -0.42 + 0.02 * k
            if k == 2:
                m.add(K.tube([(x, ya + 0.03, z0 - 0.02), (x, ya, z), (x, yb, z), (x, yb - 0.03, z0 - 0.02)], 0.0125, 0.07, 10), STEEL)
            else:
                m.add(K.tube([(x, ya + 0.015, z), (x, yb - 0.015, z)], 0.009, seg=8), STEEL)
        for y in (0.55, 0.19, -0.17):
            m.add(K.box((0.014, 0.03, 0.25), (x, y, z0 + 0.11), 0.004, 1), STEEL, far=1)
        for y in (0.55, -0.17):
            m.add(K.box((0.012, 0.035, 0.18), (0.455 * s, y, 0.5), 0.003, 1), DARK_STEEL, far=1)
            m.add(K.cylinder(0.018, 0.05, (0.47 * s, y, 0.5 if not up else 0.56), (0, math.pi / 2, 0), 10), DARK_STEEL, far=0.5)
    bedding(m, 0.88, 1.98, top, rumpled, 1.52)
    return m


@model
def bed():
    return hospital_bed('bed', False)


@model
def bed_rumpled():
    return hospital_bed('bed_rumpled', True)


@model
def gurney():
    """A theatre trolley: thin black mattress, big wheels, somebody's folded blanket."""
    m = Model('gurney')
    pad = Finish(0x2b3438, 0.38, 0, 0.12, 9)
    top = 0.80
    # chassis
    m.add(K.softbox((0.50, 1.36, 0.05), 0.02, (6, 10, 2), (0, 0, 0.30)), Finish(0xb9c0c0, 0.4, 0.3), far=0.6)
    m.add(K.tube([(-0.27, -0.76, 0.27), (0.27, -0.76, 0.27), (0.27, 0.76, 0.27), (-0.27, 0.76, 0.27)], 0.016, 0.08, 10, 4, True), STEEL)
    for y in (-0.42, 0.42):                 # hydraulic columns with rubber gaiters
        prof = [(0.05, 0.32)]
        for i in range(9):
            z = 0.36 + i * 0.036
            prof += [(0.062, z), (0.050, z + 0.018)]
        prof += [(0.05, 0.69)]
        m.add(K.lathe(prof, 18, (0, y, 0), sharp=80), RUBBER, far=0.3)
    for i, (x, y) in enumerate(((-0.27, -0.72), (0.27, -0.72), (-0.27, 0.72), (0.27, 0.72))):
        castor(m, x, y, 0.09, (0.3, 0.3, 1.1, 1.1)[i])
    # deck, mattress, push bars, folded-down rails
    m.add(K.box((0.60, 1.82, 0.035), (0, 0, 0.71), 0.008), Finish(0xb9c0c0, 0.4, 0.3), far=0.7)

    def lifted(p, u, v, w):                 # the backrest is up a little
        k = max(0.0, p.y - 0.25)
        return (p.x, p.y - k * 0.03, p.z + k * 0.27)
    m.add(K.softbox((0.58, 1.80, 0.085), 0.028, (8, 26, 4), (0, 0, 0.775), crown=0.006, shape=lifted), pad, far=0.45)
    for x in (-0.18, 0.18):
        m.add(K.tube([(x, 0.3, 0.72), (x, 0.80, 0.86)], 0.01, seg=6), DARK_STEEL)
    for y, s in ((0.93, 1), (-0.93, -1)):
        m.add(K.tube([(-0.24, y - 0.05 * s, 0.71), (-0.24, y + 0.05 * s, 0.86), (0.24, y + 0.05 * s, 0.86), (0.24, y - 0.05 * s, 0.71)], 0.0125, 0.06, 10), STEEL)
    for s in (-1, 1):
        x = 0.335 * s
        up = 0.80 if s < 0 else 0.53
        m.add(K.tube([(x, 0.60, up - 0.03), (x, 0.56, up + 0.19), (x, -0.56, up + 0.19), (x, -0.60, up - 0.03)], 0.0115, 0.08, 10), STEEL)
        m.add(K.tube([(x, 0.585, up + 0.05), (x, -0.585, up + 0.05)], 0.009, seg=8), STEEL)
        for y in (-0.3, 0, 0.3):
            m.add(K.tube([(x, y, up + 0.05), (x, y, up + 0.19)], 0.006, seg=6), STEEL)
        for y in (-0.5, 0.5):
            m.add(K.box((0.04, 0.035, 0.05), (0.31 * s, y, 0.72), 0.005), DARK_STEEL, far=0.6)
            m.add(K.tube([(0.325 * s, y, 0.72), (x, y, up + 0.05)], 0.008, seg=6), DARK_STEEL)
    # drip pole, folded down along the side; a cylinder on the shelf
    m.add(K.lathe([(0, 0), (0.05, 0.004), (0.054, 0.02), (0.054, 0.42), (0.04, 0.47), (0.018, 0.485), (0.018, 0.52), (0, 0.522)], 18,
                  (0.10, 0.28, 0.385), (math.pi / 2, 0, 0)), Finish(0x3b4246, 0.4, 0.2, 0.05), far=0.4)
    m.add(K.lathe([(0.0545, 0.36), (0.0545, 0.42), (0.0405, 0.47)], 18, (0.10, 0.28, 0.3853), (math.pi / 2, 0, 0)), Finish(0xe4e6e2, 0.4), far=0.4)
    # blanket, folded into a slab with visible layers
    for i in range(4):
        m.add(K.softbox((0.42 - 0.006 * (i % 2), 0.30 - 0.008 * ((i + 1) % 2), 0.021), 0.009, (8, 6, 3), (0.012 * math.sin(i * 2), -0.62 + 0.006 * math.cos(i * 3), 0.834 + i * 0.0205),
                        (0, 0, 0.03 * math.sin(i * 5)), 0.002), Finish(BLANKET, 0.92, 0, 0.08, 14), far=0.4)
    pil = pillow((0, 0.66, 0.922), 0.04, (0.50, 0.34), math.radians(15))
    m.add(pil, PILLOW, near=0.35, far=0.25)
    return m


# ------------------------------------------------------------------- plants
SOIL = Finish(0x3a2e25, 0.95, 0, 0.35, 40)


def pot(m, r0, r1, h, color, rough=0.45, saucer=True):
    """A tapered planter with a rolled rim, filled nearly to the top."""
    t = 0.012
    m.add(K.lathe([(0, 0.012), (r0 - 0.01, 0.012), (r0, 0.022), (r1 - 0.004, h - 0.045), (r1 + 0.008, h - 0.04), (r1 + 0.012, h - 0.034),
                   (r1 + 0.012, h - 0.006), (r1 + 0.006, h), (r1 - t + 0.002, h), (r1 - t, h - 0.006), (r1 - t - 0.004, h - 0.05)], 30, sharp=55),
          Finish(color, rough, 0, 0.05, 5), far=0.4)
    if saucer:
        m.add(K.lathe([(0, 0), (r0 + 0.03, 0), (r0 + 0.045, 0.02), (r0 + 0.038, 0.022), (r0 + 0.026, 0.008), (0, 0.008)], 30, sharp=55),
              Finish(color, rough, 0, 0.05, 5), far=0.4)

    def soil(u, v):
        a, r = u * math.tau, v * (r1 - t)
        return (math.cos(a) * r, math.sin(a) * r, h - 0.034 + 0.012 * noise.noise(Vector((math.cos(a) * r * 30, math.sin(a) * r * 30, 3))) - 0.006 * v)
    m.add(K.grid(soil, 20, 5), SOIL, far=0.4)


def leaf(base, out, length, width, rise, droop, twist=0.0, cup=0.25, n=8, across=4, point=1.0, wave=0.0, phase=0.0):
    """A leaf as a curved strip. out: compass direction; rise: starting pitch;
    droop: how far the pitch has fallen by the tip. Returns points and faces."""
    pts, p, step = [], Vector(base), length / n
    d0 = Vector((math.cos(out), math.sin(out), 0))
    side0 = Vector((-d0.y, d0.x, 0))
    rows = []
    for i in range(n + 1):
        t = i / n
        a = rise - droop * t ** 1.3
        d = d0 * math.cos(a) + Vector((0, 0, 1)) * math.sin(a)
        up = side0.cross(d) * -1
        roll = twist * t
        side = side0 * math.cos(roll) + up * math.sin(roll)
        nrm = side.cross(d) * -1
        w = width / 2 * max(0.0, (math.sin(math.pi * min(1, t ** 0.75 * 0.97 + 0.03)) ** point))
        row = []
        for k in range(across + 1):
            s = k / across * 2 - 1
            lift = cup * abs(s) * w + wave * w * math.sin(t * 17 + phase + s) * abs(s)
            row.append(p + side * s * w + nrm * lift)
        rows.append(row)
        if i < n:
            p = p + d * step
    return rows


class Foliage:
    """Many leaves in one mesh, each vertex remembering where on its leaf it is."""

    def __init__(self):
        self.v, self.f, self.info = [], [], []

    def add(self, rows, seed):
        w, b = len(rows[0]), len(self.v)
        for i, row in enumerate(rows):
            for k, p in enumerate(row):
                self.v.append(p)
                self.info.append((i / (len(rows) - 1), k / (w - 1) * 2 - 1, seed))
        for i in range(len(rows) - 1):
            for k in range(w - 1):
                self.f.append((b + i * w + k, b + i * w + k + 1, b + (i + 1) * w + k + 1, b + (i + 1) * w + k))

    def finish(self, m, paint, rough=0.5, near=1.0, far=0.4):
        ob = K.smooth(K.from_pydata(self.v, self.f, 'leaves'))
        at = {}
        for p, inf in zip(self.v, self.info):
            at[tuple(round(c, 4) for c in p)] = inf
        from mathutils.kdtree import KDTree
        kd = KDTree(len(self.v))
        for i, p in enumerate(self.v):
            kd.insert(p, i)
        kd.balance()
        m.add(ob, Finish((0, 0, 0), rough, 0, 0.08, 18, lambda co, no: paint(*self.info[kd.find(co)[1]])), near, far)


def health(c, t, seed, amount=0.25):
    """Brown the tips of some leaves, and one or two altogether."""
    r = (seed * 7.31) % 1
    c = mix(c, srgb(0x8a6a3c), smoothstep(0.80, 1.0, t) * (0.9 if r < amount else 0.15))
    return mix(c, srgb(0x9a8a4a), 0.75) if r > 0.95 else c


@model
def plant_snake():
    """Sansevieria. Thrives on neglect."""
    m = Model('plant_snake', double=True)
    pot(m, 0.12, 0.165, 0.30, 0xd8d3c8)
    f = Foliage()
    for i in range(19):
        a = i * 2.39996
        r = 0.018 + 0.105 * math.sqrt(i / 19)
        h = (0.86 - 0.42 * (i / 19)) * random.uniform(0.85, 1.12)
        rows = leaf((math.cos(a) * r, math.sin(a) * r, 0.255), a, h, 0.062 * random.uniform(0.85, 1.15), math.pi / 2 - 0.03 - r * 1.6, random.uniform(-0.03, 0.22),
                    random.uniform(-0.9, 0.9), 0.35, 15, 4, 0.42, 0.10, i)
        spin = Matrix.Rotation(random.uniform(-1.2, 1.2), 3, 'Z')     # blades face every way, not just outwards
        c = Vector((math.cos(a) * r, math.sin(a) * r, 0))
        f.add([[spin @ (p - c) + c for p in row] for row in rows], i + random.random())

    def paint(t, s, seed):
        band = 0.5 + 0.5 * math.sin(t * 46 + seed * 5 + 1.6 * math.sin(s * 2 + seed))
        c = mix(srgb(0x35563f), srgb(0x7d9a78), band * 0.75)
        return health(mix(c, srgb(0xc9c06a), 1 if abs(s) > 0.95 else 0), t, seed, 0.15)
    f.finish(m, paint, 0.42)
    return m


@model
def plant_rubber():
    """Ficus elastica: big dark waxy leaves on a couple of canes."""
    m = Model('plant_rubber', double=True)
    pot(m, 0.13, 0.18, 0.31, 0x6f7f80, 0.55)
    bark = Finish(0x6b5a45, 0.85, 0, 0.15, 30)
    f = Foliage()
    n = 0
    for lean, turn, h, count in ((0.05, 0.4, 1.28, 19), (0.16, 2.6, 0.95, 13), (0.20, 4.6, 0.72, 9)):
        path = []
        for i in range(8):
            t = i / 7
            r = 0.03 + lean * t ** 1.4
            path.append(Vector((math.cos(turn) * r + 0.012 * math.sin(t * 9 + turn), math.sin(turn) * r + 0.012 * math.cos(t * 8), 0.26 + (h - 0.26) * t)))
        m.add(K.tube(path, 0.0095, 0.05, 7, 1), bark, far=0.4)
        for k in range(count):
            t = 0.22 + 0.78 * k / (count - 1)
            j = min(6, int(t * 7))
            at = path[j].lerp(path[j + 1], t * 7 - j)
            a = turn + n * 2.4 + random.uniform(-0.3, 0.3)
            size = (0.30 - 0.11 * t) * random.uniform(0.85, 1.12)
            rise = 0.25 + 0.95 * t ** 3 + random.uniform(-0.15, 0.15)
            stalk = at + Vector((math.cos(a), math.sin(a), 0.5)) * 0.045
            m.add(K.tube([at, stalk], 0.0032, seg=4), Finish(0x6f7a45, 0.6), far=0)
            f.add(leaf(stalk, a, size, size * 0.56, rise, 0.95, random.uniform(-0.3, 0.3), 0.30, 7, 4, 0.72, 0.05, n), n + random.random())
            n += 1
        f.add(leaf(path[-1], turn, 0.13, 0.022, 1.5, 0.1, 0, 0.6, 4, 2, 0.7), 0.7)      # the new leaf, still rolled up

    def paint(t, s, seed):
        c = mix(srgb(0x2d4a35), srgb(0x44684a), 0.5 + 0.5 * math.sin(seed * 9))
        return health(mix(c, srgb(0x9aa873), 0.8 if abs(s) < 0.05 else 0), t, seed, 0.18)
    f.finish(m, paint, 0.3)
    return m


@model
def plant_palm():
    """A parlour palm that has been in the same corner for a very long time."""
    m = Model('plant_palm', double=True)
    pot(m, 0.125, 0.175, 0.32, 0xb9b0a0, 0.6)
    f = Foliage()
    stalk = Finish(0x7f8f55, 0.6, 0, 0.1, 20)
    for i in range(11):
        a = i * 2.39996 + 0.3
        inner = i / 10
        rise = 1.54 - 0.20 * inner - random.uniform(0, 0.06)
        length = random.uniform(0.92, 1.1) * (1.05 - 0.42 * inner)
        droop = 0.45 + 0.85 * inner + random.uniform(-0.1, 0.15)
        base = Vector((math.cos(a) * 0.04, math.sin(a) * 0.04, 0.275))
        spine, N = [base], 14
        d0 = Vector((math.cos(a), math.sin(a), 0))
        dirs = []
        for k in range(N):
            p = rise - droop * (k / N) ** 1.7
            d = d0 * math.cos(p) + Vector((0, 0, math.sin(p)))
            dirs.append(d)
            spine.append(spine[-1] + d * length / N)
        m.add(K.tube(spine[::2], 0.0052, 0.05, 5, 1), stalk, far=0.5)
        side = Vector((-d0.y, d0.x, 0))
        count = 15
        for k in range(count):
            t = 0.36 + 0.64 * k / (count - 1)
            q = min(N - 1, int(t * N))
            at, d = spine[q].lerp(spine[min(N, q + 1)], t * N - q if t < 1 else 1), dirs[q]
            size = 0.235 * math.sin(math.pi * (0.22 + 0.70 * (t - 0.36) / 0.64)) ** 0.8 * random.uniform(0.9, 1.1)
            for s in (-1, 1):
                if k == count - 1 and s > 0:
                    continue
                go = (side * s * (0.95 if k < count - 1 else 0.05) + d * (0.75 + 0.5 * t)).normalized()
                out = math.atan2(go.y, go.x)
                f.add(leaf(at, out, size, 0.026, math.asin(max(-1, min(1, go.z))) * 0.8 + 0.12, 0.75, 0.2 * s, 0.35, 4, 2, 0.6), i * 40 + k * 2 + (s + 1) / 2 + random.random() * 0.2)

    def paint(t, s, seed):
        c = mix(srgb(0x3f6340), srgb(0x6b8a50), 0.5 + 0.5 * math.sin(int(seed / 40) * 2.7 + seed * 0.1))
        return health(mix(c, srgb(0x90a567), 0.45 if abs(s) < 0.1 else 0), t, seed, 0.4)
    f.finish(m, paint, 0.55)
    for part in m.parts:                    # small enough to stand against a wall
        part[0].data.transform(Matrix.Scale(0.88, 4))
    return m


@model
def plant_fallen():
    """The rubber plant, over on its side, with half its soil on the floor."""
    m = plant_rubber()
    tip = Matrix.Rotation(math.radians(86), 4, 'X') @ Matrix.Translation((0, 0, -0.45))
    topple(m, 'plant_fallen', tip, 0.186)
    for part in m.parts:                    # whatever would be under the floor is pressed against it
        for v in part[0].data.vertices:
            if v.co.z < 0.004:
                v.co.z = 0.004 + 0.004 * noise.noise(v.co * 40)

    def heap(u, v):
        a, d = u * math.tau, v
        reach = 0.20 + 0.05 * math.sin(a * 3 + 1) + 0.03 * math.sin(a * 7)
        x, y = math.cos(a) * d * reach, -0.20 + math.sin(a) * d * reach * 1.2
        return (x, y, max(0.002, 0.075 * (1 - d) ** 1.4 + 0.012 * noise.noise(Vector((x * 35, y * 35, 1))) * (1 - d)))
    m.add(K.grid(heap, 26, 8), SOIL, far=0.4)
    return m


# ------------------------------------------------------------------- mannequins
SHELL = srgb(0xcbc4b6)
GOWN = srgb(0x7ba18d)

# elbow, wrist and hand of each arm, as offsets; +x is the mannequin's left
POSES = {
    'stand': dict(arms={-1: ((-0.075, 0.015, -0.285), (-0.035, -0.035, -0.255), (-0.004, -0.030, -0.17)),
                        1: ((0.075, 0.015, -0.285), (0.035, -0.035, -0.255), (0.004, -0.030, -0.17))}, step=0.0, nod=0.0),
    # one hand held out a little, as if waiting to be given something
    'offer': dict(arms={-1: ((-0.080, 0.045, -0.280), (0.010, -0.215, -0.120), (0.022, -0.155, 0.018)),
                        1: ((0.075, 0.015, -0.285), (0.035, -0.035, -0.255), (0.004, -0.030, -0.17))}, step=0.045, nod=0.14),
}


def hand(c, wrist, reach, side):
    """A shop-dummy hand: a paddle, four fingers that nearly touch, a thumb."""
    w, d = Vector(wrist), Vector(reach).normalized()
    inward = Vector((-side, 0, 0))
    inward = (inward - d * inward.dot(d)).normalized()       # the way the palm faces
    across = d.cross(inward).normalized()
    if across.y > 0:
        across = -across                                     # towards the thumb, which is at the front
    palm = w + d * 0.075
    for s in (-0.021, 0, 0.021):
        c.add(c.cone(w + d * 0.012 + across * s * 0.6, palm + across * s * 1.15, 0.0165, 0.0125), 0.022)
    for i, (s, l) in enumerate(((0.029, 0.066), (0.0098, 0.075), (-0.0098, 0.070), (-0.028, 0.055))):
        a = palm + across * s
        b = a + d * l * 0.52 + across * s * 0.05 + inward * 0.004
        e = b + d * l * 0.45 + inward * 0.013
        c.add(c.cone(a, b, 0.0092, 0.0084), 0.007)
        c.add(c.cone(b, e, 0.0084, 0.0066), 0.003)
    t0 = w + d * 0.022 + across * 0.024
    t1 = t0 + d * 0.038 + across * 0.026 + inward * 0.012
    c.add(c.cone(t0, t1, 0.0135, 0.0102), 0.014)
    c.add(c.cone(t1, t1 + d * 0.030 + across * 0.004 + inward * 0.004, 0.0100, 0.0075), 0.004)


def body(pose):
    P = POSES[pose]
    c = K.Clay((-0.42, -0.50, -0.01), (0.42, 0.24, 1.82), 0.0055)
    E, C = c.egg, c.cone
    # trunk, kept as plain as a lamp base
    c.add(E((0, 0.0, 0.955), (0.158, 0.108, 0.125)), 0.05)
    c.add(E((0, 0.0, 1.11), (0.122, 0.088, 0.16)), 0.09)
    c.add(E((0, 0.004, 1.30), (0.150, 0.106, 0.165)), 0.09)
    c.add(C((-0.115, 0.012, 1.425), (0.115, 0.012, 1.425), 0.058, 0.058), 0.09)
    c.add(C((0, 0.012, 1.42), (0, -0.004, 1.60), 0.062, 0.047), 0.055)
    hips = {}
    for s in (-1, 1):
        step = P['step'] * s
        hip, knee, ankle = (0.082 * s, 0.0, 0.90), (0.090 * s, -0.018 - step * 0.8, 0.49), (0.092 * s, 0.022 - step, 0.085)
        c.add(C(hip, knee, 0.083, 0.050), 0.05)
        c.add(C(knee, ankle, 0.050, 0.032), 0.03)
        c.add(E((0.090 * s, 0.022 - step * 0.9, 0.355), (0.050, 0.052, 0.135)), 0.05)      # calf
        toe = 0.028 * s
        c.add(C((ankle[0], ankle[1] + 0.022, 0.036), (ankle[0] + toe * 0.3, ankle[1] - 0.10, 0.034), 0.034, 0.030), 0.04)
        c.add(C((ankle[0] + toe * 0.2 - 0.014, ankle[1] - 0.085, 0.024), (ankle[0] + toe * 0.7 - 0.012, ankle[1] - 0.165, 0.018), 0.024, 0.016), 0.035)
        c.add(C((ankle[0] + toe * 0.2 + 0.014, ankle[1] - 0.080, 0.024), (ankle[0] + toe * 0.7 + 0.014, ankle[1] - 0.155, 0.017), 0.024, 0.015), 0.03)
        sh = Vector((0.168 * s, 0.012, 1.410))
        a, b, h = (Vector(q) for q in P['arms'][s])
        el = sh + a
        wr = el + b
        c.add(E(tuple(sh), (0.050, 0.054, 0.056)), 0.055)
        c.add(C(sh, el, 0.044, 0.031), 0.03)
        c.add(C(el, wr, 0.032, 0.0215), 0.02)
        c.add(C(el.lerp(wr, 0.12), el.lerp(wr, 0.42), 0.0345, 0.032), 0.03)
        hand(c, wr, h, s)
        hips[s] = wr
    # soles flat on the floor
    c.d = K.np.maximum(c.d, -(c.Z - 0.0)).astype(K.np.float32)
    # head: the planes of a face with nobody in it
    hz = 1.668
    c.add(E((0, 0.012, hz + 0.018), (0.077, 0.098, 0.098)), 0.03)
    c.add(E((0, -0.020, hz - 0.035), (0.060, 0.070, 0.088)), 0.045)
    c.add(E((0, -0.052, hz - 0.090), (0.026, 0.024, 0.024)), 0.045)
    c.add(C((0, -0.080, hz + 0.022), (0, -0.102, hz - 0.024), 0.006, 0.0095), 0.030)
    c.add(C((-0.034, -0.076, hz + 0.032), (0.034, -0.076, hz + 0.032), 0.009, 0.009), 0.030)
    for s in (-1, 1):
        c.cut(E((0.031 * s, -0.106, hz + 0.004), (0.021, 0.020, 0.015)), 0.030)
        c.add(E((0.074 * s, 0.018, hz - 0.004), (0.010, 0.019, 0.031)), 0.016)               # ears, unfinished
    ob = c.mesh('body')
    K.modify(ob, 'SMOOTH', factor=0.5, iterations=4)
    ob = K.bake(ob)
    # the parting lines where the pieces were fitted together
    lines = [(Vector((0, 0.008, 1.512)), Vector((0, 0.1, 1)).normalized())]
    for s in (-1, 1):
        a, b, _ = (Vector(q) for q in P['arms'][s])
        lines.append((hips[s] - b.normalized() * 0.004, b.normalized()))
    nod = Matrix.Translation((0, 0.01, 1.56)) @ Matrix.Rotation(P['nod'], 4, 'X') @ Matrix.Translation((0, -0.01, -1.56))
    for v in ob.data.vertices:
        if P['nod']:
            v.co = v.co.lerp(nod @ v.co, smoothstep(1.50, 1.62, v.co.z))
    bpy.context.view_layer.update()
    return ob, [seam(ob, p, n) for p, n in lines]


def seam(ob, p, n):
    """A parting line: a dark thread laid round the surface at p, square to n."""
    u = n.cross(Vector((0, 1, 0.01))).normalized()
    v = n.cross(u)
    pts = []
    for i in range(28):
        a = i / 28 * math.tau
        d = u * math.cos(a) + v * math.sin(a)
        hit = ob.ray_cast(p, d, distance=0.12)
        if hit[0]:
            pts.append(hit[1] - d * 0.0008)
    return K.tube(pts, 0.0024, 0.01, 4, 1, True)


def shell_finish():
    def paint(co, no):
        handled = smoothstep(0.45, 0.0, co.z) * 0.25          # scuffed about the feet
        return mix(SHELL, srgb(0x9c9486), handled)
    return Finish(SHELL, 0.36, 0, 0.05, 7, paint)


def even_edges(bm, times):
    """Scissors, not teeth: run along the cut edges of a cloth and smooth them."""
    rim = {v: [e.other_vert(v) for e in v.link_edges if e.is_boundary] for v in bm.verts if v.is_boundary}
    for _ in range(times):
        new = {v: v.co.lerp((n[0].co + n[1].co) / 2, 0.6) for v, n in rim.items() if len(n) == 2}
        for v, p in new.items():
            v.co = p


def gown(solid_body, pose):
    """A patient's gown: cut loose, then dropped on to the shoulders."""
    P = POSES[pose]
    c = K.Clay((-0.42, -0.34, 0.40), (0.42, 0.30, 1.56), 0.012)
    E, C = c.egg, c.cone
    c.add(C((-0.10, 0.012, 1.412), (0.10, 0.012, 1.412), 0.066, 0.066), 0.045)
    c.add(E((0, 0.002, 1.28), (0.168, 0.126, 0.19)), 0.08)
    # skirt: an oval cone, wider at the hem
    t = K.np.clip((1.36 - c.Z) / 0.95, 0, 1)
    rx, ry = 0.165 + 0.085 * t, 0.125 + 0.085 * t
    k = K.np.sqrt((c.X / rx) ** 2 + (c.Y / ry) ** 2)
    skirt = K.np.maximum((k - 1) * K.np.minimum(rx, ry), K.np.maximum(c.Z - 1.36, 0.42 - c.Z))
    c.add((c.lo - 1, c.lo + 9, lambda X, Y, Z: skirt), 0.08)
    sleeves = []
    for s in (-1, 1):
        sh, a = Vector((0.150 * s, 0.012, 1.402)), Vector(P['arms'][s][0])
        a += Vector((0.05 * s, 0, 0))                        # held away from the side, to hang free of it
        L = a.length * 0.80
        c.add(C(sh, sh + a, 0.060, 0.073, stop=L), 0.03)
        sleeves.append((sh, a.normalized(), L))
    ob = c.mesh('gown')
    bm = K.bmesh.new()
    bm.from_mesh(ob.data)
    kill = []
    for f in bm.faces:
        p = f.calc_center_median()
        if p.z < 0.62:                                       # hem, just above the knee
            kill.append(f)
        elif (p.x / 0.088) ** 2 + ((p.y - 0.004) / 0.080) ** 2 < 1 and p.z > 1.40:      # neck
            kill.append(f)
        elif p.y > 0.02 and abs(p.x) < 0.007 + 0.030 * smoothstep(1.05, 1.25, p.z) * smoothstep(1.47, 1.34, p.z) and p.z > 1.10:
            kill.append(f)                                   # it does not quite close at the back
        else:
            for sh, d, L in sleeves:                         # the open ends of the sleeves
                q = p - sh
                if abs(q.dot(d) - L) < 0.013 and f.normal.dot(d) > 0.75 and (q - d * q.dot(d)).length < 0.105:
                    kill.append(f)
                    break
    K.bmesh.ops.delete(bm, geom=kill, context='FACES')
    bmv = [v for v in bm.verts if not v.link_faces]
    K.bmesh.ops.delete(bm, geom=bmv, context='VERTS')
    # keep the one big piece
    todo, best = set(bm.verts), []
    while todo:
        stack, isle = [todo.pop()], []
        while stack:
            v = stack.pop()
            isle.append(v)
            for e in v.link_edges:
                o = e.other_vert(v)
                if o in todo:
                    todo.discard(o)
                    stack.append(o)
        if len(isle) > len(best):
            best = isle
    keep = set(best)
    K.bmesh.ops.delete(bm, geom=[v for v in bm.verts if v not in keep], context='VERTS')
    even_edges(bm, 14)
    # fullness, so there is something to fold
    for v in bm.verts:
        a = math.atan2(v.co.y, v.co.x)
        k = smoothstep(1.25, 0.62, v.co.z)
        r = 1 + k * (0.075 * math.sin(a * 7 + 1) + 0.045 * math.sin(a * 12 + 2.4))
        v.co.x *= r
        v.co.y *= r
    bm.to_mesh(ob.data)
    bm.free()
    K.modify(ob, 'SMOOTH', factor=0.5, iterations=3)
    ob = K.bake(ob)
    dummy = K.copy(solid_body)               # a coarse stand-in is plenty to hang cloth on, and far quicker
    K.modify(dummy, 'DECIMATE', ratio=0.05)
    dummy = K.bake(dummy)
    K.solid(dummy, 0.005, 60)
    pins = {}
    for v in ob.data.vertices:                               # tied at the neck and the small of the back
        if v.co.y > 0.03 and abs(v.co.x) < 0.045 and (abs(v.co.z - 1.455) < 0.03 or abs(v.co.z - 1.10) < 0.02):
            pins[v.index] = 0.6
    ob = K.drape(ob, 60, pins, stiffness=18, bending=0.25, mass=0.12, gap=0.005, quality=9, damping=8)
    bpy.data.objects.remove(dummy)
    K.modify(ob, 'SMOOTH', factor=0.4, iterations=2)
    ob = K.bake(ob)
    bm = K.bmesh.new()
    bm.from_mesh(ob.data)
    even_edges(bm, 8)
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def back_of(ob, x, z):
    """The point on the back of the gown at this height."""
    hit = ob.ray_cast(Vector((x, 0.6, z)), Vector((0, -1, 0)))
    return hit[1] if hit[0] else Vector((x, 0.12, z))


def mannequin(name, pose):
    m = Model(name, double=True)
    b, lines = body(pose)
    g = gown(b, pose)
    bpy.context.view_layer.update()
    # nothing under the gown will ever be seen: leave it out, apart from the opening
    tree = K.BVHTree.FromPolygons([v.co.copy() for v in g.data.vertices], [tuple(p.vertices) for p in g.data.polygons])
    bm = K.bmesh.new()
    bm.from_mesh(b.data)
    bm.verts.ensure_lookup_table()
    gone = []
    for v in bm.verts:
        if not 0.70 < v.co.z < 1.40 or (v.co.y > 0.02 and abs(v.co.x) < 0.09 and v.co.z > 1.02):
            continue
        out = Vector((v.normal.x, v.normal.y, 0.0))
        near = tree.ray_cast(v.co - v.normal * 0.004, v.normal, 0.20)
        flat = tree.ray_cast(v.co - v.normal * 0.004, out.normalized(), 0.20) if out.length > 0.1 else near
        if near[0] is not None and flat[0] is not None and abs(v.co.x) < 0.15:
            gone.append(v)
    K.bmesh.ops.delete(bm, geom=gone, context='VERTS')
    bm.to_mesh(b.data)
    bm.free()

    dots = lambda co: 0.5 + 0.5 * math.sin(co.z * 210) * math.sin(math.atan2(co.y, co.x) * 34)

    def cloth(co, no):
        hem = smoothstep(0.655, 0.645, co.z) * 0.10
        return mix(mix(GOWN, srgb(0x9dbbab), 0.22 * dots(co)), srgb(0x4f7463), hem)
    m.add(b, shell_finish(), near=0.052, far=0.32)
    for ring in lines:
        m.add(ring, Finish(0x6d675c, 0.7), far=0)
    m.add(g, Finish(GOWN, 0.9, 0, 0.08, 8, cloth), near=0.34, far=0.28)
    # the ties
    tape = Finish(0xc9d6cd, 0.9, 0, 0.05)
    for z in (1.452, 1.105):
        y = max(back_of(g, x, z).y for x in (-0.045, 0.0, 0.045)) + 0.007
        m.add(K.tube([(-0.05, y - 0.002, z), (0, y + 0.004, z + 0.002), (0.05, y - 0.002, z)], 0.0045, 0.02, 5, flat=0.5), tape, far=0)
        for s in (-1, 1):                                    # a bow, and its loose ends
            m.add(K.tube([(0, y + 0.004, z), (0.022 * s, y + 0.012, z + 0.018), (0.036 * s, y + 0.010, z + 0.004), (0.020 * s, y + 0.008, z - 0.008), (0, y + 0.006, z)],
                         0.0038, 0.012, 5, 3, flat=0.5), tape, far=0)
            pts = [(0, y + 0.006, z)]
            for i in range(1, 6):
                zz = z - 0.026 * i
                pts.append((s * (0.012 + 0.004 * i), back_of(g, s * (0.012 + 0.004 * i), zz).y + 0.006, zz))
            m.add(K.tube(pts, 0.0038, 0.02, 4, 1, flat=0.5), tape, far=0)
    return m, b


@model
def mannequin_stand():
    return mannequin('mannequin_stand', 'stand')[0]


@model
def mannequin_offer():
    return mannequin('mannequin_offer', 'offer')[0]


@model
def hair():
    """Worn by 'mannequin_stand' to make it somebody: you, from behind."""
    m = Model('hair', shadow=False)
    c = K.Clay((-0.13, -0.15, 1.5), (0.13, 0.16, 1.83), 0.005)
    hz = 1.668
    c.add(c.egg((0, 0.020, hz + 0.022), (0.088, 0.104, 0.106)), 0.03)
    c.add(c.egg((0, 0.050, hz - 0.045), (0.074, 0.070, 0.070)), 0.04)
    c.cut(c.egg((0, -0.115, hz - 0.03), (0.105, 0.100, 0.105)), 0.02)            # the face
    for s in (-1, 1):
        c.cut(c.egg((0.085 * s, -0.002, hz - 0.055), (0.030, 0.045, 0.045)), 0.02)
    ob = c.mesh('hair')
    for v in ob.data.vertices:
        a = math.atan2(v.co.x, v.co.y - 0.02)
        v.co += v.normal * (0.0028 * math.sin(a * 23 + 5 * math.sin(v.co.z * 30)) + 0.002 * math.sin(a * 41))
    m.add(ob, Finish(0x4a3f36, 0.6, 0, 0.35, 22), near=0.3, far=0.3)
    return m


# ------------------------------------------------------------------- the figure
def long_hand(c, wrist, reach, side):
    """A narrow palm and fingers half as long again as they should be."""
    w, d = Vector(wrist), Vector(reach).normalized()
    inward = Vector((-side, 0, 0))
    inward = (inward - d * inward.dot(d)).normalized()
    across = d.cross(inward).normalized()
    if across.y > 0:
        across = -across
    palm = w + d * 0.085
    for s in (-0.017, 0.017):
        c.add(c.cone(w + d * 0.005 + across * s * 0.5, palm + across * s, 0.0145, 0.0115), 0.024)
    for s, l, curl in ((0.029, 0.150, 0.020), (0.0095, 0.172, 0.012), (-0.0105, 0.162, 0.018), (-0.030, 0.128, 0.030)):
        a = palm + across * s
        b = a + d * l * 0.42 + across * s * 0.40 + inward * curl * 0.3
        e = b + d * l * 0.34 + across * s * 0.12 + inward * curl
        g = e + d * l * 0.26 + inward * curl * 1.3
        c.add(c.cone(a, b, 0.0088, 0.0074), 0.008)
        c.add(c.cone(b, e, 0.0084, 0.0062), 0.003)
        c.add(c.cone(e, g, 0.0066, 0.0030), 0.003)
    t0 = w + d * 0.022 + across * 0.018
    t1 = t0 + d * 0.056 + across * 0.034 + inward * 0.010
    c.add(c.cone(t0, t1, 0.0115, 0.0085), 0.014)
    c.add(c.cone(t1, t1 + d * 0.058 + across * 0.006 + inward * 0.010, 0.0085, 0.0040), 0.004)


EYES = [(0.0325, 1.908, 0.0150, 0.0165), (-0.0320, 1.903, 0.0160, 0.0190)]      # across, up, half width, half height; not a pair


@model
def shade():
    """The figure. Nearly a person: too tall, the head and arms a little too long.
    src/shade.js gives it its smoke, and moves its legs, which stay within 0.165 of
    the middle while the arms stay outside 0.195."""
    m = Model('shade', shadow=False)
    c = K.Clay((-0.36, -0.30, -0.01), (0.36, 0.20, 2.10), 0.0055)
    E, C = c.egg, c.cone
    c.add(E((0, 0.020, 1.110), (0.136, 0.092, 0.125)), 0.05)
    c.add(E((0, 0.018, 1.280), (0.112, 0.078, 0.180)), 0.09)
    c.add(E((0, 0.004, 1.480), (0.146, 0.100, 0.180)), 0.09)
    c.add(C((-0.135, -0.004, 1.600), (0.135, -0.004, 1.612), 0.046, 0.046), 0.09)
    c.add(C((0, -0.004, 1.600), (0.003, -0.050, 1.800), 0.053, 0.044), 0.07)
    for s in (-1, 1):
        hip, knee, ankle = (0.070 * s, 0.020, 1.06), (0.080 * s, -0.014, 0.575), (0.082 * s, 0.026, 0.085)
        c.add(C(hip, knee, 0.073, 0.043), 0.05)
        c.add(C(knee, ankle, 0.043, 0.025), 0.03)
        c.add(E((ankle[0], 0.026, 0.42), (0.041, 0.044, 0.14)), 0.05)
        c.add(C((ankle[0], ankle[1] + 0.02, 0.03), (ankle[0] + 0.012 * s, ankle[1] - 0.17, 0.018), 0.026, 0.016), 0.04)
        more = 0.045 if s < 0 else 0.0                                  # one arm is longer
        sh = Vector((0.182 * s, -0.004, 1.590 - 0.010 * s))
        el = sh + Vector((0.055 * s, 0.022, -0.400 - more * 0.4))
        wr = el + Vector((0.022 * s, -0.050, -0.375 - more * 0.6))
        c.add(E(tuple(sh), (0.046, 0.049, 0.052)), 0.05)
        c.add(C(sh, el, 0.038, 0.028), 0.03)
        c.add(C(el, wr, 0.0285, 0.0185), 0.02)
        c.add(C(el.lerp(wr, 0.12), el.lerp(wr, 0.42), 0.0300, 0.0265), 0.03)
        long_hand(c, wr, (0.004 * s, -0.035, -0.20), s)
    c.d = K.np.maximum(c.d, -c.Z).astype(K.np.float32)
    # the head: long, and smooth where a face would be
    c.add(E((0, -0.060, 1.932), (0.080, 0.104, 0.108)), 0.03)
    c.add(E((0, -0.086, 1.866), (0.064, 0.074, 0.100)), 0.045)
    c.add(E((0, -0.118, 1.792), (0.030, 0.028, 0.028)), 0.045)                          # chin
    c.add(C((-0.036, -0.146, 1.934), (0.036, -0.146, 1.937), 0.010, 0.010), 0.032)      # brow
    c.add(C((0, -0.150, 1.915), (0, -0.169, 1.866), 0.005, 0.0095), 0.030)              # the start of a nose
    for s in (-1, 1):
        c.add(E((0.044 * s, -0.128, 1.872), (0.017, 0.017, 0.013)), 0.035)              # cheekbones
    for x, z, w, h in EYES:
        c.cut(E((x, -0.164, z), (w * 1.2, 0.026, h * 1.15)), 0.024)
    c.cut(E((0, -0.170, 1.826), (0.026, 0.016, 0.004)), 0.016)                          # a mouth, shut
    ob = c.mesh('shade')
    K.modify(ob, 'SMOOTH', factor=0.5, iterations=3)
    ob = K.bake(ob)
    DARK, FACE = srgb(0x24282a), srgb(0x606566)

    def paint(co, no):
        face = smoothstep(1.77, 1.86, co.z) * smoothstep(0.05, 0.75, -no.y) * smoothstep(-0.06, -0.12, co.y)
        face *= smoothstep(2.005, 1.935, co.z)               # the lamps overhead would light the forehead
        neck = smoothstep(1.50, 1.80, co.z) * 0.18
        hands = smoothstep(0.86, 0.62, co.z) * smoothstep(0.17, 0.20, abs(co.x)) * 0.30
        k = max(face, neck, hands)
        for x, z, w, h in EYES:                              # bruised round the eyes, and running down from them
            if co.y < -0.08:
                d = math.hypot((co.x - x) / w, (co.z - z) / h)
                k *= 1 - 0.95 * smoothstep(2.3, 1.0, d)
                run = smoothstep(0.016, 0.003, abs(co.x - x * 1.02)) * smoothstep(1.79, 1.90, co.z) * (co.z < z)
                k *= 1 - 0.55 * run
        return mix(DARK, FACE, k)
    m.add(ob, Finish(DARK, 1, 0, 0.12, 14, paint), near=0.10, far=0.22)
    # nothing in the sockets: a black that no light gets out of
    for x, z, w, h in EYES:
        eye = K.lathe([(math.sin(i / 8 * math.pi), -math.cos(i / 8 * math.pi)) for i in range(9)], 20)
        eye.data.transform(Matrix.Translation((x, -0.137, z)) @ Matrix.Diagonal((w, 0.012, h, 1)))
        m.add(eye, Finish(0x000000, 1, 0, 0), far=0.5)
    return m


def build(name):
    K.reset()
    random.seed(1)
    return BUILD[name]().build()


def show(m, folder):
    import preview
    P = m.levels[0][0]
    h, r = float(P[:, 2].max()), float(abs(P[:, :2]).max())
    d = max(h * 1.35, r * 1.9)
    views = [((d * 0.75, -d * 1.05, h * 0.75 + 0.45), (0, 0, h * 0.46), 42), ((-d * 0.8, d * 0.95, h * 0.6 + 0.5), (0, 0, h * 0.46), 42)]
    preview.render([m], f'{folder}/{m.name}', views, size=(900, 900))
    preview.render([m], f'{folder}/{m.name}_far', views[:1], 1, (450, 450))
    if h > 1.6:
        preview.render([m], f'{folder}/{m.name}_close', [((0.30, -0.90, h - 0.12), (0, 0, h - 0.26), 50), ((-0.45, 1.0, 1.65), (0, 0, 1.35), 42)], size=(700, 700))


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='', help='comma-separated names; nothing is exported')
    ap.add_argument('--preview', default='', help='folder for pictures of the results')
    ap.add_argument('--part', default='', help=argparse.SUPPRESS)       # used by the workers below
    a = ap.parse_args(argv)
    if a.preview:
        pathlib.Path(a.preview).mkdir(parents=True, exist_ok=True)
    if a.only:
        for n in a.only.split(','):
            m = build(n)
            if a.preview:
                show(m, a.preview)
            if a.part:
                m.parts = m.tree = m.pos = None                         # Blender's own objects can't be sent back
                pathlib.Path(a.part, n).write_bytes(pickle.dumps(m))
        return
    # everything: one Blender per model, a few at a time
    with tempfile.TemporaryDirectory() as tmp:
        def work(n):
            cmd = [bpy.app.binary_path, '-b', '--factory-startup', '--python-exit-code', '1', '-P', __file__, '--', '--only', n, '--part', tmp]
            if a.preview:
                cmd += ['--preview', a.preview]
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode:
                raise RuntimeError(f'{n} failed:\n{p.stdout[-2000:]}\n{p.stderr[-3000:]}')
            print(next(x for x in p.stdout.splitlines() if x.startswith('MODEL')), flush=True)
            return pickle.loads(pathlib.Path(tmp, n).read_bytes())
        with ThreadPoolExecutor(4) as pool:
            done = list(pool.map(work, BUILD))
    K.export(done, HERE.parent / 'assets' / 'models.bin')


main()
