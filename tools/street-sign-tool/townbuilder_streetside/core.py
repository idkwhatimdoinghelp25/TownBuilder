"""TownBuilder Streetside: deterministic, Blender-independent OSM planner.

Coordinates deliberately match townbuilder-portable:v8, NOT Web Mercator/UTM.
OSM data © OpenStreetMap contributors, ODbL 1.0.
"""
import hashlib
import copy
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = "0.2.2"
BASE_SHA256 = "1f2448823b6981e60ad84177de069429aa327142b6b81525befa9ad8b6fe9358"
ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
         "residential", "living_street", "primary_link", "secondary_link",
         "tertiary_link", "service"}
ENDPOINTS = ("https://overpass-api.de/api/interpreter",
             "https://overpass.private.coffee/api/interpreter")


def xy(lon, lat, project):
    return ((lon-project["longitude"])*111320*math.cos(math.radians(project["latitude"])),
            (lat-project["latitude"])*111320)


def bounds(project, radius):
    lat, lon = project["latitude"], project["longitude"]
    dy = radius/111320
    dx = radius/(111320*math.cos(math.radians(lat)))
    return lon-dx, lat-dy, lon+dx, lat+dy


def saved_scene_settings(metadata, blend_file='', abspath=None, override=''):
    """Recover build inputs WITHOUT registered TownBuilder RNA properties.

    A .blend retains its custom metadata and usually the raw PointerProperty
    IDProperty group even when the script defining scene.tb048 is not running.
    TWEAKS_056.json is the generator's persistent road-width fallback.
    """
    abspath = abspath or (lambda value: str(Path(value).expanduser()))
    project = json.loads(metadata.get('tb048_project', 'null'))
    if not isinstance(project, dict):
        raise ValueError('Saved map has no TownBuilder project origin')
    radius = float(metadata.get('tb045_expected_width_m', 0))/2
    if radius <= 0:
        raise ValueError('Saved map has no TownBuilder map width')
    raw = metadata.get('tb048', {})
    if not hasattr(raw, 'get'):
        raw = {}
    roots, builds = [], []
    def add_root(value, reason):
        if isinstance(value,str) and value.strip():
            path = Path(abspath(value)).expanduser()
            if not any(path == previous[0] for previous in roots):
                roots.append((path,reason))
    def add_build(value, reason):
        if isinstance(value,str) and value.strip():
            path = Path(abspath(value)).expanduser()
            builds.append((path,reason))
            add_root(str(path.parent.parent),reason+' parent root')
    if override.strip():
        add_root(override,'Streetside explicit cache folder')
    else:
        add_root(raw.get('cache',''),'saved raw TownBuilder settings')
        add_build(metadata.get('tb2_output',''),'saved tb2_output')
        if blend_file:
            add_build(str(Path(abspath(blend_file)).parent),'current .blend folder')
    # Even an explicit cache override may need the original per-build tweaks.
    if override.strip():
        add_build(metadata.get('tb2_output',''),'saved tb2_output')
        if blend_file:
            add_build(str(Path(abspath(blend_file)).parent),'current .blend folder')
        roots = roots[:1]  # Explicit choice is authoritative, not silently swapped.
    key = hashlib.sha256(base_query(project,radius).encode()).hexdigest()
    feature_key = hashlib.sha256(feature_query(project,radius).encode()).hexdigest()
    def quality(item):
        path,_ = item
        if (path/'sources'/('osm_validated_'+key+'.json')).is_file():
            return 3
        if (path/'streetside_cache'/(feature_key+'.json')).is_file():
            return 2
        if (path/'sources').is_dir():
            return 1
        return 0
    if not roots:
        raise ValueError('Cannot locate saved source folder. Choose your existing cache root under Placement adjustments; no map regeneration needed.')
    # Stable sort preserves saved preference among equally well-evidenced paths.
    roots.sort(key=quality, reverse=True)
    root, root_evidence = roots[0]
    if quality(roots[0]) == 0 and not root.is_dir():
        raise ValueError('Saved cache folder is unavailable. Choose your existing cache root under Placement adjustments; no map regeneration needed.')
    warnings = []
    width = raw.get('road_width')
    width_evidence = 'saved raw TownBuilder settings'
    if width is None:
        for folder,reason in builds:
            tweaks,identity = folder/'TWEAKS_056.json',folder/'PROJECT.json'
            if not tweaks.is_file() or not identity.is_file():
                continue
            try:
                saved = json.loads(identity.read_text(encoding='utf-8'))
                if saved.get('slug') != project.get('slug') or any(
                    abs(float(saved[k])-float(project[k]))>1e-8 for k in ('latitude','longitude')):
                    continue
                width = json.loads(tweaks.read_text(encoding='utf-8')).get('road_width_multiplier')
                if width is not None:
                    width_evidence = reason+'/TWEAKS_056.json (project verified)'
                    break
            except (ValueError,OSError,KeyError,TypeError):
                continue
    if width is None:
        width = 1.
        width_evidence = 'assumed 1.00: persistent width setting unavailable'
        warnings.append('Original road-width multiplier missing; inferred verge spacing assumes 1.00. Inspect placements.')
    try:
        width = float(width)
    except (ValueError,TypeError) as exc:
        raise ValueError('Saved road-width multiplier is invalid; not changing the map') from exc
    if not math.isfinite(width) or not 1 <= width <= 1.2:
        raise ValueError('Saved road-width multiplier outside TownBuilder range 1.00–1.20')
    return {'cache_root':str(root), 'cache_evidence':root_evidence,
            'road_width_multiplier':width,'width_evidence':width_evidence,'warnings':warnings}


def base_query(project, radius):
    w, s, e, n = bounds(project, radius)
    # Byte-for-byte query form in v8 build(): enables existing validated cache reuse.
    return f'[out:json][timeout:30];(way[highway]({s},{w},{n},{e});way[building]({s},{w},{n},{e});way[amenity=parking]({s},{w},{n},{e});way[leisure=pitch]({s},{w},{n},{e});way[landuse]({s},{w},{n},{e});way[leisure=park]({s},{w},{n},{e});way[natural]({s},{w},{n},{e}););out body;>;out skel qt;'


def feature_query(project, radius):
    w, s, e, n = bounds(project, radius)
    b = f"{s},{w},{n},{e}"
    return (f'[out:json][timeout:30];(way[highway]({b});'
            f'node[highway~"^(stop|give_way|traffic_signals)$"]({b});'
            f'node[traffic_sign]({b}););out body;>;out body qt;')


def validate(data):
    if not isinstance(data, dict) or data.get("remark") or data.get("error"):
        raise ValueError("Incomplete/error Overpass response; no placement generated")
    elements = data.get("elements")
    if not isinstance(elements, list) or not elements:
        raise ValueError("No OSM elements")
    nodes = {}
    ways = {}
    for item in elements:
        if not isinstance(item, dict) or not isinstance(item.get("id"), int):
            raise ValueError("Invalid OSM record")
        if item.get("type") == "node":
            lat, lon = item.get("lat"), item.get("lon")
            if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (lat, lon)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Invalid geographic node")
            old = nodes.get(item["id"])
            if old and (old["lat"], old["lon"]) != (lat, lon):
                raise ValueError("Conflicting duplicate OSM node")
            if old and old.get("tags") and not item.get("tags"):
                continue
            nodes[item["id"]] = item
        elif item.get("type") == "way":
            ways[item["id"]] = item
    for way in ways.values():
        if len(way.get("nodes", [])) < 2 or any(i not in nodes for i in way["nodes"]):
            raise ValueError("Missing way geometry")
    if not any(w.get("tags", {}).get("highway") in ROADS for w in ways.values()):
        raise ValueError("No supported roads")
    return nodes, ways


def load_sources(root, project, radius, offline=False):
    """Read base cache without altering it; separate exact-query feature cache.

    Missing node tags in v8 skeleton responses cannot mean 'no controls'.
    Fresh feature download remains necessary on first use, but no DEM/imagery
    downloads or town-specific packs are needed.
    """
    root = Path(root)
    bq = base_query(project, radius)
    base = root / "sources" / ("osm_validated_"+hashlib.sha256(bq.encode()).hexdigest()+".json")
    reused = False
    if base.is_file():
        validate(json.loads(base.read_text(encoding="utf-8")))
        reused = True
    query = feature_query(project, radius)
    key = hashlib.sha256(query.encode()).hexdigest()
    cache = root / "streetside_cache"
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / (key+".json")
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        validate(data)
        return data, {"base_cache_validated": reused, "feature_cache_reused": True,
                      "query_sha256": key, "path": str(path)}
    if offline:
        raise ValueError("No exact Streetside feature cache. Turn Offline off for first automatic download.")
    errors = []
    for endpoint in ENDPOINTS:
        for attempt in range(2):
            try:
                req = urllib.request.Request(endpoint,
                    data=urllib.parse.urlencode({"data": query}).encode(),
                    headers={"User-Agent": "TownBuilder-Streetside/"+VERSION})
                with urllib.request.urlopen(req, timeout=45) as response:
                    payload = response.read(24*1024*1024+1)
                if len(payload) > 24*1024*1024:
                    raise ValueError("Feature response exceeds 24 MiB safety cap")
                data = json.loads(payload)
                validate(data)
                temp = path.with_suffix(".part")
                temp.write_bytes(payload)
                temp.replace(path)
                return data, {"base_cache_validated": reused, "feature_cache_reused": False,
                              "query_sha256": key, "endpoint": endpoint, "path": str(path)}
            except (urllib.error.URLError, TimeoutError, ValueError) as exc:
                errors.append(str(exc))
                transient = (isinstance(exc, TimeoutError) or
                    isinstance(exc, urllib.error.HTTPError) and exc.code in (429, 500, 502, 503, 504) or
                    isinstance(exc, urllib.error.URLError) and not isinstance(exc, urllib.error.HTTPError))
                if attempt == 0 and transient:
                    time.sleep(2)
                    continue
                break
    raise ValueError("OSM feature acquisition failed (base cache unchanged): "+"; ".join(errors))


def road_ok(way):
    t = way.get("tags", {})
    return (t.get("highway") in ROADS and t.get("tunnel") in (None, "no") and
            not any(t.get(k) in ("no", "private") for k in ("access", "vehicle", "motor_vehicle")))


def road_width(tags):
    default = 4. if tags.get('highway') == 'service' else 5.5 if tags.get('junction') == 'roundabout' else 7.
    try:
        value = float(str(tags.get('width', default)).removesuffix(' m'))
        return max(2., min(30., value)) if math.isfinite(value) else default
    except ValueError:
        return default


def topology(data, project):
    nodes, ways = validate(data)
    adjacency = {}
    for way in ways.values():
        if not road_ok(way):
            continue
        for a, b in zip(way["nodes"], way["nodes"][1:]):
            if a == b:
                continue
            adjacency.setdefault(a, {})[b] = way["id"]
            adjacency.setdefault(b, {})[a] = way["id"]
    return nodes, ways, adjacency


def intersections(data, project, radius):
    nodes, ways, adj = topology(data, project)
    found = []
    for nid, edges in adj.items():
        p = xy(nodes[nid]["lon"], nodes[nid]["lat"], project)
        # Avoid map-edge furniture affecting physical-width guards downstream.
        if len(edges) >= 3 and max(map(abs, p)) < radius-25:
            found.append((math.hypot(*p), nid))
    return [nid for _, nid in sorted(found)]


def control_kind(tags):
    highway = tags.get("highway")
    if highway in ("stop", "give_way", "traffic_signals"):
        return highway
    # Explicit Australian identifiers only, not ambiguous international codes.
    signs = {s.strip() for s in tags.get("traffic_sign", "").split(';')}
    if "AU:R1-1" in signs:
        return "stop"
    if "AU:R1-2" in signs:
        return "give_way"
    return None


def plan(data, project, radius, junction=None, setback=9., clearance=1., search=32.,
         _prepared=None, _control_nodes=None):
    if _prepared is None:
        nodes, ways, adj = topology(data, project)
        candidates = intersections(data, project, radius)
    else:
        nodes, ways, adj, candidates = _prepared
    if not candidates:
        raise ValueError("No interior at-grade topology intersection; choose another map or inspect OSM")
    junction = int(junction) if junction else candidates[0]
    if junction not in candidates:
        raise ValueError("Junction ID is not an eligible interior intersection")
    j = nodes[junction]
    center = xy(j["lon"], j["lat"], project)
    branches = []
    for neighbor, wid in sorted(adj[junction].items()):
        way = ways[wid]
        t = way.get("tags", {})
        if t.get("junction") == "roundabout":
            raise ValueError("Roundabout topology needs manual review; choose a simple intersection first")
        if t.get("bridge") not in (None, "no") or t.get("layer", "0") not in ("0", 0):
            raise ValueError("Grade-separated junction requires manual inspection; not auto-placing")
        q = xy(nodes[neighbor]["lon"], nodes[neighbor]["lat"], project)
        dx, dy = q[0]-center[0], q[1]-center[1]
        length = math.hypot(dx, dy)
        if length < .1:
            continue
        u = dx/length, dy/length
        width = road_width(t)
        left = u[1], -u[0]  # left of incoming travel (-u), Australian left-hand traffic
        pos = [center[k]+u[k]*setback+left[k]*(width/2+clearance) for k in (0, 1)]
        branches.append({"way": wid, "neighbor": neighbor, "u": u,
                         "pos": pos, "name": t.get("name"), "tags": t})
    features = []
    # Street name blades follow road tangent; pole position is ALWAYS inferred.
    seen_names = set()
    for branch in branches:
        name = branch["name"]
        if not name or name in seen_names:
            continue
        seen_names.add(name)
        features.append({"id": f"j{junction}:name:{branch['way']}", "kind": "street_name",
            "text": name, "xy": branch["pos"], "normal": (-branch["u"][1], branch["u"][0]),
            "evidence": "OSM road name; pole, blade dimensions and orientation inferred",
            "osm_way": branch["way"], "osm_neighbor":branch['neighbor'], "inferred_placement": True})
    warnings = ["No unmapped STOP/GIVE WAY/signal controls invented.",
                "Widths, pole geometry and approach assignments are approximate; review all placements.",
                "OSM road alignment may differ from TownBuilder imagery-aligned roads."]
    control_nodes = nodes if _control_nodes is None else _control_nodes
    for nid, node in sorted(control_nodes.items()):
        kind = control_kind(node.get("tags", {}))
        if not kind:
            continue
        p = xy(node["lon"], node["lat"], project)
        if math.dist(p, center) > search:
            continue
        if nid == junction:
            warnings.append(f"OSM node {nid}: mapped {kind} at junction centre; approach/poles unknown. Not expanded into invented per-approach controls.")
            continue
        # Connectivity, not merely proximity: don't borrow controls from a parallel street.
        branch_matches = []
        for branch in branches:
            way = ways[branch["way"]]
            ids = way["nodes"]
            if nid in ids:
                ji, ni = ids.index(junction), ids.index(nid)
                neighbor_i = ji + (1 if ni > ji else -1)
                if 0 <= neighbor_i < len(ids) and ids[neighbor_i] == branch["neighbor"]:
                    branch_matches.append(branch)
        if len(branch_matches) != 1:
            warnings.append(f"OSM node {nid}: ambiguous/disconnected {kind}; inspect manually, not placed.")
            continue
        branch = branch_matches[0]
        road = ways[branch["way"]]
        road_ids = road["nodes"]
        incoming_forward = road_ids.index(junction) > road_ids.index(nid)
        oneway = road.get("tags", {}).get("oneway", "no")
        if (oneway in ("yes", "1", "true") and not incoming_forward) or (oneway == "-1" and incoming_forward):
            warnings.append(f"OSM node {nid}: outgoing one-way branch; not an incoming junction control.")
            continue
        t = node.get("tags", {})
        # Explicit node direction wins; backward/forward refer to OSM way order.
        normal = branch["u"]
        direction = t.get("traffic_signals:direction", t.get("direction", ""))
        inferred_direction = True
        if direction in ("forward", "backward"):
            ids = ways[branch["way"]]["nodes"]
            to_j_forward = ids.index(junction) > ids.index(nid)
            faces_j_traffic = (direction == "forward") == to_j_forward
            if not faces_j_traffic:
                warnings.append(f"OSM node {nid}: tagged control faces away from chosen junction; omitted.")
                continue
            inferred_direction = False
        else:
            try:
                bearing = float(direction)
                if not math.isfinite(bearing):
                    raise ValueError("Non-finite bearing")
                normal = math.sin(math.radians(bearing)), math.cos(math.radians(bearing))
                inferred_direction = False
            except ValueError:
                pass
        # Use mapped point along approach, offset from centreline to inferred LHS verge.
        shift = (branch["pos"][0]-center[0]-branch["u"][0]*setback,
                 branch["pos"][1]-center[1]-branch["u"][1]*setback)
        position_is_pole = t.get("traffic_signals") == "signal" or bool(t.get("traffic_sign"))
        pos = list(p) if position_is_pole else [p[k]+shift[k] for k in (0, 1)]
        features.append({"id": f"node:{nid}:{kind}", "kind": kind,
            "text": "STOP" if kind == "stop" else "GIVE WAY" if kind == "give_way" else "",
            "xy": pos, "normal": normal, "osm_node": nid, "osm_way": branch['way'], "osm_neighbor":branch['neighbor'],
            "inferred_placement": not position_is_pole, "inferred_direction": inferred_direction,
            "evidence": "Mapped OSM control; " + ("mapped sign/signal point" if position_is_pole else "centreline point shifted to assumed left verge") +
                "; generic QLD-style geometry; " + ("approach-facing direction inferred" if inferred_direction else "OSM direction")})
    return {"schema": 1, "version": VERSION, "project": project, "junction": junction,
            "junction_lonlat": [j["lon"], j["lat"]], "features": features,
            "warnings": warnings, "attribution": "© OpenStreetMap contributors / ODbL 1.0",
            "scope": "ONE intersection only; static scenery, not functional traffic control"}


def controls_query(project, radius):
    """Small tagged-points query: no second download of every road/building."""
    w, s, e, n = bounds(project, radius)
    b = f"{s},{w},{n},{e}"
    return (f'[out:json][timeout:20];(node[highway~"^(stop|give_way|traffic_signals)$"]({b});'
            f'node[traffic_sign]({b}););out body;')


def merge_controls(base, controls):
    """An empty SUCCESSFUL query is valid; a timeout/remark is not empty success."""
    if not isinstance(controls, dict) or controls.get('remark') or controls.get('error') or not isinstance(controls.get('elements'), list):
        raise ValueError('Incomplete control-point response')
    nodes, ways = validate(base)
    nodes = dict(nodes)
    for item in controls['elements']:
        if not isinstance(item, dict) or item.get('type') != 'node' or not isinstance(item.get('id'), int):
            raise ValueError('Invalid control-point record')
        lat, lon = item.get('lat'), item.get('lon')
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (lat, lon)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError('Invalid control-point location')
        previous = nodes.get(item['id'])
        if previous and math.hypot(lat-previous['lat'],lon-previous['lon']) > 1e-6:
            raise ValueError('OSM control moved since base road cache; cannot silently mix snapshots')
        nodes[item['id']] = {**item, 'tags': {**(previous or {}).get('tags', {}), **item.get('tags', {})}}
    return {'elements': list(nodes.values())+list(ways.values())}


def load_map_sources(root, project, radius, offline=False):
    """Prefer complete cache; reuse TownBuilder roads; missing controls never block names."""
    root = Path(root)
    bkey = hashlib.sha256(base_query(project, radius).encode()).hexdigest()
    base_path = root/'sources'/('osm_validated_'+bkey+'.json')
    old_key = hashlib.sha256(feature_query(project, radius).encode()).hexdigest()
    old_path = root/'streetside_cache'/(old_key+'.json')
    if old_path.is_file():
        try:
            data = json.loads(old_path.read_text(encoding='utf-8'))
            validate(data)
            return data, {'controls_complete': True, 'feature_cache_reused': True,
                          'mode':'complete-v0.1-cache', 'path':str(old_path), 'warnings':[]}
        except (ValueError, OSError):
            pass  # Preserve that file; try original base cache instead.
    if not base_path.is_file():
        # First-generation installations without the v8 validated road cache.
        data, audit = load_sources(root, project, radius, offline=offline)
        return data, {**audit, 'controls_complete':True, 'mode':'full-road-source', 'warnings':[]}
    base = json.loads(base_path.read_text(encoding='utf-8'))
    validate(base)
    query = controls_query(project, radius)
    key = hashlib.sha256(query.encode()).hexdigest()
    cache = root/'streetside_cache'
    cache.mkdir(parents=True, exist_ok=True)
    path = cache/('controls_'+key+'.json')
    errors = []
    for cached_path in (path,cache/('controls_'+key+'_recovered.json')):
        if not cached_path.is_file():
            continue
        try:
            data = merge_controls(base, json.loads(cached_path.read_text(encoding='utf-8')))
            return data, {'controls_complete':True, 'feature_cache_reused':True,
                          'base_cache_reused':True, 'mode':'cached-controls', 'path':str(cached_path), 'warnings':[]}
        except (ValueError, OSError) as exc:
            errors.append('Control cache rejected: '+str(exc))
    if not offline:
        # Two endpoint attempts total, rather than four full-road downloads.
        for endpoint in ENDPOINTS:
            try:
                req = urllib.request.Request(endpoint,
                    data=urllib.parse.urlencode({'data':query}).encode(),
                    headers={'User-Agent':'TownBuilder-Streetside/'+VERSION})
                with urllib.request.urlopen(req, timeout=25) as response:
                    payload = response.read(8*1024*1024+1)
                if len(payload) > 8*1024*1024:
                    raise ValueError('Control query exceeds 8 MiB cap')
                controls = json.loads(payload)
                data = merge_controls(base, controls)
                # Preserve even a rejected old cache; recovery uses a new file.
                destination = path if not path.exists() else cache/('controls_'+key+'_recovered.json')
                if not destination.exists():
                    temp = destination.with_suffix('.part')
                    temp.write_bytes(payload)
                    temp.replace(destination)
                return data, {'controls_complete':True, 'feature_cache_reused':False,
                              'base_cache_reused':True, 'mode':'small-controls-download',
                              'path':str(destination), 'endpoint':endpoint, 'query_sha256':key, 'warnings':errors}
            except urllib.error.HTTPError as exc:
                errors.append(str(exc))
                if exc.code not in (429,500,502,503,504):
                    break
            except (urllib.error.URLError, TimeoutError) as exc:
                errors.append(str(exc))
            except (ValueError, OSError) as exc:
                errors.append(str(exc))
                break
    warning = ('CACHED ROAD NAMES ONLY: mapped sign/light data unavailable. '
               'Controls are incomplete, NOT confirmed absent. '+
               ('Offline mode.' if offline else '; '.join(errors)))
    return base, {'controls_complete':False, 'feature_cache_reused':False,
                  'base_cache_reused':True, 'mode':'road-cache-fallback',
                  'warnings':[warning], 'path':str(base_path)}


def plan_map(data, project, radius, setback=9., clearance=1., controls_complete=True,
             road_width_multiplier=1., inferred_signals=True):
    """Whole map as one preview. Nodes/processing are internal, never a user input.

    Nearby junctions share mapped control ownership by nearest eligible junction.
    Junction-centre traffic-signal tags can produce generic approach assemblies,
    explicitly marked inferred layout rather than surveyed pole coordinates.
    """
    if not math.isfinite(road_width_multiplier) or not 1 <= road_width_multiplier <= 1.2:
        raise ValueError('Road width multiplier must match TownBuilder 1.00–1.20 range')
    nodes, ways, adj = topology(data, project)
    candidates = intersections(data, project, radius)
    prepared = nodes, ways, adj, candidates
    control_nodes = {nid:n for nid,n in nodes.items() if control_kind(n.get('tags', {}))}
    centers = {nid:xy(nodes[nid]['lon'],nodes[nid]['lat'],project) for nid in candidates}
    owners = {}
    for nid, node in control_nodes.items():
        p = xy(node['lon'],node['lat'],project)
        nearby = [(math.dist(p,center), jid) for jid,center in centers.items()
                  if math.dist(p,center) <= 32]
        if nearby:
            owners[nid] = min(nearby)[1]
    features, warnings, skipped, occupied = [], [], [], []
    used_ids = set()
    signal_junctions = 0
    for jid in candidates:
        owned_controls = {nid:control_nodes[nid] for nid,owner in owners.items() if owner == jid}
        try:
            result = plan(data, project, radius, jid, setback, clearance,
                          _prepared=prepared, _control_nodes=owned_controls)
        except ValueError as exc:
            skipped.append({'junction':jid,'reason':str(exc)})
            continue
        center = centers[jid]
        local = result['features']
        # Marked signalised junction -> infer a generic assembly on EACH incoming
        # connected arm unless this junction already has mapped approach signals.
        center_kind = control_kind(nodes[jid].get('tags', {}))
        has_approach_signals = any(f['kind']=='traffic_signals' for f in local)
        if inferred_signals and center_kind == 'traffic_signals' and not has_approach_signals:
            arms = []
            for neighbor,wid in sorted(adj[jid].items()):
                road = ways[wid]
                ids = road['nodes']
                inward_forward = ids.index(neighbor) < ids.index(jid)
                oneway = road.get('tags',{}).get('oneway','no')
                if (oneway in ('yes','1','true') and not inward_forward) or (oneway=='-1' and inward_forward):
                    continue
                p = xy(nodes[neighbor]['lon'],nodes[neighbor]['lat'],project)
                d = p[0]-center[0],p[1]-center[1]
                length = math.hypot(*d)
                if length < .1:
                    continue
                u = d[0]/length,d[1]/length
                if any(u[0]*v[0]+u[1]*v[1] > .96 for v in arms):
                    continue
                arms.append(u)
                verge = road_width(road.get('tags',{}))*road_width_multiplier/2+clearance
                # Separate from street-name posts to avoid overlapping assemblies.
                distance = max(5.,setback-3.)
                pos = [center[0]+u[0]*distance+u[1]*verge,
                       center[1]+u[1]*distance-u[0]*verge]
                local.append({'id':f'junction-signal:{jid}:arm:{neighbor}',
                    'kind':'traffic_signals','text':'','xy':pos,'normal':u,
                    'osm_node':jid,'osm_way':wid,'inferred_placement':True,
                    'inferred_direction':True,'junction':jid,
                    'evidence':'OSM maps a signalised junction; pole count, position, heading and generic assembly are INFERRED, not mapped poles.'})
            if arms:
                signal_junctions += 1
        for f in local:
            f['junction'] = jid
            f['junction_xy'] = list(center)
            if f['id'] in used_ids:
                continue
            # Match TownBuilder's road-width multiplier for inferred verge positions
            # created by the original one-junction helper.
            if not f['id'].startswith('junction-signal:') and f.get('inferred_placement') and road_width_multiplier != 1:
                way = ways.get(f.get('osm_way'))
                if way:
                    width = road_width(way.get('tags',{}))
                    # road normal derives from center->neighbor, not blade-facing normal.
                    pts = [f['osm_neighbor']] if f.get('osm_neighbor') else [n for n,w in adj[jid].items() if w==way['id']]
                    if pts:
                        q = xy(nodes[pts[0]]['lon'],nodes[pts[0]]['lat'],project)
                        dx,dy = q[0]-center[0],q[1]-center[1]
                        length = math.hypot(dx,dy)
                        shift = max(2.,min(30.,width))*(road_width_multiplier-1)/2
                        if length:
                            f['xy'] = [f['xy'][0]+dy/length*shift,f['xy'][1]-dx/length*shift]
            if max(map(abs,f['xy'])) >= radius-5:
                skipped.append({'id':f['id'],'reason':'outside guarded map edge'})
                continue
            # Same-name near-duplicate blades from split topology are suppressed.
            if f['kind']=='street_name' and any(
                text==f['text'] and math.dist(pos,f['xy'])<7 for text,pos in occupied):
                continue
            if f['kind']=='street_name':
                occupied.append((f['text'],f['xy']))
            used_ids.add(f['id'])
            features.append(f)
    placed_controls = {f.get('osm_node') for f in features if f['kind']!='street_name'}
    unplaced = [{'osm_node':nid,'kind':control_kind(node.get('tags',{})),
                 'reason':'No unambiguous supported junction approach within 32m'}
                for nid,node in control_nodes.items() if nid not in placed_controls]
    if not controls_complete:
        warnings.append('Sign/light source incomplete: cached names can be built, but this is not a complete mapped-control inventory.')
    warnings += ['All name-pole placements are inferred; generic Queensland style, not surveyed assets.',
                 'Mapped junction-centre signals use inferred approach layouts; no unmapped signalised junctions invented.',
                 'Static scenery only. No traffic simulation, phases or regulatory accuracy claim.',
                 'Bridges, roundabouts and ambiguous/disconnected controls may be skipped; see report.']
    counts = {k:sum(f['kind']==k for f in features) for k in
              ('street_name','stop','give_way','traffic_signals')}
    return {'schema':2,'version':VERSION,'project':project,'scope':'WHOLE_MAP',
            'features':features,'counts':counts,'warnings':warnings,
            'junctions_considered':len(candidates),'skipped':skipped,
            'unplaced_controls':unplaced,'inferred_signal_junctions':signal_junctions,
            'controls_complete':controls_complete,
            'attribution':'© OpenStreetMap contributors / ODbL 1.0'}


def compact_name_layout(plan_result, repeat_distance=80., cluster_distance=18.):
    """One multi-blade name post per nearby junction cluster, not one per arm.

    Original mapped controls remain unchanged. Names are de-duplicated by text
    AND blade axis; a mapped change of road name is not thrown away as a duplicate.
    Cluster diameter is bounded to avoid merging a chain of separate junctions.
    """
    result = copy.deepcopy(plan_result)
    names = sorted((f for f in result['features'] if f['kind']=='street_name'),
                   key=lambda f:(f.get('junction',0),f['id']))
    clusters = []
    for feature in names:
        center = feature.get('junction_xy',feature['xy'])
        cluster = next((c for c in clusters if all(math.dist(center,p)<=cluster_distance for p in c['centers'])),None)
        if cluster is None:
            cluster = {'features':[],'centers':[]}
            clusters.append(cluster)
        cluster['features'].append(feature)
        cluster['centers'].append(center)
    compact, seen = [], []
    suppressed = 0
    for cluster in clusters:
        blades = []
        center = [sum(p[k] for p in cluster['centers'])/len(cluster['centers']) for k in (0,1)]
        for feature in cluster['features']:
            normal = feature['normal']
            norm = math.hypot(*normal)
            if norm < 1e-8:
                continue
            axis = normal[0]/norm,normal[1]/norm
            duplicate = any(b['text']==feature['text'] and abs(sum(a*b for a,b in zip(axis,b['normal'])))>.93 for b in blades)
            repeated = any(text==feature['text'] and math.dist(center,pos)<repeat_distance and
                           abs(sum(a*b for a,b in zip(axis,n)))>.93 for text,pos,n in seen)
            if duplicate or repeated:
                suppressed += 1
                continue
            blades.append({'text':feature['text'],'normal':axis,'osm_way':feature.get('osm_way'),
                           'source_id':feature['id']})
        if not blades:
            continue
        # A real sign post normally has a small number of blades. Do not create
        # an unbounded tower if the topology is complex; record extra names.
        if len(blades)>4:
            result['skipped'].extend({'id':b['source_id'],'reason':'more than four unique name blades in junction cluster'} for b in blades[4:])
            blades = blades[:4]
        for blade in blades:
            seen.append((blade['text'],center,blade['normal']))
        seed = copy.deepcopy(cluster['features'][0])
        ids = sorted({f.get('junction',0) for f in cluster['features']})
        seed.update({'id':'name-post:'+':'.join(map(str,ids)), 'blades':blades,
                     'text':' / '.join(b['text'] for b in blades), 'normal':blades[0]['normal'],
                     'junction_xy':center,'source_feature_ids':[f['id'] for f in cluster['features']],
                     'evidence':'OSM road names; one inferred multi-blade verge post per junction cluster. Road-mesh clearance checked during build.'})
        compact.append(seed)
    result['features'] = compact+[f for f in result['features'] if f['kind']!='street_name']
    result['layout_reduction'] = {'old_name_posts':len(names),'new_name_posts':len(compact),
        'name_blades':sum(len(f['blades']) for f in compact),
        'suppressed_duplicate_or_repeated_blades':suppressed,'repeat_distance_m':repeat_distance,
        'cluster_diameter_m':cluster_distance}
    return result


def furniture_radius(feature):
    if feature['kind']=='street_name':
        blades = feature.get('blades',[feature])
        return max(min(2.8,max(1.,len(b['text'])*.105))/2 for b in blades)+.20
    return .55 if feature['kind']=='give_way' else .45


def fit_to_verge(feature, road_distance, terrain_height, building_distance, radius,
                 clearance=1., occupied=(), max_shift=20.):
    """Deterministic candidate search against ACTUAL scene mesh queries.

    Functions are injected so broad/offset intersections can be regression-tested
    without Blender. If no safe candidate exists, fail/skip instead of placing
    another pole in the carriageway or a house. No map geometry is modified.
    """
    seed = feature['xy']
    footprint = furniture_radius(feature)
    gap = footprint+max(.35,clearance)
    candidates = [tuple(seed)]
    for distance in range(2,int(max_shift)+1,2):
        for i in range(24):
            angle = i*math.tau/24
            candidates.append((seed[0]+math.cos(angle)*distance,seed[1]+math.sin(angle)*distance))
    accepted = []
    for p in candidates:
        if max(map(abs,p))+footprint >= radius-1:
            continue
        road_gap = road_distance(*p)
        if road_gap is None or not math.isfinite(road_gap) or road_gap < gap or road_gap > gap+5:
            continue
        if building_distance(*p) < footprint+.4:
            continue
        if any(math.dist(p,q)<footprint+other+.3 for q,other in occupied):
            continue
        try:
            z = terrain_height(*p)
        except ValueError:
            continue
        if not math.isfinite(z):
            continue
        score = math.dist(seed,p)+.15*(road_gap-gap)
        accepted.append((score,p,z,road_gap))
    if not accepted:
        raise ValueError('No road-clear verge candidate within bounded search; skipped, not put on road')
    _,p,z,road_gap = min(accepted,key=lambda item:(item[0],item[1]))
    adjusted = copy.deepcopy(feature)
    adjusted['pre_fit_xy'] = list(seed)
    adjusted['xy'] = list(p)
    adjusted['inferred_placement'] = True
    adjusted['road_mesh_clearance_m'] = road_gap
    adjusted['footprint_radius_m'] = footprint
    adjusted['verge_adjustment_m'] = math.dist(seed,p)
    adjusted['evidence'] += '; final pole position fitted to actual road mesh with building/road clearance, not surveyed.'
    return adjusted,z