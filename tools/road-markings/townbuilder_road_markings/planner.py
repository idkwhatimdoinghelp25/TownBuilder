"""Road-marking candidate geometry. Pure Python; metres, AU left-hand traffic.

OSM controls are evidence of control, NOT surveyed paint. All paint dimensions,
setbacks and road widths are estimates requiring user review.
"""
import math
from . import source_core as source

VERSION = '0.2.2'
OWNER = 'TownBuilderRoadMarkings-1'


def width_for(tags):
    try:
        width = float(tags.get('width', ''))
        if math.isfinite(width) and 3 <= width <= 24:
            return width, 'OSM width (not surveyed carriageway edges)'
    except (ValueError, TypeError):
        pass
    try:
        lanes = int(tags.get('lanes', 0))
        if 1 <= lanes <= 6:
            return lanes * 3.2, 'estimated from mapped lane count'
    except (ValueError, TypeError):
        pass
    return (4.0 if tags.get('highway') == 'service' else 7.0), 'default estimated road width'


def eligible(tags):
    return (tags.get('highway') in source.ROADS and
            tags.get('bridge') in (None, 'no') and
            tags.get('tunnel') in (None, 'no') and
            tags.get('layer', '0') in ('0', 0) and
            not any(tags.get(k) in ('no', 'private') for k in ('access', 'vehicle', 'motor_vehicle')))


def tangent(ids, nid, points):
    if ids.count(nid) != 1:
        raise ValueError('Repeated/closed-way node: tangent ambiguous')
    i = ids.index(nid)
    a, b = points[ids[max(0, i-1)]], points[ids[min(len(ids)-1, i+1)]]
    dx, dy = b[0]-a[0], b[1]-a[1]
    length = math.hypot(dx, dy)
    if length < .1:
        raise ValueError('Degenerate road tangent')
    return dx/length, dy/length


def plan(data, project, radius, inferred=True, roundabouts=True, setback=2.0):
    controls = source.plan(data, project, radius, allow_inferred=inferred)
    nodes = {n['id']: n for n in data['roads'] if n['type'] == 'node'}
    ways = {w['id']: w for w in data['roads'] if w['type'] == 'way'}
    points = {nid: source.xy(n, project) for nid, n in nodes.items()}
    result = {'version': VERSION, 'features': [], 'skipped': list(controls['skipped']),
              'acquisition': data['audit'], 'warnings': [
                  'Mapped controls are NOT exact paint locations. Every marking needs visual review.',
                  'Dimensions, setbacks and carriageway alignment are estimated, not Australian standards certification.',
                  'No aerial paint extraction, centre/edge lines, turn arrows or circulating roundabout lane lines in v0.2.2.',
                  'No functional traffic rules. Existing third-party paint is not automatically deduplicated.',
                  'OSM data © OpenStreetMap contributors, ODbL 1.0.']}
    for f in controls['features']:
        wid = f['osm_way']
        tags = ways[wid].get('tags', {})
        width, basis = width_for(tags)
        p, t = f['source_xy'], f['travel']
        result['features'].append(dict(id=f['id'], kind=f['kind'], way=wid,
            center=[p[0]-setback*t[0], p[1]-setback*t[1]], travel=list(t),
            width=width, width_basis=basis, left_half=tags.get('oneway') not in ('yes','1','true','-1'),
            source_node=f['osm_node'], road_tags=tags,
            lane_direction='forward' if sum(a*b for a,b in zip(t,tangent(ways[wid]['nodes'],f['osm_node'],points)))>0 else 'backward',
            evidence='mapped control; paint/setback estimated', tags=f['source_tags'],
            inferred_direction=f['inferred_direction']))
    containing = {}
    for wid, w in ways.items():
        if eligible(w.get('tags', {})):
            for nid in set(w['nodes']):
                containing.setdefault(nid, []).append(wid)
    for nid, n in sorted(nodes.items()):
        tags = n.get('tags', {})
        if max(map(abs,points[nid]))>radius:
            continue
        marked = (tags.get('crossing') in ('zebra', 'uncontrolled') and tags.get('crossing_ref') == 'zebra'
                  or tags.get('crossing') == 'zebra' or tags.get('crossing:markings') == 'zebra')
        if not marked:
            if tags.get('highway') == 'crossing':
                result['skipped'].append({'id': nid, 'reason': 'Crossing type not explicitly zebra; not invented'})
            continue
        try:
            p = points[nid]
            if max(map(abs, p)) > radius:
                continue
            wids = [wid for wid in containing.get(nid, []) if ways[wid].get('tags', {}).get('junction') != 'roundabout']
            neighbors = set()
            for wid in wids:
                ids = ways[wid]['nodes']
                for idx,v in enumerate(ids):
                    if v == nid:
                        if idx: neighbors.add(ids[idx-1])
                        if idx+1 < len(ids): neighbors.add(ids[idx+1])
            if not wids or len(neighbors) != 2:
                raise ValueError('Zebra has ambiguous road branches (not a simple through-road split)')
            ns = sorted(neighbors)
            a,b = points[ns[0]],points[ns[1]]
            va,vb = (a[0]-p[0],a[1]-p[1]),(b[0]-p[0],b[1]-p[1])
            la,lb = math.hypot(*va),math.hypot(*vb)
            if min(la,lb) < .1 or (va[0]*vb[0]+va[1]*vb[1])/(la*lb) > -.8:
                raise ValueError('Zebra split road bends too sharply; manual review')
            dx,dy = b[0]-a[0],b[1]-a[1]
            size = math.hypot(dx,dy)
            w = ways[wids[0]]
            width, basis = width_for(w.get('tags', {}))
            result['features'].append(dict(id='zebra_'+str(nid), kind='zebra', way=w['id'],
                center=list(p), travel=[dx/size,dy/size], width=width,
                source_node=nid, road_tags=w.get('tags',{}), connected_ways=wids,
                width_basis=basis, left_half=False, evidence='explicit mapped zebra; geometry estimated', tags=tags))
        except ValueError as exc:
            result['skipped'].append({'id': nid, 'reason': str(exc)})
    if inferred and roundabouts:
        ringnodes = {nid for w in ways.values() if eligible(w.get('tags', {})) and
                     w.get('tags', {}).get('junction') == 'roundabout' for nid in w['nodes']}
        for wid, w in sorted(ways.items()):
            tags = w.get('tags', {})
            if not eligible(tags) or tags.get('junction') == 'roundabout':
                continue
            width, basis = width_for(tags)
            for idx, near in ((0, 1), (-1, -2)):
                nid = w['nodes'][idx]
                if nid not in ringnodes:
                    continue
                oneway=tags.get('oneway')
                # On forward one-way only the final node is an entry; the first is an exit.
                if oneway in ('yes','1','true') and idx == 0 or oneway == '-1' and idx == -1:
                    continue
                p, q = points[nid], points[w['nodes'][near]]
                dx, dy = p[0]-q[0], p[1]-q[1]
                length = math.hypot(dx, dy)
                distance = max(4.0, width*.6) + setback
                if length < .1:
                    continue
                t = (dx/length, dy/length)
                c = [p[0]-distance*t[0], p[1]-distance*t[1]]
                if max(map(abs, c)) > radius:
                    continue
                result['features'].append(dict(id='roundabout_%s_%s' % (wid, nid), kind='give_way', way=wid,
                    center=c, travel=list(t), width=width, width_basis=basis,
                    left_half=oneway not in ('yes','1','true','-1'), source_node=nid,
                    junction_node=nid, road_tags=tags,
                    lane_direction='backward' if idx==0 else 'forward',
                    evidence='INFERRED roundabout-entry give-way line; not mapped paint', tags=tags,
                    inferred_direction=True))
    if len(result['features']) > 3000:
        raise ValueError('More than 3000 candidates; refusing unbounded geometry')
    return result


def rectangles(feature):
    """Positive-Z quads; stripes parallel to travel for zebra, transverse otherwise."""
    x, y = feature['center']
    tx, ty = feature['travel']
    lx, ly = -ty, tx
    width = feature['width']
    if not all(math.isfinite(v) for v in (x, y, tx, ty, width)) or abs(math.hypot(tx, ty)-1) > 1e-5:
        raise ValueError('Invalid candidate geometry')
    if not 2 <= width <= 24:
        raise ValueError('Unsafe width')
    def quad(a, b, c, d):
        return [(x+u*tx+v*lx, y+u*ty+v*ly) for u, v in ((a,c),(b,c),(b,d),(a,d))]
    if feature['kind'] == 'zebra':
        low,high=feature.get('paint_span',(-width/2+.3,width/2-.3))
        usable = high-low
        count = max(1, int((usable+.45)/.9))
        span = count*.45+(count-1)*.45
        center=(low+high)/2
        return [quad(-1.5, 1.5, center-span/2+i*.9, center-span/2+i*.9+.45) for i in range(count)]
    start, end = feature.get('paint_span',(.2,width/2-.3) if feature['left_half'] else (-width/2+.3,width/2-.3))
    if end-start < .8:
        raise ValueError('Usable incoming carriageway too narrow')
    if feature['kind'] == 'stop':
        return [quad(-.15, .15, start, end)]
    if feature['kind'] != 'give_way':
        raise ValueError('Unsupported marking')
    count = max(1, int((end-start+.3)/.9))
    span = count*.6+(count-1)*.3
    first = (start+end-span)/2
    return [quad(-.1, .1, first+i*.9, first+i*.9+.6) for i in range(count)]


def tessellate(feature, height, radius, lift=.012):
    """Sample road ONLY at <=0.25 m spacing, including quad interior.

    Reject the entire feature rather than bridging a verge/island. This is a
    conservative sampling guard, not a proof against sub-sample mesh holes.
    """
    vertices, faces = [], []
    for quad in rectangles(feature):
        a, b, _, d = quad
        nu = max(1, math.ceil(math.dist(a, b)/.25))
        nv = max(1, math.ceil(math.dist(a, d)/.25))
        offset = len(vertices)
        for i in range(nu+1):
            for j in range(nv+1):
                x = a[0]+(b[0]-a[0])*i/nu+(d[0]-a[0])*j/nv
                y = a[1]+(b[1]-a[1])*i/nu+(d[1]-a[1])*j/nv
                if max(abs(x), abs(y)) > radius-.1:
                    raise ValueError('Marking extends outside map bounds')
                z = height(x, y)
                if z is None or not math.isfinite(z):
                    raise ValueError('No road mesh under entire marking; skipped (no terrain fallback)')
                vertices.append((x, y, z+lift))
        for i in range(nu):
            for j in range(nv):
                k = offset+i*(nv+1)+j
                face = (k, k+nv+1, k+nv+2, k+1)
                zs = [vertices[v][2] for v in face]
                if max(zs)-min(zs) > .2:
                    raise ValueError('Road height discontinuity; skipped')
                faces.append(face)
    return vertices, faces