"""Bounded polygon subtraction using convex pieces. No external dependencies.

Output pieces partition the uncovered footprint. They are NOT individual shops
or tenancy boundaries. Exact-shape blockers are never replaced by their boxes.
"""
import math
from . import core, matching

MAX_PIECES = 2000
MAX_STEPS = 150000


def normalized(shape):
    return {'polygons': [{'outer': [tuple(p) for p in polygon['outer']],
                          'holes': [[tuple(p) for p in ring] for ring in polygon['holes']]}
                         for polygon in shape['polygons']]}


def clean(ring):
    result = []
    for point in ring:
        if not result or math.dist(point, result[-1]) > 1e-7:
            result.append(tuple(point))
    if len(result) > 1 and math.dist(result[0], result[-1]) <= 1e-7:
        result.pop()
    if len(result) < 3 or abs(core.signed_area(result)) < 1e-6:
        return []
    if core.signed_area(result) < 0:
        result.reverse()
    return result


def halfplane(ring, a, b, positive):
    out = []
    previous = ring[-1]
    dp = core.cross(a, b, previous)
    for current in ring:
        dc = core.cross(a, b, current)
        # No expansion of blocker boundaries. Both halves share their edge.
        pin, cin = (dp >= 0, dc >= 0) if positive else (dp <= 0, dc <= 0)
        if pin != cin:
            ratio = dp / (dp - dc)
            out.append((previous[0] + ratio * (current[0] - previous[0]),
                        previous[1] + ratio * (current[1] - previous[1])))
        if cin:
            out.append(current)
        previous, dp = current, dc
    return clean(out)


def minus_triangle(piece, triangle):
    """Disjoint convex outside pieces after cutting out one CCW triangle."""
    if core.signed_area(triangle) < 0:
        triangle = list(reversed(triangle))
    pending, outside = piece, []
    for a, b in core.edges(triangle):
        if not pending:
            break
        part = halfplane(pending, a, b, False)
        if part:
            outside.append(part)
        pending = halfplane(pending, a, b, True)
    return outside


def subtract(source, blockers, min_piece_area=0.0):
    source = normalized(source)
    if any(polygon['holes'] for polygon in source['polygons']):
        raise ValueError('Source courtyards require separate support; not filled')
    pieces = [triangle for polygon in source['polygons'] for triangle in matching.triangulate(polygon['outer'])]
    steps = 0
    for blocker in blockers:
        blocker = normalized(blocker)
        if any(polygon['holes'] for polygon in blocker['polygons']):
            raise ValueError('Blocker courtyard subtraction not yet supported')
        box = matching.bounds(blocker)
        if not any(matching.bounds_overlap(matching.bounds({'polygons': [{'outer': piece, 'holes': []}]}), box)
                   for piece in pieces):
            continue
        for polygon in blocker['polygons']:
            for triangle in matching.triangulate(polygon['outer']):
                tri_box = matching.bounds({'polygons': [{'outer': triangle, 'holes': []}]})
                updated = []
                for piece in pieces:
                    steps += 1
                    if steps > MAX_STEPS:
                        raise ValueError('Subtraction operation budget exceeded; review instead of guessing')
                    if not matching.bounds_overlap(matching.bounds({'polygons': [{'outer': piece, 'holes': []}]}), tri_box):
                        updated.append(piece)
                    else:
                        common = matching.clip_convex(piece, triangle)
                        if len(common) < 3 or abs(core.signed_area(common)) < 1e-6:
                            updated.append(piece)
                        else:
                            updated.extend(minus_triangle(piece, triangle))
                if len(updated) > MAX_PIECES:
                    raise ValueError('Subtraction fragment budget exceeded; no forced shell')
                pieces = updated
                if not pieces:
                    return []
    return [piece for piece in pieces if abs(core.signed_area(piece)) >= max(min_piece_area, 1e-6)]


def as_shape(pieces):
    return {'polygons': [{'outer': [tuple(point) for point in piece], 'holes': []} for piece in pieces]}


def prisms(pieces, heights, height):
    """One preview mesh of convex prisms with common top/base. Internal walls
    are retained: this is placeholder preview geometry, not export-ready topology.
    """
    from . import planner
    if not heights or any(value is None or not math.isfinite(value) for value in heights):
        raise ValueError('Actual terrain hits required')
    low, high = min(heights), max(heights)
    if high - low > 5:
        raise ValueError('More than 5 m terrain relief across recovered footprint')
    vertices, faces = [], []
    for piece in pieces:
        vv, ff = planner.prism(piece, [low] * len(piece) + [high], height)
        offset = len(vertices)
        vertices.extend(vv)
        faces.extend(tuple(offset + i for i in face) for face in ff)
    return vertices, faces