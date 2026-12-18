"""Editable, flat-colour mesh assemblies compatible with the frozen exporter.

Local +Y is the front of the head. No external assets, emission or animation.
"""
import math
import bpy
from .core import OWNER


def material(label, color):
    name = 'TL_MAT_' + label
    mat = bpy.data.materials.get(name)
    if mat is not None and mat.get('tl_owner') != OWNER:
        mat = None
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat['tl_owner'] = OWNER
        mat.diffuse_color = (*color, 1)
        mat.use_nodes = True
        bs = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        bs.inputs['Base Color'].default_value = (*color, 1)
        bs.inputs['Roughness'].default_value = .8
    return mat


def mesh(col, parent, label, vertices, faces, mat):
    name = parent.name + '_' + label
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    data.materials.append(mat)
    data.uv_layers.new(name='UVMap')
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.parent = parent
    obj['tl_owner'] = OWNER
    obj['tl_part'] = label
    return obj


def box(col, parent, label, xsize, ysize, zlo, zhi, mat, ycenter=0):
    vertices = [(x, ycenter + y, z) for z in (zlo, zhi)
                for y in (-ysize / 2, ysize / 2) for x in (-xsize / 2, xsize / 2)]
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return mesh(col, parent, label, vertices, faces, mat)


def cylinder(col, parent, label, radius, zlo, zhi, mat, segments=12):
    ring = [(radius * math.cos(i * 2 * math.pi / segments), radius * math.sin(i * 2 * math.pi / segments)) for i in range(segments)]
    vertices = [(x, y, z) for z in (zlo, zhi) for x, y in ring]
    faces = [tuple(reversed(range(segments))), tuple(range(segments, 2 * segments))]
    faces.extend((i, (i + 1) % segments, (i + 1) % segments + segments, i + segments) for i in range(segments))
    return mesh(col, parent, label, vertices, faces, mat)


def lens(col, parent, label, z, mat):
    # CCW viewed from +Y; shallow solid lens avoids coplanar faces.
    segments, radius = 16, .12
    ring = [(radius * math.cos(i * 2 * math.pi / segments), z + radius * math.sin(i * 2 * math.pi / segments)) for i in range(segments)]
    vertices = [(x, y, zz) for y in (.185, .205) for x, zz in ring]
    faces = [tuple(range(segments)), tuple(reversed(range(segments, 2 * segments)))]
    faces.extend((i, i + segments, (i + 1) % segments + segments, (i + 1) % segments) for i in range(segments))
    return mesh(col, parent, label, vertices, faces, mat)


def assembly(col, parent):
    steel = material('POLE', (.34, .37, .36))
    black = material('HOUSING', (.015, .018, .016))
    border = material('BACKBOARD', (.035, .038, .035))
    cylinder(col, parent, 'POLE', .065, 0, 4.05, steel)
    cylinder(col, parent, 'BASE', .11, 0, .18, steel)
    box(col, parent, 'BACKBOARD', .60, .06, 2.78, 4.10, border, -.10)
    box(col, parent, 'HOUSING', .40, .30, 2.88, 4.0, black, .02)
    for label, z, color in (('RED_LENS', 3.80, (.32, .012, .008)),
                             ('AMBER_LENS', 3.45, (.38, .16, .006)),
                             ('GREEN_LENS', 3.10, (.008, .18, .06))):
        lens(col, parent, label, z, material(label, color))
        # Top/side visor pieces, open toward approaching traffic (+Y).
        box(col, parent, label + '_VISOR_TOP', .32, .23, z + .135, z + .16, black, .26)
        for side in (-1, 1):
            part = box(col, parent, label + '_VISOR_' + ('L' if side < 0 else 'R'), .022, .23,
                       z - .10, z + .15, black, .26)
            part.location.x = side * .15