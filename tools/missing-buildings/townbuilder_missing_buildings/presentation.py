"""Human-readable review names and honest audit anchors; never snap to a neighbour."""
import math
from . import core


def readable_name(place):
    text=' '.join(''.join(c if c.isprintable() else ' ' for c in str(place.get('name') or 'Unnamed place')).split())
    # Blender ID limits are byte-based on supported versions; leave suffix room.
    return (text or 'Unnamed place').encode('utf-8')[:48].decode('utf-8',errors='ignore')


def anchor(shape):
    if 'point' in shape:
        return list(shape['point']), 'Mapped point — unchanged'
    polygons=shape.get('polygons',[])
    if not polygons: raise core.GeometryError('No source polygon for audit pin')
    polygon=max(polygons,key=lambda p:abs(core.signed_area(p['outer']))-sum(abs(core.signed_area(h)) for h in p['holes']))
    single={'polygons':[polygon]}
    ring=polygon['outer']
    centre=[sum(p[i] for p in ring)/len(ring) for i in (0,1)]
    if core.contains(centre,single)=='inside':
        return centre, 'Inside mapped area — not an entrance'
    # A vertex mean can fall in a courtyard or outside a concave footprint.
    # Mid-slab scanlines avoid vertices; select the widest verified interior gap.
    levels=sorted({p[1] for r in [ring]+polygon['holes'] for p in r})
    best=None
    for low,high in zip(levels,levels[1:]):
        if high-low<=core.EPS: continue
        y=(low+high)/2
        crossings=[]
        for r in [ring]+polygon['holes']:
            for a,b in core.edges(r):
                if (a[1]>y)!=(b[1]>y):
                    crossings.append(a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]))
        crossings.sort()
        for left,right in zip(crossings,crossings[1:]):
            point=[(left+right)/2,y]
            if right-left>core.EPS and core.contains(point,single)=='inside':
                if best is None or right-left>best[0]: best=(right-left,point)
    if best is None: raise core.GeometryError('Could not find a verified interior audit anchor')
    return best[1], 'Inside mapped area — not an entrance'


def review_status(place):
    if place.get('matched_object'):
        if place.get('shared_building_review'): return 'Shared building — review tenants'
        return 'Building match — review'
    association=place.get('association','')
    if association.startswith('site_'): return 'Site location only — building unconfirmed'
    if association=='ambiguous_overlapping_or_boundary': return 'Ambiguous building — review'
    return 'Source location only — no confirmed building'


def pin_height(point, matched, surface_z, global_top):
    """Avoid high-floating unmatched labels; retain explicit fallback provenance."""
    hit=surface_z(point)
    if hit is not None and math.isfinite(hit):
        return hit+0.6, 'Actual scene surface + 0.6 m'
    if matched is not None:
        return matched['zmax']+0.6, 'Matched building maximum height — surface hit unavailable'
    return global_top, 'Floating fallback — no surface hit; inspect in top view'