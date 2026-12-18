"""Blender-independent named-premise inventory and conservative OSM association.

Development core: no Blender operations, scene matching, visual generation or
claim of verified real-world identity. Coordinates reproduce frozen engine 0.5.6.
"""
import math
import xml.etree.ElementTree as ET

OWNER = 'TownBuilderNamedPlaces-1'
SCHEMA = 1
MAX_BYTES = 24 * 1024 * 1024
CATEGORIES = ('shop', 'amenity', 'office', 'tourism', 'leisure', 'craft',
              'healthcare', 'historic', 'industrial', 'club', 'building', 'landuse')
NON_PREMISES_AMENITIES = {'telephone', 'bench', 'waste_basket', 'post_box',
                         'drinking_water', 'bicycle_parking', 'vending_machine',
                         'parking_entrance', 'atm'}
EPS = 1e-7


class GeometryError(ValueError):
    pass


def project_xy(lon, lat, origin):
    for value in (lon, lat, origin['longitude'], origin['latitude']):
        if type(value) not in (float, int) or not math.isfinite(value):
            raise ValueError('Nonfinite/invalid geographic coordinate')
    if not -180 <= lon <= 180 or not -90 <= lat <= 90:
        raise ValueError('Coordinate outside Earth')
    if not -180 < origin['longitude'] < 180 or not -85 < origin['latitude'] < 85:
        raise ValueError('Unsupported origin')
    return ((lon-origin['longitude']) * 111320 * math.cos(math.radians(origin['latitude'])),
            (lat-origin['latitude']) * 111320)


def parse_xml(raw, expected_box=None):
    """Retain all record types; missing relation members remain explicit evidence."""
    if len(raw) > MAX_BYTES or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('Unsafe or oversize XML')
    try:
        root = ET.fromstring(raw)
        if root.tag != 'osm' or root.get('version') != '0.6' or root.find('error') is not None:
            raise ValueError('Not a successful OSM 0.6 response')
        if expected_box is not None:
            bounds = root.find('bounds')
            if bounds is None:
                raise ValueError('Missing response bounds')
            actual = [float(bounds.get(k)) for k in ('minlon', 'minlat', 'maxlon', 'maxlat')]
            if len(expected_box) != 4 or any(not math.isfinite(a) or abs(a-b) > 1e-6
                                           for a, b in zip(actual, expected_box)):
                raise ValueError('Response bounds mismatch')
        records = {}
        for element in root:
            kind = element.tag
            if kind not in ('node', 'way', 'relation'):
                continue
            if element.get('visible', 'true') != 'true':
                raise ValueError('Deleted/invisible record')
            record = {'type': kind, 'id': int(element.attrib['id']), 'tags': {}}
            if element.get('version'):
                record['version'] = int(element.get('version'))
            for tag in element.findall('tag'):
                k, v = tag.attrib['k'], tag.attrib['v']
                if k in record['tags'] and record['tags'][k] != v:
                    raise ValueError('Conflicting tags')
                record['tags'][k] = v
            if kind == 'node':
                record.update(lon=float(element.attrib['lon']), lat=float(element.attrib['lat']))
                project_xy(record['lon'], record['lat'], {'latitude': 0, 'longitude': 0})
            elif kind == 'way':
                record['nodes'] = [int(n.attrib['ref']) for n in element.findall('nd')]
            else:
                record['members'] = [{'type': m.attrib['type'], 'ref': int(m.attrib['ref']),
                                      'role': m.get('role', '')} for m in element.findall('member')]
                if any(m['type'] not in ('node', 'way', 'relation') for m in record['members']):
                    raise ValueError('Invalid relation member type')
            key = (kind, record['id'])
            if key in records and record != records[key]:
                raise ValueError('Conflicting duplicate record')
            records[key] = record
        return records
    except (ET.ParseError, KeyError, TypeError, OverflowError) as exc:
        raise ValueError('Malformed/incomplete OSM XML: ' + str(exc)) from exc


def signed_area(ring):
    return sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(ring, ring[1:]+ring[:1])) / 2


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def on_segment(p, a, b):
    return (abs(cross(a, b, p)) <= EPS and
            min(a[0], b[0])-EPS <= p[0] <= max(a[0], b[0])+EPS and
            min(a[1], b[1])-EPS <= p[1] <= max(a[1], b[1])+EPS)


def segments_intersect(a, b, c, d):
    ab_c, ab_d, cd_a, cd_b = cross(a,b,c), cross(a,b,d), cross(c,d,a), cross(c,d,b)
    return ((ab_c*ab_d < -EPS and cd_a*cd_b < -EPS) or
            any(on_segment(p, u, v) for p,u,v in ((a,c,d),(b,c,d),(c,a,b),(d,a,b))))


def ring_contains(point, ring):
    """Return inside, outside or boundary; boundary must not auto-assign a tenant."""
    inside = False
    for a, b in zip(ring, ring[1:]+ring[:1]):
        if on_segment(point, a, b):
            return 'boundary'
        if (a[1] > point[1]) != (b[1] > point[1]):
            if point[0] < (b[0]-a[0])*(point[1]-a[1])/(b[1]-a[1])+a[0]:
                inside = not inside
    return 'inside' if inside else 'outside'


def edges(ring):
    return list(zip(ring, ring[1:]+ring[:1]))


def rings_touch(a, b):
    return any(segments_intersect(u,v,w,z) for u,v in edges(a) for w,z in edges(b))


def validate_ring(ring):
    if len(ring) < 3 or len(set(ring)) != len(ring) or abs(signed_area(ring)) < EPS:
        raise GeometryError('Degenerate/repeated footprint vertices')
    es = edges(ring)
    for i, (a,b) in enumerate(es):
        for j in range(i+1, len(es)):
            if j == i+1 or i == 0 and j == len(es)-1:
                continue
            if segments_intersect(a,b,*es[j]):
                raise GeometryError('Self-intersecting ring')
    return ring


def stitch_rings(parts):
    """Join split/reversed member ways by exact node IDs; reject branch ambiguity."""
    remaining = [list(p) for p in parts]
    if not remaining:
        return []
    if any(len(p) < 2 for p in remaining):
        raise GeometryError('Short relation member')
    endpoints = {}
    for p in remaining:
        if p[0] != p[-1]:
            for node in (p[0], p[-1]):
                endpoints[node] = endpoints.get(node, 0)+1
    if any(degree != 2 for degree in endpoints.values()):
        raise GeometryError('Open/branched multipolygon members')
    rings = []
    while remaining:
        chain = remaining.pop(0)
        while chain[-1] != chain[0]:
            matches = [(i, p if p[0] == chain[-1] else p[::-1])
                       for i,p in enumerate(remaining) if chain[-1] in (p[0],p[-1])]
            if len(matches) != 1:
                raise GeometryError('Incomplete/ambiguous ring assembly')
            i, member = matches[0]
            remaining.pop(i)
            chain += member[1:]
        if len(set(chain[:-1])) < 3:
            raise GeometryError('Ring has fewer than three unique nodes')
        rings.append(chain[:-1])
    return rings


def geometry(record, records, origin):
    """Return polygons with explicit holes. Site relations are NOT filled polygons."""
    def coords(refs):
        result = []
        for ref in refs:
            node = records.get(('node', ref))
            if node is None:
                raise GeometryError('Missing node ' + str(ref))
            result.append(project_xy(node['lon'], node['lat'], origin))
        return validate_ring(result)

    if record['type'] == 'node':
        return {'point': project_xy(record['lon'], record['lat'], origin), 'polygons': []}
    if record['type'] == 'way':
        refs = record['nodes']
        if len(refs) < 4 or refs[0] != refs[-1]:
            raise GeometryError('Not a closed footprint/site way')
        return {'polygons': [{'outer': coords(refs[:-1]), 'holes': []}]}
    if record['tags'].get('type') != 'multipolygon':
        raise GeometryError('Non-multipolygon relation requires explicit member association')
    parts = {'outer': [], 'inner': []}
    used = set()
    for member in record['members']:
        role = member['role'] or 'outer'
        if role not in parts:
            # OSM label/admin_centre nodes do not describe a boundary.
            if member['type'] == 'node' and role in ('label', 'admin_centre'):
                continue
            raise GeometryError('Unsupported multipolygon role: ' + role)
        key = (member['type'], member['ref'])
        if member['type'] != 'way' or key not in records or key in used:
            raise GeometryError('Missing/duplicate/non-way boundary member ' + str(key))
        used.add(key)
        parts[role].append(records[key]['nodes'])
    outer = [coords(r) for r in stitch_rings(parts['outer'])]
    inner = [coords(r) for r in stitch_rings(parts['inner'])]
    if not outer:
        raise GeometryError('No complete outer boundary')
    for i,a in enumerate(outer):
        for b in outer[i+1:]:
            if rings_touch(a,b) or ring_contains(a[0], b) != 'outside' or ring_contains(b[0],a) != 'outside':
                raise GeometryError('Overlapping/touching outer rings unsupported')
    polygons = [{'outer': ring, 'holes': []} for ring in outer]
    for hole in inner:
        candidates = [p for p in polygons if all(ring_contains(v,p['outer']) == 'inside' for v in hole)
                      and not rings_touch(hole, p['outer'])]
        if len(candidates) != 1:
            raise GeometryError('Inner ring not strictly inside one outer ring')
        polygon = candidates[0]
        for previous in polygon['holes']:
            if rings_touch(hole,previous) or ring_contains(hole[0],previous) != 'outside' or ring_contains(previous[0],hole) != 'outside':
                raise GeometryError('Overlapping/nested holes unsupported')
        polygon['holes'].append(hole)
    return {'polygons': polygons}


def contains(point, shape):
    result = 'outside'
    for polygon in shape['polygons']:
        hit = ring_contains(point, polygon['outer'])
        if hit == 'boundary':
            result = 'boundary'
        if hit != 'inside':
            continue
        holes = [ring_contains(point, h) for h in polygon['holes']]
        if 'boundary' in holes:
            result = 'boundary'
        elif 'inside' not in holes:
            return 'inside'
    return result


def intersects_square(shape, radius):
    if 'point' in shape:
        return all(abs(v) <= radius for v in shape['point'])
    square = [(-radius,-radius), (radius,-radius), (radius,radius), (-radius,radius)]
    return (any(contains(p,shape) != 'outside' for p in square) or
            any(any(all(abs(v) <= radius for v in p) for p in polygon['outer']) or
                rings_touch(polygon['outer'], square) for polygon in shape['polygons']))


def lifecycle(tags):
    for prefix in ('disused', 'abandoned', 'demolished', 'removed', 'construction', 'proposed'):
        if tags.get(prefix) == 'yes' or any(k.startswith(prefix+':') for k in tags):
            return prefix + '_review'
    if tags.get('shop') in ('vacant', 'no') or tags.get('amenity') in ('no', 'closed'):
        return 'inactive_review'
    if any(k in tags for k in ('old_name', 'was:name', 'end_date', 'opening_date', 'fixme')):
        return 'conflict_or_date_review'
    return 'mapped_current_unverified'


def named_premise(tags):
    if not any(tags.get(k) for k in ('name', 'official_name', 'brand', 'operator')):
        return False
    if tags.get('amenity') in NON_PREMISES_AMENITIES:
        return False
    if (tags.get('type') in ('route', 'boundary') or tags.get('site') == 'traffic_signals' or
            tags.get('type') == 'site' and 'traffic signals' in tags.get('name','').lower()):
        return False
    return (any(k in tags for k in CATEGORIES) or
            any(k.split(':',1)[0] in ('disused','abandoned','demolished','removed') and
                ':' in k and k.split(':',1)[1] in CATEGORIES for k in tags) or
            tags.get('type') == 'site')


def source_id(record):
    return record['type'] + '/' + str(record['id'])


def inventory(records, origin, radius):
    """Whole-bounds source inventory. A source association never confirms a scene match."""
    if type(radius) not in (float,int) or not math.isfinite(radius) or radius <= 0:
        raise ValueError('Invalid map half extent')
    shapes, errors = {}, {}
    relevant = [r for r in records.values() if named_premise(r['tags']) or
                r['tags'].get('building') not in (None, 'no')]
    for record in relevant:
        sid = source_id(record)
        try:
            shapes[sid] = geometry(record, records, origin)
        except GeometryError as exc:
            errors[sid] = str(exc)
    # A tagged member way of a valid building multipolygon is not a second building.
    member_of = {}
    buildings = {}
    for record in relevant:
        sid = source_id(record)
        if (record['tags'].get('building') in (None,'no') or sid not in shapes or
                not shapes[sid]['polygons']):
            continue
        buildings[sid] = record
        if record['type'] == 'relation':
            for m in record['members']:
                if m['type'] == 'way' and m['role'] in ('', 'outer', 'inner'):
                    member_of['way/'+str(m['ref'])] = sid
    buildings = {sid:r for sid,r in buildings.items() if sid not in member_of}
    places, unresolved = [], []
    for record in relevant:
        tags, sid = record['tags'], source_id(record)
        if not named_premise(tags):
            continue
        entry = {'id': sid, 'name': tags.get('name') or tags.get('official_name') or tags.get('brand') or tags.get('operator'),
                 'identity_status': 'mapped_label_not_independently_verified', 'tags': tags,
                 'lifecycle': lifecycle(tags), 'source_buildings': [],
                 'scene_match': 'not_inspected', 'appearance': 'no_reference_acquired',
                 'evidence': [], 'replacement_eligible': False}
        if sid not in shapes:
            entry['association'] = 'unresolved_geometry'
            entry['evidence'].append(errors.get(sid, 'Missing geometry'))
            unresolved.append(entry)
            continue
        shape = shapes[sid]
        if not intersects_square(shape, radius):
            continue
        if sid in buildings or sid in member_of:
            entry['source_buildings'] = [member_of.get(sid,sid)]
            entry['association'] = 'named_source_footprint'
            entry['evidence'].append('Name/category and building geometry on same mapped feature')
        elif 'point' in shape:
            hits = [(bid,contains(shape['point'], shapes[bid])) for bid in buildings]
            inside = [bid for bid,hit in hits if hit == 'inside']
            boundary = [bid for bid,hit in hits if hit == 'boundary']
            entry['source_buildings'] = inside
            if len(inside) == 1 and not boundary:
                entry['association'] = 'point_inside_source_building'
                entry['evidence'].append('Mapped point strictly within one mapped footprint; not proof of tenancy extent')
            elif inside or boundary:
                entry['association'] = 'ambiguous_overlapping_or_boundary'
                entry['evidence'].append({'inside': inside, 'boundary': boundary})
            else:
                entry['association'] = 'off_footprint_unresolved'
                entry['evidence'].append('No containing footprint; nearest building deliberately NOT assigned')
        else:
            contained = []
            for bid in buildings:
                bs = shapes[bid]
                if all(contains(v,shape) == 'inside' for p in bs['polygons'] for v in p['outer']) and not any(
                    rings_touch(p['outer'],q['outer']) or any(rings_touch(p['outer'],h) for h in q['holes'])
                    for p in bs['polygons'] for q in shape['polygons']):
                    contained.append(bid)
            entry['source_buildings'] = contained
            entry['association'] = 'site_contains_buildings_review' if contained else 'site_without_building_association'
            entry['evidence'].append('Site containment is context, not authority to brand every contained building')
        entry['geometry'] = shape
        places.append(entry)
    occupancies = {}
    for entry in places:
        if entry['association'] not in ('named_source_footprint', 'point_inside_source_building'):
            continue
        for bid in entry['source_buildings']:
            occupancies.setdefault(bid,[]).append(entry['id'])
    by_id = {e['id']:e for e in places}
    for bid, identities in occupancies.items():
        if len(identities) > 1:
            for sid in identities:
                by_id[sid]['shared_building_review'] = identities
                by_id[sid]['evidence'].append('Multiple mapped identities; may be tenants, duplicate listings or parent/tenant. No whole-shell branding.')
    # Explicit site relation membership retained even when no polygon can be made.
    for entry in unresolved:
        record = records[(entry['id'].split('/')[0], int(entry['id'].split('/')[1]))]
        if record['type'] == 'relation' and record['tags'].get('type') == 'site':
            entry['explicit_members'] = record['members']
    return {'schema': SCHEMA, 'origin': origin, 'half_extent_m': radius,
            'places': places, 'unresolved_geometry': unresolved,
            'building_footprints': {sid: shapes[sid] for sid in buildings if intersects_square(shapes[sid],radius)},
            'geometry_errors': errors,
            'source_coverage': 'OSM snapshot only; not proof of real-world completeness',
            'scene_geometry_inspected': False}