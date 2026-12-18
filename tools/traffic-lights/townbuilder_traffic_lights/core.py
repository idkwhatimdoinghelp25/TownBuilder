"""Independent, standard-library source acquisition and signal-set planning.

No Blender import, hard-coded location or functional signal phases.
"""
import copy
import hashlib
import heapq
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

VERSION = '0.1.0'
OWNER = 'TownBuilderTrafficLights-1'
CACHE = 'traffic_lights_cache'
MAP_API = 'https://api.openstreetmap.org/api/0.6/map'
ENDPOINTS = ('https://overpass-api.de/api/interpreter',
             'https://overpass.private.coffee/api/interpreter')
MAX_BYTES = 16 * 1024 * 1024
ROADS = {'motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'residential',
         'unclassified', 'living_street', 'service', 'motorway_link', 'trunk_link',
         'primary_link', 'secondary_link', 'tertiary_link'}


def digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def write_new(folder, prefix, value):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (prefix + '_' + uuid4().hex + '.json')
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
    return str(path)


class AcquisitionError(ValueError):
    def __init__(self, message, audit):
        super().__init__(message)
        self.audit = audit


def validate_project(project, radius):
    if not isinstance(project, dict):
        raise ValueError('Missing saved TownBuilder origin')
    for key, limit in (('latitude', 85), ('longitude', 180)):
        value = project.get(key)
        if type(value) not in (float, int) or not math.isfinite(value) or abs(value) >= limit:
            raise ValueError('Invalid origin: ' + key)
    if type(radius) not in (float, int) or not math.isfinite(radius) or not 30 <= radius <= 3200:
        raise ValueError('Supported half extent: 30–3200 metres')


def xy(node, project):
    return ((node['lon'] - project['longitude']) * 111320 * math.cos(math.radians(project['latitude'])),
            (node['lat'] - project['latitude']) * 111320)


def boxes(project, radius):
    validate_project(project, radius)
    count = max(1, math.ceil(radius / 800))
    unit = 2 * radius / count
    scale = 111320 * math.cos(math.radians(project['latitude']))
    result = []
    for y in range(count):
        for x in range(count):
            west, south = -radius + x * unit, -radius + y * unit
            box = (project['latitude'] + south / 111320, project['longitude'] + west / scale,
                   project['latitude'] + (south + unit) / 111320, project['longitude'] + (west + unit) / scale)
            map_url(box)
            result.append(box)
    return result


def map_url(box):
    south, west, north, east = box
    if not all(math.isfinite(v) for v in box) or not (-90 < south < north < 90 and -180 < west < east < 180):
        raise ValueError('Invalid geographic request bounds')
    if (north - south) * (east - west) > .25:
        raise ValueError('OSM map API area limit exceeded')
    return MAP_API + '?bbox=' + ','.join(str(v) for v in (west, south, east, north))


def query_for(box, phase):
    bounds = ','.join(str(v) for v in box)
    if phase == 'roads':
        return f'[out:json][timeout:20];way[highway]({bounds});out meta;>;out meta qt;'
    if phase != 'controls':
        raise ValueError('Unknown acquisition phase')
    selectors = ('[highway=traffic_signals]', '[traffic_signals]', '["traffic_signals:direction"]',
                 '[highway=crossing]', '[crossing=traffic_signals]', '["crossing:signals"=yes]')
    return '[out:json][timeout:20];(' + ''.join(f'node{s}({bounds});' for s in selectors) + ');out meta;'


def classify(tags):
    # Crossings are evidence/context, NEVER automatically vehicle heads.
    if tags.get('highway') == 'crossing' or tags.get('crossing') == 'traffic_signals' or tags.get('crossing:signals') == 'yes':
        return 'crossing'
    if tags.get('highway') == 'traffic_signals' or 'traffic_signals' in tags or 'traffic_signals:direction' in tags:
        return 'signal'
    return None


def validate_response(data, phase):
    if not isinstance(data, dict) or data.get('remark') or data.get('error') or not isinstance(data.get('elements'), list):
        raise ValueError('Incomplete/invalid response, not an empty inventory')
    records = {}
    for item in data['elements']:
        if not isinstance(item, dict) or type(item.get('id')) is not int or item.get('type') not in ('node', 'way'):
            raise ValueError('Malformed OSM record')
        if not isinstance(item.get('tags', {}), dict):
            raise ValueError('Malformed OSM tags')
        if phase == 'controls' and item['type'] != 'node':
            raise ValueError('Non-node in signal point inventory')
        if item['type'] == 'node':
            for key, limit in (('lat', 90), ('lon', 180)):
                v = item.get(key)
                if type(v) not in (int, float) or not math.isfinite(v) or abs(v) > limit:
                    raise ValueError('Invalid node coordinate')
        key = (item['type'], item['id'])
        if key in records and records[key] != item:
            raise ValueError('Conflicting duplicate OSM record')
        records[key] = item
    if phase == 'roads':
        for (kind, _), item in records.items():
            if kind == 'way' and (not isinstance(item.get('nodes'), list) or len(item['nodes']) < 2 or
                                 any(('node', ref) not in records for ref in item['nodes'])):
                raise ValueError('Missing way member geometry')
    return list(records.values())


def parse_map_xml(payload, box):
    if len(payload) > MAX_BYTES or b'<!DOCTYPE' in payload.upper() or b'<!ENTITY' in payload.upper():
        raise ValueError('Oversized or unsafe XML response')
    try:
        root = ET.fromstring(payload)
        if root.tag != 'osm' or root.attrib.get('version') != '0.6' or root.find('error') is not None:
            raise ValueError('Not a successful OSM map response')
        boundary = root.find('bounds')
        if boundary is None:
            raise ValueError('Missing map bounds')
        actual = [float(boundary.attrib[k]) for k in ('minlat', 'minlon', 'maxlat', 'maxlon')]
        if any(abs(a - b) > 1e-6 for a, b in zip(actual, box)):
            raise ValueError('Response bounds mismatch')
        elements = []
        for item in root:
            if item.tag not in ('node', 'way'):
                continue
            if item.attrib.get('visible', 'true') != 'true':
                raise ValueError('Invisible/deleted OSM record')
            tags = {}
            for tag in item.findall('tag'):
                k, v = tag.attrib['k'], tag.attrib['v']
                if k in tags and tags[k] != v:
                    raise ValueError('Conflicting tags')
                tags[k] = v
            if item.tag == 'way' and 'highway' not in tags:
                continue
            record = {'type': item.tag, 'id': int(item.attrib['id']), 'tags': tags}
            if 'version' in item.attrib:
                record['version'] = int(item.attrib['version'])
            if item.tag == 'node':
                record.update(lat=float(item.attrib['lat']), lon=float(item.attrib['lon']))
            else:
                record['nodes'] = [int(n.attrib['ref']) for n in item.findall('nd')]
            elements.append(record)
        data = {'elements': elements, 'map_bounds': list(box)}
        validate_response(data, 'roads')
        return data
    except (ET.ParseError, KeyError, TypeError, OverflowError) as exc:
        raise ValueError('Malformed/incomplete OSM XML: ' + str(exc)) from exc


def request_cached(root, query, phase, offline=False, refresh=False, opener=None,
                   sleep=time.sleep, cancelled=None):
    opener = opener or urllib.request.urlopen
    folder = Path(root) / CACHE
    key = digest('traffic-lights-schema-1|' + phase + '|' + query)
    audit = {'query': query, 'phase': phase, 'time_utc': now(), 'attempts': [], 'complete': False}

    def checked(data):
        if phase == 'map':
            expected = list(map(float, urllib.parse.parse_qs(urllib.parse.urlparse(query).query)['bbox'][0].split(',')))
            expected = [expected[1], expected[0], expected[3], expected[2]]
            actual = data.get('map_bounds')
            if not isinstance(actual, list) or len(actual) != 4 or any(abs(a - b) > 1e-8 for a, b in zip(actual, expected)):
                raise ValueError('Cached map bounds mismatch')
        return validate_response(data, 'roads' if phase == 'map' else phase)

    if not refresh or offline:
        for path in sorted(folder.glob(key + '_*.json'), key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True):
            try:
                saved = json.loads(path.read_text(encoding='utf-8'))
                if saved['query'] != query or saved['phase'] != phase or saved['sha256'] != digest(json.dumps(saved['payload'], sort_keys=True)):
                    raise ValueError('Cache query/hash mismatch')
                items = checked(saved['payload'])
                audit.update(complete=True, cache_reused=True, path=str(path), fetched_at=saved['fetched_at'])
                return items, audit
            except (ValueError, KeyError, TypeError, OSError) as exc:
                audit['attempts'].append({'cache': path.name, 'error': str(exc)})
    if not offline:
        for endpoint in ((MAP_API,) if phase == 'map' else ENDPOINTS):
            for attempt in range(2):
                if cancelled and cancelled():
                    raise AcquisitionError('Cancelled; previous output unchanged', audit)
                info = {'endpoint': endpoint, 'attempt': attempt + 1}
                transient = False
                try:
                    req = urllib.request.Request(query if phase == 'map' else endpoint,
                        data=None if phase == 'map' else urllib.parse.urlencode({'data': query}).encode(),
                        headers={'User-Agent': 'TownBuilder-TrafficLights/' + VERSION})
                    with opener(req, timeout=50 if phase == 'map' else 30) as response:
                        payload = response.read(MAX_BYTES + 1)
                        info['http_status'] = getattr(response, 'status', 200)
                    if len(payload) > MAX_BYTES:
                        raise ValueError('Response exceeds 16 MiB')
                    if phase == 'map':
                        vals = [float(v) for v in urllib.parse.parse_qs(urllib.parse.urlparse(query).query)['bbox'][0].split(',')]
                        data = parse_map_xml(payload, (vals[1], vals[0], vals[3], vals[2]))
                    else:
                        data = json.loads(payload)
                    items = checked(data)
                    fetched = now()
                    path = write_new(folder, key, {'schema': 1, 'query': query, 'phase': phase,
                        'payload': data, 'sha256': digest(json.dumps(data, sort_keys=True)), 'fetched_at': fetched})
                    info.update(success=True, bytes=len(payload), response_sha256=digest(payload))
                    audit['attempts'].append(info)
                    audit.update(complete=True, cache_reused=False, path=path, fetched_at=fetched)
                    return items, audit
                except urllib.error.HTTPError as exc:
                    info.update(error=str(exc), http_status=exc.code, excerpt=exc.read(1000).decode(errors='replace'))
                    transient = exc.code in (429, 500, 502, 503, 504)
                except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                    info['error'] = str(exc)
                    transient = True
                except (ValueError, OSError) as exc:
                    info['error'] = str(exc)
                audit['attempts'].append(info)
                if not transient or attempt:
                    break
                sleep(2)
    audit['diagnostic_path'] = write_new(folder, 'unavailable_' + key, audit)
    raise AcquisitionError('Source unavailable, NOT confirmed zero signals; see ' + audit['diagnostic_path'], audit)


def acquire(root, project, radius, offline=False, refresh=False, opener=None, sleep=time.sleep, cancelled=None):
    tile_boxes = boxes(project, radius)
    audit = {'version': VERSION, 'project': project, 'radius_m': radius, 'time_utc': now(),
             'attribution': '© OpenStreetMap contributors, ODbL 1.0', 'routes': []}
    for route in ('official-osm-map-api', 'overpass-fallback'):
        records, controls = {}, {}
        route_audit = {'source': route, 'tiles': []}
        audit['routes'].append(route_audit)
        try:
            for index, box in enumerate(tile_boxes):
                if cancelled and cancelled():
                    raise AcquisitionError('Cancelled', route_audit)
                if index and not offline:
                    sleep(.5)
                phases = ('map',) if route == 'official-osm-map-api' else ('controls', 'roads')
                for phase in phases:
                    query = map_url(box) if phase == 'map' else query_for(box, phase)
                    items, receipt = request_cached(root, query, phase, offline, refresh, opener, sleep, cancelled)
                    route_audit['tiles'].append(receipt)
                    for item in items:
                        key = (item['type'], item['id'])
                        target = controls if phase == 'controls' else records
                        if key in target and target[key] != item:
                            raise AcquisitionError('OSM records changed between tiles; refresh required', route_audit)
                        target[key] = item
                        if phase == 'map' and item['type'] == 'node' and classify(item.get('tags', {})):
                            south, west, north, east = box
                            if south <= item['lat'] <= north and west <= item['lon'] <= east:
                                controls[key] = item
            audit.update(source=route, controls_complete=True, context_complete=True,
                         inventory_nodes=len(controls), tile_count=len(tile_boxes))
            audit['receipt_path'] = write_new(Path(root) / CACHE, 'acquisition_success', audit)
            return {'controls': list(controls.values()), 'roads': list(records.values()), 'audit': audit}
        except AcquisitionError as exc:
            route_audit['failure'] = exc.audit if exc.audit is not route_audit else {'error': str(exc)}
            if cancelled and cancelled():
                raise
    audit.update(controls_complete=False, context_complete=False)
    audit['diagnostic_path'] = write_new(Path(root) / CACHE, 'acquisition_failure', audit)
    raise AcquisitionError('All sources unavailable; NOT zero signals. Previous output retained.', audit)


def recover_scene(metadata, blend_file='', abspath=None, override=''):
    abspath = abspath or (lambda p: str(Path(p).expanduser()))
    project = json.loads(metadata.get('tb048_project', 'null'))
    radius = float(metadata.get('tb045_expected_width_m', 0)) / 2
    validate_project(project, radius)
    raw = metadata.get('tb048', {})
    if not hasattr(raw, 'get'):
        raw = {}
    candidates = [override] if override.strip() else [raw.get('cache', ''),
        str(Path(abspath(metadata['tb2_output'])).parent.parent) if metadata.get('tb2_output') else '',
        str(Path(abspath(blend_file)).parent) if blend_file else '']
    roots = [Path(abspath(p)).expanduser() for p in candidates if isinstance(p, str) and p.strip()]
    roots = [p for p in roots if p.is_dir()]
    if not roots:
        raise ValueError('Saved cache root unavailable; choose Moved cache root. No map regeneration needed.')
    root = max(roots, key=lambda p: (int((p / CACHE).is_dir()), int((p / 'sources').is_dir())))
    return project, radius, str(root)


def road_ok(tags):
    return (tags.get('highway') in ROADS and tags.get('tunnel') in (None, 'no') and
            tags.get('bridge') in (None, 'no') and tags.get('layer', '0') in ('0', 0) and
            tags.get('junction') != 'roundabout' and
            not any(tags.get(k) in ('no', 'private') for k in ('access', 'vehicle', 'motor_vehicle')))


def unit(dx, dy):
    length = math.hypot(dx, dy)
    if length < .01:
        raise ValueError('Degenerate road tangent')
    return dx / length, dy / length


def permitted(tags, direction):
    value = tags.get('oneway', 'no')
    if value not in ('no', '0', 'false', 'yes', '1', 'true', '-1'):
        raise ValueError('Conditional/unknown one-way direction; manual review required')
    return not (value in ('yes', '1', 'true') and direction == -1 or value == '-1' and direction == 1)


def plan(source, project, radius, allow_inferred=True):
    validate_project(project, radius)
    if not source['audit'].get('controls_complete') or not source['audit'].get('context_complete'):
        raise ValueError('Incomplete source; no partial map preview')
    records = validate_response({'elements': source['roads']}, 'roads')
    nodes = {e['id']: e for e in records if e['type'] == 'node'}
    ways = {e['id']: e for e in records if e['type'] == 'way' and road_ok(e.get('tags', {}))}
    points = {nid: xy(n, project) for nid, n in nodes.items()}
    containing, graph, edge_ways = {}, {}, {}
    for wid, way in ways.items():
        for nid in way['nodes']:
            containing.setdefault(nid, set()).add(wid)
        for a, b in zip(way['nodes'], way['nodes'][1:]):
            length = math.dist(points[a], points[b])
            if length < .01:
                continue
            graph.setdefault(a, {})[b] = length
            graph.setdefault(b, {})[a] = length
            edge_ways.setdefault((a, b), []).append((wid, 1))
            edge_ways.setdefault((b, a), []).append((wid, -1))
    controls = {n['id']: n for n in source['controls'] if max(map(abs, xy(n, project))) <= radius}
    signal_ids = {nid for nid, n in controls.items() if classify(n.get('tags', {})) == 'signal'}
    result = {'version': VERSION, 'mode': 'whole_map', 'features': [], 'skipped': [], 'context': [],
              'mapped_signal_nodes': len(signal_ids), 'mapped_crossing_nodes': 0, 'acquisition': source['audit'],
              'warnings': ['Static editable signal sets; no animation, phases, traffic simulation or AI compliance.',
                           'Source nodes are not physical pole counts. Pole positions, counts and styling are inferred.',
                           'Actual road/building mesh fit and explicit approval required.']}

    def feature(nid, p, travel, wid, suffix='', inferred=False, description='Mapped directional approach'):
        return {'id': 'osm_' + str(nid) + suffix, 'kind': 'traffic_signals', 'osm_node': nid, 'osm_way': wid,
                'source_tags': controls[nid].get('tags', {}), 'source_xy': list(p), 'xy': list(p),
                'source_latlon': [controls[nid]['lat'], controls[nid]['lon']], 'travel': list(travel),
                'left': [-travel[1], travel[0]], 'normal': [-travel[0], -travel[1]],
                'inferred_direction': inferred, 'inferred_placement': True, 'footprint_radius_m': .48,
                'evidence': description + '; generic pole/head position and layout inferred, not surveyed',
                'set_id': 'source_' + str(nid)}

    for nid, node in sorted(controls.items()):
        tags = node.get('tags', {})
        if classify(tags) == 'crossing':
            result['mapped_crossing_nodes'] += 1
            result['context'].append({'osm_node': nid, 'kind': 'crossing', 'tags': tags,
                                      'reason': 'Crossing context only; no vehicle or pedestrian head invented'})
            continue
        if nid not in signal_ids:
            continue
        try:
            if tags.get('traffic_signals') in ('no', 'removed', 'disused'):
                raise ValueError('Signal explicitly absent/inactive')
            if nid not in nodes or not containing.get(nid):
                raise ValueError('No supported connected public road; off-way, pedestrian-only or special signal needs review')
            if any(node.get(k) != nodes[nid].get(k) for k in ('lat', 'lon', 'version', 'tags')):
                raise ValueError('Signal and road-context records differ; refresh required')
            p = points[nid]
            degree = len(graph.get(nid, {}))
            if degree >= 3:
                if not allow_inferred:
                    raise ValueError('Junction-centre layout inference disabled')
                if tags.get('traffic_signals:direction') or tags.get('direction'):
                    raise ValueError('Directional signal at branching junction; approach ambiguous')
                built = 0
                for neighbor in sorted(graph[nid]):
                    edges = edge_ways.get((neighbor, nid), [])
                    if len(edges) != 1:
                        raise ValueError('Overlapping/ambiguous junction approaches')
                    wid, direction = edges[0]
                    if not permitted(ways[wid].get('tags', {}), direction):
                        continue
                    # Follow this arm in road distance, not a radial proximity guess.
                    queue, seen, existing = [(graph[nid][neighbor], neighbor)], {nid}, False
                    while queue:
                        dist, current = heapq.heappop(queue)
                        if current in seen or dist > 65:
                            continue
                        seen.add(current)
                        if current in signal_ids:
                            existing = True
                            break
                        if len(graph.get(current, {})) >= 3:
                            continue
                        for other, length in graph.get(current, {}).items():
                            if other not in seen:
                                heapq.heappush(queue, (dist + length, other))
                    if existing:
                        result['context'].append({'osm_node': nid, 'arm': neighbor, 'reason': 'Mapped approach signal already present; no duplicate inferred'})
                        continue
                    travel = unit(p[0] - points[neighbor][0], p[1] - points[neighbor][1])
                    # Generic approach anchor; never represents a mapped stop line.
                    retreat = min(10., graph[nid][neighbor] * .65)
                    if retreat < 3:
                        result['skipped'].append({'osm_node': nid, 'arm': neighbor, 'reason': 'Approach geometry too short to infer safely'})
                        continue
                    anchor = (p[0] - travel[0] * retreat, p[1] - travel[1] * retreat)
                    result['features'].append(feature(nid, anchor, travel, wid, '_arm_' + str(neighbor), True,
                        'Mapped signalised junction; generic incoming-arm assembly inferred'))
                    built += 1
                if not built:
                    result['context'].append({'osm_node': nid, 'reason': 'Junction represented by mapped approaches, or no supported inferred incoming arms'})
                continue
            if len(containing[nid]) != 1:
                raise ValueError('Split-way approach needs manual association; not guessing forward/backward across ways')
            way = ways[next(iter(containing[nid]))]
            hints = {tags[k] for k in ('traffic_signals:direction', 'direction') if tags.get(k)}
            if len(hints) > 1 or hints and not hints <= {'forward', 'backward'}:
                raise ValueError('Conflicting/numeric/both direction; review instead of inventing heads')
            inferred = not hints
            if hints:
                direction = 1 if next(iter(hints)) == 'forward' else -1
            elif allow_inferred and way.get('tags', {}).get('oneway') in ('yes', '1', 'true', '-1'):
                direction = -1 if way['tags']['oneway'] == '-1' else 1
            else:
                raise ValueError('Direction absent on two-way approach; no guessed light set')
            if not permitted(way.get('tags', {}), direction):
                raise ValueError('Signal direction conflicts with one-way travel')
            indices = [i for i, ref in enumerate(way['nodes']) if ref == nid]
            if len(indices) != 1:
                raise ValueError('Repeated signal node in way')
            index = indices[0]
            target = index + direction
            if 0 <= target < len(way['nodes']):
                q = points[way['nodes'][target]]
                travel = unit(q[0] - p[0], q[1] - p[1])
            elif 0 <= index - direction < len(way['nodes']):
                q = points[way['nodes'][index - direction]]
                travel = unit(p[0] - q[0], p[1] - q[1])
            else:
                raise ValueError('No usable road tangent')
            result['features'].append(feature(nid, p, travel, way['id'], inferred=inferred,
                description='Mapped approach, travel inferred from one-way road' if inferred else 'Mapped directional approach'))
        except ValueError as exc:
            # Do not leave a half-generated junction when a later arm is ambiguous.
            result['features'] = [f for f in result['features'] if f['osm_node'] != nid]
            result['skipped'].append({'osm_node': nid, 'tags': tags, 'source_xy': list(xy(node, project)), 'reason': str(exc)})
    result['planned_sets'] = len(result['features'])
    return result


def fit(feature, road_distance, height, building_distance, radius, clearance=.75, occupied=()):
    p, left, travel = feature['source_xy'], feature['left'], feature['travel']
    extent = feature['footprint_radius_m']
    candidates = []
    for along in (0, -1, 1, -2, 2, -3, 3):
        for step in range(4, 49):
            offset = step * .25
            q = (p[0] + left[0] * offset + travel[0] * along,
                 p[1] + left[1] * offset + travel[1] * along)
            if max(map(abs, q)) + extent >= radius - 1:
                continue
            gap = road_distance(*q)
            if gap is None or not math.isfinite(gap) or not extent + clearance <= gap <= extent + clearance + 2:
                continue
            house = building_distance(*q)
            if house is None or math.isnan(house) or house < extent + .4:
                continue
            if any(math.dist(q, other) < extent + other_extent + .3 for other, other_extent in occupied):
                continue
            try:
                z = height(*q)
            except ValueError:
                continue
            if not math.isfinite(z):
                continue
            candidates.append((offset + 2 * abs(along), q, z, gap))
    if not candidates:
        raise ValueError('No safe actual-mesh AU-left verge within 12 m lateral / 3 m along; edit map or review source')
    _, q, z, gap = min(candidates)
    value = copy.deepcopy(feature)
    value.update(xy=list(q), z=z, road_mesh_clearance_m=gap, verge_adjustment_m=math.dist(p, q))
    return value