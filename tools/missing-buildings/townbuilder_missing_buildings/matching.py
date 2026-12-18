"""Deterministic source/scene footprint comparison; no nearest-object assignment."""
import hashlib
import json
import math
from . import core as g


def bounds(shape):
    points=[v for p in shape['polygons'] for v in p['outer']]
    if not points: raise g.GeometryError('No polygon footprint')
    return (min(p[0] for p in points),min(p[1] for p in points),
            max(p[0] for p in points),max(p[1] for p in points))


def bounds_overlap(a,b):
    return min(a[2],b[2]) > max(a[0],b[0]) and min(a[3],b[3]) > max(a[1],b[1])


def area(shape):
    return sum(abs(g.signed_area(p['outer']))-sum(abs(g.signed_area(h)) for h in p['holes'])
               for p in shape['polygons'])


def triangulate(ring):
    """Ear clipping for already validated simple rings, no external dependencies."""
    ring=list(ring)
    g.validate_ring(ring)
    # Remove collinear points; they are not ears and add no area.
    changed=True
    while changed and len(ring)>3:
        changed=False
        for i in range(len(ring)):
            if abs(g.cross(ring[i-1],ring[i],ring[(i+1)%len(ring)]))<g.EPS:
                ring.pop(i)
                changed=True
                break
    if g.signed_area(ring)<0: ring.reverse()
    result=[]
    while len(ring)>3:
        for i,b in enumerate(ring):
            a,c=ring[i-1],ring[(i+1)%len(ring)]
            if g.cross(a,b,c)<=g.EPS: continue
            other=[p for j,p in enumerate(ring) if j not in ((i-1)%len(ring),i,(i+1)%len(ring))]
            if any(g.cross(a,b,p)>=-g.EPS and g.cross(b,c,p)>=-g.EPS and g.cross(c,a,p)>=-g.EPS for p in other):
                continue
            result.append([a,b,c])
            ring.pop(i)
            break
        else:
            raise g.GeometryError('Could not triangulate footprint safely')
    result.append(ring)
    return result


def clip_convex(subject,clip):
    """Sutherland-Hodgman for convex clipping polygons/triangles, CCW."""
    out=list(subject)
    clip=list(clip)
    if g.signed_area(clip)<0: clip.reverse()
    for a,b in g.edges(clip):
        source,out=out,[]
        if not source: break
        previous=source[-1]
        dp=g.cross(a,b,previous)
        for current in source:
            dc=g.cross(a,b,current)
            prev_inside,cur_inside=dp>=-g.EPS,dc>=-g.EPS
            if prev_inside != cur_inside:
                denom=dp-dc
                if abs(denom)<1e-14: raise g.GeometryError('Unstable polygon intersection')
                t=dp/denom
                out.append((previous[0]+t*(current[0]-previous[0]),previous[1]+t*(current[1]-previous[1])))
            if cur_inside: out.append(current)
            previous,dp=current,dc
    return out


def signed_triangles(shape):
    result=[]
    for p in shape['polygons']:
        result.extend((tri,1) for tri in triangulate(p['outer']))
        for h in p['holes']: result.extend((tri,-1) for tri in triangulate(h))
    return result


def intersection(a,b):
    if not bounds_overlap(bounds(a),bounds(b)): return 0.
    ta,tb=signed_triangles(a),signed_triangles(b)
    if len(ta)*len(tb)>100000:
        raise g.GeometryError('Footprint too complex for bounded comparison')
    total=0.
    for x,sx in ta:
        for y,sy in tb:
            ring=clip_convex(x,y)
            if len(ring)>=3: total+=sx*sy*abs(g.signed_area(ring))
    return max(0.,min(area(a),area(b),total))


def similarity(a,b):
    aa,bb=area(a),area(b)
    common=intersection(a,b)
    if min(aa,bb)<=g.EPS: raise g.GeometryError('Degenerate footprint area')
    return {'intersection_m2':common,'source_area_m2':aa,'scene_area_m2':bb,
            'iou':common/(aa+bb-common),'source_coverage':common/aa,'scene_coverage':common/bb}


def footprint(vertices,faces):
    """Recover a frozen HOUSE mesh's planar base from lower wall edges.

    vertices are world-space XYZ. Modified/nonplanar/unsupported meshes must be
    reported, not approximated by a convex hull or bounding rectangle.
    """
    if not vertices or not faces or any(len(v)!=3 or any(not math.isfinite(x) for x in v) for v in vertices):
        raise g.GeometryError('Invalid building mesh')
    zmin=min(v[2] for v in vertices)
    low={i for i,v in enumerate(vertices) if abs(v[2]-zmin)<1e-5}
    parts=[]
    for face in faces:
        if any(type(i) is not int or i<0 or i>=len(vertices) for i in face):
            raise g.GeometryError('Invalid mesh face')
        if not any(i in low for i in face) or not any(i not in low for i in face): continue
        for a,b in zip(face,face[1:]+face[:1]):
            if a in low and b in low: parts.append([a,b])
    rings=g.stitch_rings(parts)
    if len(rings)!=1:
        raise g.GeometryError('Expected one unambiguous planar building base')
    ring=g.validate_ring([tuple(vertices[i][:2]) for i in rings[0]])
    return {'polygons':[{'outer':ring,'holes':[]}]}


def signature(vertices,faces):
    return hashlib.sha256(json.dumps({'vertices':vertices,'faces':faces},sort_keys=True,
                                     separators=(',',':'),allow_nan=False).encode()).hexdigest()


def associate(source,scene_buildings,radius):
    """scene_buildings: ID -> {footprint, signature}. No IDs imply source identity."""
    proposals={}
    sbounds={sid:bounds(v['footprint']) for sid,v in scene_buildings.items()}
    for sid,shape in source['building_footprints'].items():
        box=bounds(shape)
        if any(abs(v)>=radius-1e-5 for p in shape['polygons'] for vtx in p['outer'] for v in vtx):
            proposals[sid]={'status':'boundary_clipped_review','candidates':[]}
            continue
        candidates=[]
        for oid,building in scene_buildings.items():
            if not bounds_overlap(box,sbounds[oid]): continue
            try:
                scores=similarity(shape,building['footprint'])
                if scores['intersection_m2']>g.EPS:
                    candidates.append(dict(object=oid,signature=building['signature'],**scores))
            except g.GeometryError as exc:
                candidates.append({'object':oid,'iou':0,'error':str(exc)})
        candidates.sort(key=lambda c:(-c['iou'],c['object']))
        supported=[c for c in candidates if 'error' not in c]
        # An overlapping second object can be an old duplicate; high IoU of one
        # does not make suppressing just that one safe. Require no substantial rival.
        if supported and supported[0]['iou']>=.90 and not any(c['source_coverage']>.10 for c in supported[1:]):
            status='strong_spatial_association_not_identity_proof'
        else:
            status='ambiguous_geometry' if candidates else 'no_overlapping_scene_building'
        proposals[sid]={'status':status,'candidates':candidates}
    # Multiple source footprints claiming one original also prevent suppression.
    claims={}
    for sid,p in proposals.items():
        if p['status']=='strong_spatial_association_not_identity_proof':
            claims.setdefault(p['candidates'][0]['object'],[]).append(sid)
    for oid,ids in claims.items():
        if len(ids)>1:
            for sid in ids:
                proposals[sid]['status']='multiple_source_claims_review'
                proposals[sid]['conflicting_source_ids']=ids
    return proposals