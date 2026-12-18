"""Location-independent Microsoft footprint source. No Blender imports.

Pinned SOURCE RELEASE date, not a town. Tile routing derives only from bounds.
Model footprints/heights are evidence, not surveyed building geometry.
"""
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4
from . import acquisition, core, matching

RELEASE = '2026-11-12'
HOST = 'bfppub.blob.core.windows.net'
INDEX = f'https://{HOST}/%24web/{RELEASE}/dataset-links.csv'
MAX_COMPRESSED = 512 * 1024 * 1024
MAX_EXPANDED = 4 * 1024 * 1024 * 1024
MAX_LOCAL_FEATURES = 12000


def keys_for_bounds(bounds):
    west, south, east, north = bounds
    def xy(lon, lat):
        return (max(0, min(511, int((lon + 180) / 360 * 512))),
                max(0, min(511, int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 512))))
    xmin, ymin = xy(west, north)
    xmax, ymax = xy(east, south)
    keys = []
    for y in range(ymin, ymax + 1):
        for x in range(xmin, xmax + 1):
            keys.append(''.join(str(bool(x & (1 << i)) + 2 * bool(y & (1 << i))) for i in range(8, -1, -1)))
    if len(keys) > 16:
        raise ValueError('More than 16 Microsoft source tiles required; outside preview budget')
    return set(keys)


def tile_url(raw):
    parsed = urlsplit(raw)
    if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.port not in (None, 443):
        raise ValueError('Unsafe Microsoft footprint URL')
    if parsed.hostname == 'bfppub.z5.web.core.windows.net':
        raw = 'https://' + HOST + '/%24web' + parsed.path
        parsed = urlsplit(raw)
    if parsed.hostname != HOST or not parsed.path.startswith('/%24web/' + RELEASE + '/') or not parsed.path.endswith('.csv.gz'):
        raise ValueError('Microsoft tile host/path does not match pinned release')
    return raw


def transfer(url, folder, limit, *, offline, refresh, cancelled, opener=urlopen):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(url.encode()).hexdigest()
    # Append-only candidates. A *.part is never reused as completed source.
    if not refresh or offline:
        candidates = sorted(folder.glob(key + '_*.complete'), reverse=True)
        for path in candidates:
            receipt_path = path.with_suffix('.receipt.json')
            try:
                receipt = json.loads(receipt_path.read_text())
                if receipt['url'] != url or receipt['bytes'] != path.stat().st_size or not 0 < path.stat().st_size <= limit:
                    continue
                digest = hashlib.sha256()
                with path.open('rb') as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b''):
                        if cancelled(): raise ValueError('Cancelled')
                        digest.update(block)
                if receipt['sha256'] == digest.hexdigest():
                    return path, {**receipt, 'cache_reused': True}
            except (OSError, KeyError, ValueError):
                if cancelled(): raise ValueError('Cancelled')
    if offline:
        raise ValueError('No valid matching Microsoft source cache; not a confirmed empty area')
    for attempt in range(2):
        if cancelled(): raise ValueError('Cancelled')
        token = f'{time.time_ns()}_{uuid4().hex[:8]}'
        partial = folder / f'{key}_{token}.part'
        try:
            start = time.monotonic()
            digest = hashlib.sha256()
            total = 0
            req = Request(url, headers={'User-Agent': 'TownBuilder-MissingBuildings/0.2', 'Accept-Encoding': 'identity'})
            with opener(req, timeout=35) as response, partial.open('xb') as output:
                length = response.headers.get('Content-Length')
                expected = int(length) if length is not None else None
                if expected is not None and not 0 < expected <= limit:
                    raise ValueError('Source advertised size is empty/over budget')
                while True:
                    if cancelled(): raise ValueError('Cancelled; partial source retained but not used')
                    if time.monotonic() - start > 180:
                        raise ValueError('Source transfer exceeded 180-second budget')
                    block = response.read(min(1024 * 1024, limit - total + 1))
                    if not block: break
                    total += len(block)
                    if total > limit: raise ValueError('Source compressed-byte budget exceeded')
                    digest.update(block)
                    output.write(block)
            if not total or expected is not None and total != expected:
                raise ValueError('Incomplete source transfer')
            path = partial.with_suffix('.complete')
            partial.rename(path)
            receipt = {'url': url, 'bytes': total, 'sha256': digest.hexdigest(), 'fetched_at': acquisition.now()}
            path.with_suffix('.receipt.json').write_text(json.dumps(receipt))
            return path, {**receipt, 'cache_reused': False}
        except HTTPError as exc:
            if attempt or exc.code not in (500, 502, 503, 504): raise
        except (URLError, TimeoutError, ConnectionError):
            if attempt: raise
        time.sleep(2)
    raise ValueError('Source unavailable')


def parse_tile(path, origin, radius, *, source_url, cancelled=lambda: False):
    scale = 111320 * math.cos(math.radians(origin['latitude']))
    west, east = origin['longitude'] - radius / scale, origin['longitude'] + radius / scale
    south, north = origin['latitude'] - radius / 111320, origin['latitude'] + radius / 111320
    features, errors = {}, []
    expanded = 0
    deadline = time.monotonic() + 180
    with gzip.open(path, 'rb') as stream:
        number = 0
        while True:
            if cancelled(): raise ValueError('Cancelled')
            if time.monotonic() > deadline: raise ValueError('Tile parsing budget exceeded')
            raw = stream.readline(2 * 1024 * 1024 + 1)
            if not raw: break
            number += 1
            expanded += len(raw)
            if len(raw) > 2 * 1024 * 1024 or expanded > MAX_EXPANDED or number > 10_000_000:
                raise ValueError('Expanded tile/line budget exceeded')
            feature = json.loads(raw)
            geometry = feature.get('geometry', {})
            if geometry.get('type') not in ('Polygon', 'MultiPolygon'):
                continue
            polygons = [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']
            coords = [point for polygon in polygons for point in polygon[0]]
            if not coords:
                raise ValueError('Empty source polygon')
            if not (min(p[0] for p in coords) <= east and max(p[0] for p in coords) >= west and
                    min(p[1] for p in coords) <= north and max(p[1] for p in coords) >= south):
                continue
            sid = 'microsoft/' + hashlib.sha256(json.dumps(geometry, sort_keys=True).encode()).hexdigest()[:20]
            try:
                if sum(len(ring) for polygon in polygons for ring in polygon) > 1500:
                    raise ValueError('Footprint complexity over budget')
                for polygon in polygons:
                    if any(len(ring) < 4 or ring[0] != ring[-1] for ring in polygon):
                        raise ValueError('Open source polygon ring')
                shape = {'polygons': [{'outer': core.validate_ring([core.project_xy(p[0], p[1], origin) for p in poly[0][:-1]]),
                    'holes': [core.validate_ring([core.project_xy(p[0], p[1], origin) for p in ring[:-1]]) for ring in poly[1:]]}
                    for poly in polygons]}
                if not core.intersects_square(shape, radius): continue
                features[sid] = {'shape': shape, 'properties': feature.get('properties', {}),
                    'source_url': source_url, 'source_line': number, 'source_release': RELEASE}
                if len(features) > MAX_LOCAL_FEATURES: raise ValueError('Local footprint count over budget')
            except (ValueError, TypeError) as exc:
                errors.append({'id': sid, 'error': str(exc)})
                if len(errors) > 100: raise ValueError('Too many malformed local footprints')
    return features, errors


def acquire(root, origin, radius, *, offline=False, refresh=False, cancelled=lambda: False, opener=urlopen):
    tiles = acquisition.boxes(origin, radius)  # Validate supported coordinate range.
    bounds = (min(t[0] for t in tiles), min(t[1] for t in tiles), max(t[2] for t in tiles), max(t[3] for t in tiles))
    wanted = keys_for_bounds(bounds)
    folder = Path(root) / 'missing_buildings_cache' / 'microsoft'
    options = dict(offline=offline, refresh=refresh, cancelled=cancelled, opener=opener)
    index, index_audit = transfer(INDEX, folder, 32 * 1024 * 1024, **options)
    rows = [row for row in csv.DictReader(io.StringIO(index.read_text(encoding='utf-8-sig')))
            if row.get('QuadKey', '').zfill(9) in wanted]
    if {row['QuadKey'].zfill(9) for row in rows} != wanted:
        raise ValueError('Microsoft release lacks complete requested tile coverage; no silent empty result')
    result, tile_audits, errors = {}, [], []
    for row in rows:
        url = tile_url(row['Url'])
        path, receipt = transfer(url, folder, MAX_COMPRESSED, **options)
        features, diagnostics = parse_tile(path, origin, radius, source_url=url, cancelled=cancelled)
        result.update(features)
        errors.extend(diagnostics)
        tile_audits.append(receipt)
        if len(result) > MAX_LOCAL_FEATURES: raise ValueError('Local footprint count over budget')
    audit = {'complete': True, 'origin': origin, 'half_extent_m': radius, 'source_release': RELEASE,
        'index': index_audit, 'tiles': tile_audits, 'geometry_errors': errors,
        'local_footprints': len(result), 'attribution': 'Microsoft Global ML Building Footprints; CDLA-Permissive-2.0',
        'warning': 'Release date is not imagery capture date. Predicted geometry/height, not surveyed.'}
    acquisition.append_json(folder, 'map_receipt', audit)
    return result, audit