"""Independent STOP/GIVE WAY acquisition and planner. No Blender dependency.

OSM data © OpenStreetMap contributors, ODbL 1.0.
Never creates unmapped rules; position/direction inference is separately recorded.
"""
import copy
import hashlib
import heapq
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

VERSION = '0.1.4'
OWNER = 'TownBuilderStopGiveWay-1'
ENDPOINTS = ('https://overpass-api.de/api/interpreter',
             'https://overpass.private.coffee/api/interpreter')
ROADS = {'motorway','trunk','primary','secondary','tertiary','residential',
         'unclassified','living_street','service','motorway_link','trunk_link',
         'primary_link','secondary_link','tertiary_link'}
MAX_BYTES = 16 * 1024 * 1024
MAP_API = 'https://api.openstreetmap.org/api/0.6/map'


def digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def validate_project(project, radius):
    for key, limit in (('latitude',85),('longitude',180)):
        v = project.get(key)
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or abs(v)>limit:
            raise ValueError('Invalid geographic origin: '+key)
    if not math.isfinite(radius) or not 30 <= radius <= 3200:
        raise ValueError('Supported half extent is 30–3200 m; base map unchanged')


def xy(node, project):
    return ((node['lon']-project['longitude'])*111320*math.cos(math.radians(project['latitude'])),
            (node['lat']-project['latitude'])*111320)


def boxes(project, radius):
    validate_project(project,radius)
    # Automatic tiles; no manual IDs/chunks. Coordinates match frozen master.
    count = max(1,math.ceil(radius/800))
    unit = 2*radius/count
    result = []
    for y in range(count):
        for x in range(count):
            west, south = -radius+x*unit, -radius+y*unit
            east, north = west+unit, south+unit
            scale = 111320*math.cos(math.radians(project['latitude']))
            result.append((project['latitude']+south/111320,project['longitude']+west/scale,
                           project['latitude']+north/111320,project['longitude']+east/scale))
    return result


def query_for(box, phase):
    b = ','.join(str(v) for v in box)
    if phase == 'roads':
        return f'[out:json][timeout:20];way[highway]({b});out meta;>;out meta qt;'
    if phase != 'controls':
        raise ValueError('Unknown acquisition phase')
    # Generic traffic_sign text values are mapped evidence too. Keep the
    # fallback query and classifier aligned; don't silently drop these nodes.
    sign = '(^|;)[ ]*((AU:)?R1-[12]|stop|give_way)[ ]*($|;)'
    return (f'[out:json][timeout:20];(node[highway~"^(stop|give_way)$"]({b});'
            + ''.join(f'node["{key}"~"{sign}"]({b});' for key in
                      ('traffic_sign','traffic_sign:forward','traffic_sign:backward'))
            + ');out meta;')


def classify(tags):
    kinds = set()
    if tags.get('highway') in ('stop','give_way'):
        kinds.add(tags['highway'])
    for key in ('traffic_sign','traffic_sign:forward','traffic_sign:backward'):
        for code in str(tags.get(key,'')).split(';'):
            code = code.strip()
            if code in ('AU:R1-1','R1-1','stop'): kinds.add('stop')
            if code in ('AU:R1-2','R1-2','give_way'): kinds.add('give_way')
    if len(kinds)>1:
        raise ValueError('Conflicting STOP/GIVE WAY evidence')
    return next(iter(kinds),None)


def validate_response(data, phase):
    if not isinstance(data,dict) or data.get('remark') or data.get('error'):
        raise ValueError('Incomplete Overpass response: '+str(data.get('remark',data.get('error','invalid JSON object')))[:400]
                         if isinstance(data,dict) else 'Invalid Overpass JSON object')
    if not isinstance(data.get('elements'),list):
        raise ValueError('Missing elements array; not an empty successful inventory')
    elements = {}
    for e in data['elements']:
        if not isinstance(e,dict) or type(e.get('id')) is not int or e.get('type') not in ('node','way'):
            raise ValueError('Malformed OSM element')
        if not isinstance(e.get('tags',{}),dict):
            raise ValueError('Malformed OSM tags')
        if e['type']=='node':
            for key,limit in (('lat',90),('lon',180)):
                v=e.get(key)
                if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or abs(v)>limit:
                    raise ValueError('Invalid OSM node coordinate')
        if phase=='controls' and e['type']!='node':
            raise ValueError('Non-node in point inventory')
        key=(e['type'],e['id'])
        old=elements.get(key)
        if old and any(old.get(k)!=e.get(k) for k in ('lat','lon','version','nodes')):
            raise ValueError('Conflicting duplicate OSM record')
        elements[key]={**(old or {}),**e,'tags':{**(old or {}).get('tags',{}),**e.get('tags',{})}}
    if phase=='roads':
        for (kind,_),e in elements.items():
            if kind=='way' and (not isinstance(e.get('nodes'),list) or len(e['nodes'])<2 or
                               any(('node',nid) not in elements for nid in e['nodes'])):
                raise ValueError('Road context has missing geometry')
    return list(elements.values())


class AcquisitionError(ValueError):
    def __init__(self,message,audit):
        super().__init__(message)
        self.audit=audit


def write_new(folder, prefix, data):
    """Append-only receipts/payloads. No old cache or evidence is overwritten."""
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/(prefix+'_'+uuid4().hex+'.json')
    with path.open('x',encoding='utf-8') as f:
        json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False)
    return str(path)


def acquire_one(root, query, phase, offline=False, refresh=False, opener=None, sleep=time.sleep, cancelled=None):
    opener=opener or urllib.request.urlopen
    folder=Path(root)/'stop_give_way_cache'
    key=digest(query)
    audit={'phase':phase,'query':query,'query_sha256':key,'attempts':[],
           'complete':False,'time_utc':now()}
    # Read only this exact query's independent cache, never the legacy cache.
    for path in sorted(folder.glob(key+'_*.json'),key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True):
        if refresh and not offline: break
        try:
            saved=json.loads(path.read_text(encoding='utf-8'))
            if saved['query']!=query or saved['payload_sha256']!=digest(json.dumps(saved['payload'],sort_keys=True)):
                raise ValueError('Cache integrity/query mismatch')
            items=validate_response(saved['payload'],phase)
            audit.update(complete=True,cache_reused=True,path=str(path),
                         osm_timestamp=saved['payload'].get('osm3s',{}).get('timestamp_osm_base'),
                         fetched_at=saved.get('fetched_at'))
            return items,audit
        except (ValueError,OSError,KeyError,TypeError) as exc:
            audit['attempts'].append({'cache':str(path),'error':str(exc)})
    if not offline:
        for endpoint in ENDPOINTS:
            # Retry transient HTTP/network/Overpass-timeout failures once per server.
            for attempt in range(2):
                if cancelled and cancelled(): raise AcquisitionError('Acquisition cancelled; original output unchanged',audit)
                info={'endpoint':endpoint,'attempt':attempt+1}
                transient=False
                try:
                    req=urllib.request.Request(endpoint,data=urllib.parse.urlencode({'data':query}).encode(),
                        headers={'User-Agent':'TownBuilder-StopGiveWay/'+VERSION})
                    with opener(req,timeout=30) as response:
                        payload=response.read(MAX_BYTES+1)
                        info['http_status']=getattr(response,'status',200)
                    if len(payload)>MAX_BYTES: raise ValueError('Response exceeds 16 MiB cap')
                    info['bytes']=len(payload)
                    info['response_sha256']=digest(payload)
                    data=json.loads(payload)
                    items=validate_response(data,phase)
                    saved={'schema':1,'query':query,'phase':phase,'fetched_at':now(),
                           'endpoint':endpoint,'payload':data,
                           'payload_sha256':digest(json.dumps(data,sort_keys=True))}
                    path=write_new(folder,key,saved)
                    info['success']=True
                    audit['attempts'].append(info)
                    audit.update(complete=True,cache_reused=False,path=path,
                        osm_timestamp=data.get('osm3s',{}).get('timestamp_osm_base'))
                    return items,audit
                except urllib.error.HTTPError as exc:
                    info.update(http_status=exc.code,error=str(exc),
                                response_preview=exc.read(1200).decode(errors='replace'))
                    transient=exc.code in (429,500,502,503,504)
                except (urllib.error.URLError,TimeoutError,ConnectionError) as exc:
                    info['error']=str(exc)
                    transient=True
                except (ValueError,OSError) as exc:
                    info['error']=str(exc)
                    transient='timed out' in str(exc).lower() or 'timeout' in str(exc).lower()
                audit['attempts'].append(info)
                if attempt==0 and transient:
                    sleep(2)
                    continue
                break  # ALWAYS proceed to other endpoint, even invalid JSON/schema.
    audit['diagnostic_path']=write_new(folder,'failure_'+key,audit)
    raise AcquisitionError(('Offline cache missing/invalid' if offline else 'Both Overpass servers failed')+
                           '; '+phase+' unavailable, NOT confirmed absent. See '+audit['diagnostic_path'],audit)


def _acquire_overpass(root,project,radius,offline=False,refresh=False,opener=None,sleep=time.sleep,cancelled=None):
    audit={'schema':1,'project':project,'radius_m':radius,'time_utc':now(),
           'controls_complete':False,'context_complete':False,'tiles':[],
           'attribution':'© OpenStreetMap contributors, ODbL 1.0'}
    tile_boxes=boxes(project,radius)
    controls,roads={},{}
    try:
        for box in tile_boxes:
            if cancelled and cancelled(): raise AcquisitionError('Acquisition cancelled',audit)
            items,receipt=acquire_one(root,query_for(box,'controls'),'controls',offline,refresh,opener,sleep,cancelled)
            audit['tiles'].append(receipt)
            for e in items:
                old=controls.get(e['id'])
                if old and old!=e:
                    raise AcquisitionError('Control changed between tiles; refresh to obtain consistent evidence',audit)
                controls[e['id']]=e
        audit['controls_complete']=True
        # Successful empty point inventory needs no context download. No phantom signs.
        if controls:
            for box in tile_boxes:
                if cancelled and cancelled(): raise AcquisitionError('Acquisition cancelled',audit)
                items,receipt=acquire_one(root,query_for(box,'roads'),'roads',offline,refresh,opener,sleep,cancelled)
                audit['tiles'].append(receipt)
                for e in items:
                    key=(e['type'],e['id'])
                    old=roads.get(key)
                    if old and any(old.get(k)!=e.get(k) for k in ('version','lat','lon','nodes','tags')):
                        raise AcquisitionError('Road context changed between tiles; refresh required',audit)
                    roads[key]=e
        audit['context_complete']=True
    except AcquisitionError as exc:
        audit['failure']=exc.audit if exc.audit is not audit else {'error':str(exc)}
        audit['diagnostic_path']=write_new(Path(root)/'stop_give_way_cache','acquisition_failure',audit)
        raise AcquisitionError(str(exc)+'; audit: '+audit['diagnostic_path'],audit) from exc
    audit['inventory_nodes']=len(controls)
    audit['receipt_path']=write_new(Path(root)/'stop_give_way_cache','acquisition_success',audit)
    return {'controls':list(controls.values()),'roads':list(roads.values()),'audit':audit}


def map_url(box):
    south,west,north,east=box
    if not all(math.isfinite(v) for v in box) or not (-90<=south<north<=90 and -180<=west<east<=180):
        raise ValueError('Invalid OSM map bounds; geographic metadata must be verified')
    if (north-south)*(east-west)>.25:
        raise ValueError('OSM API map area exceeds bounded request limit')
    return MAP_API+'?bbox='+','.join(str(v) for v in (west,south,east,north))


def _validate_map_payload(data,box):
    if not isinstance(data,dict) or not isinstance(data.get('map_bounds'),list) or len(data['map_bounds'])!=4:
        raise ValueError('Missing map response bounds')
    if any(not isinstance(v,(int,float)) or not math.isfinite(v) or abs(v-requested)>1e-6
           for v,requested in zip(data['map_bounds'],box)):
        raise ValueError('Map response bounds differ from requested map')
    return validate_response(data,'roads')


def parse_map_xml(payload,box):
    """Normalize the official API's tagged nodes/complete ways, not skeletons.

    /map includes outside-bbox way members. Retain them for road topology but
    inventory ONLY the controls inside the requested tile in _acquire_map.
    Editor/user metadata and relations are not needed and are not retained.
    """
    if len(payload)>MAX_BYTES: raise ValueError('Map response exceeds 16 MiB cap')
    if b'<!DOCTYPE' in payload.upper() or b'<!ENTITY' in payload.upper():
        raise ValueError('XML entity declarations are not supported')
    try:
        doc=ET.fromstring(payload)
        if doc.tag!='osm' or doc.attrib.get('version')!='0.6' or doc.find('error') is not None:
            raise ValueError('Not a successful OSM API 0.6 map response')
        boundary=doc.find('bounds')
        if boundary is None: raise ValueError('Missing map response bounds')
        bounds=[float(boundary.attrib[k]) for k in ('minlat','minlon','maxlat','maxlon')]
        elements=[]
        for item in doc:
            if item.tag not in ('node','way'): continue
            if item.attrib.get('visible','true')!='true':
                raise ValueError('Deleted/invisible record in map response')
            tags={}
            for tag in item.findall('tag'):
                key,value=tag.attrib['k'],tag.attrib['v']
                if key in tags and tags[key]!=value: raise ValueError('Conflicting XML tags')
                tags[key]=value
            if item.tag=='way' and 'highway' not in tags: continue
            element={'type':item.tag,'id':int(item.attrib['id']),'tags':tags}
            if 'version' in item.attrib: element['version']=int(item.attrib['version'])
            if item.tag=='node':
                element.update(lat=float(item.attrib['lat']),lon=float(item.attrib['lon']))
            else:
                element['nodes']=[int(n.attrib['ref']) for n in item.findall('nd')]
            elements.append(element)
        data={'elements':elements,'map_bounds':bounds}
        _validate_map_payload(data,box)
        return data
    except (ET.ParseError,KeyError,TypeError,OverflowError) as exc:
        raise ValueError('Incomplete/malformed OSM map XML: '+str(exc)) from exc


def acquire_map_tile(root,box,offline=False,refresh=False,opener=None,sleep=time.sleep,cancelled=None):
    """Exact-bounds portable cache and one small, sequential, read-only GET."""
    opener=opener or urllib.request.urlopen
    url=map_url(box); key='osm_map_'+digest(url)
    folder=Path(root)/'stop_give_way_cache'
    audit={'phase':'map','source':'official-osm-map-api','url':url,'bounds':list(box),
           'time_utc':now(),'attempts':[],'complete':False}
    for path in sorted(folder.glob(key+'_*.json'),key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True):
        if refresh and not offline: break
        try:
            saved=json.loads(path.read_text(encoding='utf-8'))
            if saved['query']!=url or saved['payload_sha256']!=digest(json.dumps(saved['payload'],sort_keys=True)):
                raise ValueError('Cache integrity/bounds mismatch')
            items=_validate_map_payload(saved['payload'],box)
            audit.update(complete=True,cache_reused=True,path=str(path),fetched_at=saved.get('fetched_at'))
            return items,audit
        except (ValueError,OSError,KeyError,TypeError) as exc:
            audit['attempts'].append({'cache':str(path),'error':str(exc)})
    if not offline:
        for attempt in range(2):
            if cancelled and cancelled(): raise AcquisitionError('Acquisition cancelled',audit)
            info={'endpoint':MAP_API,'method':'GET','attempt':attempt+1,'client_timeout_s':50}
            transient=False
            try:
                request=urllib.request.Request(url,headers={
                    'User-Agent':'TownBuilder-StopGiveWay/'+VERSION,'Accept':'application/xml'})
                with opener(request,timeout=50) as response:
                    payload=response.read(MAX_BYTES+1)
                    info['http_status']=getattr(response,'status',200)
                info.update(bytes=len(payload),response_sha256=digest(payload))
                data=parse_map_xml(payload,box)
                saved={'schema':2,'phase':'map','query':url,'fetched_at':now(),
                       'endpoint':MAP_API,'payload':data,
                       'payload_sha256':digest(json.dumps(data,sort_keys=True))}
                path=write_new(folder,key,saved)
                info['success']=True; audit['attempts'].append(info)
                audit.update(complete=True,cache_reused=False,path=path,fetched_at=saved['fetched_at'])
                return data['elements'],audit
            except urllib.error.HTTPError as exc:
                info.update(http_status=exc.code,error=str(exc),response_preview=exc.read(1200).decode(errors='replace'))
                transient=exc.code in (429,500,502,503,504)
            except (urllib.error.URLError,TimeoutError,ConnectionError) as exc:
                info['error']=str(exc); transient=True
            except (ValueError,OSError) as exc:
                info['error']=str(exc)
            audit['attempts'].append(info)
            if transient and attempt==0:
                sleep(2)
                continue
            break
    audit['diagnostic_path']=write_new(folder,'map_failure_'+digest(url),audit)
    raise AcquisitionError('OSM map API unavailable; NOT confirmed absent',audit)


def _acquire_map(root,project,radius,offline=False,refresh=False,opener=None,sleep=time.sleep,cancelled=None):
    audit={'schema':2,'source':'official-osm-map-api','project':project,'radius_m':radius,
           'time_utc':now(),'controls_complete':False,'context_complete':False,'tiles':[],
           'attribution':'© OpenStreetMap contributors, ODbL 1.0'}
    controls,roads={},{}
    try:
        for index,box in enumerate(boxes(project,radius)):
            if cancelled and cancelled(): raise AcquisitionError('Acquisition cancelled',audit)
            # Sequential bounded requests, not bulk/concurrent public API traffic.
            if index and not offline: sleep(.5)
            items,receipt=acquire_map_tile(root,box,offline,refresh,opener,sleep,cancelled)
            audit['tiles'].append(receipt)
            for item in items:
                key=(item['type'],item['id'])
                old=roads.get(key)
                if old and old!=item:
                    raise AcquisitionError('Map records changed between tiles; refresh required',audit)
                roads[key]=item
                if item['type']!='node': continue
                south,west,north,east=box
                if not (south<=item['lat']<=north and west<=item['lon']<=east): continue
                try: relevant=classify(item.get('tags',{})) is not None
                except ValueError: relevant=True  # Preserve conflict for explicit planner skip.
                if relevant: controls[item['id']]=item
        audit.update(controls_complete=True,context_complete=True,inventory_nodes=len(controls))
        audit['receipt_path']=write_new(Path(root)/'stop_give_way_cache','acquisition_success',audit)
        return {'controls':list(controls.values()),'roads':list(roads.values()),'audit':audit}
    except AcquisitionError as exc:
        if exc.audit is not audit: audit['failure']=exc.audit
        audit['error']=str(exc)
        raise AcquisitionError(str(exc),audit) from exc


def acquire(root,project,radius,offline=False,refresh=False,opener=None,sleep=time.sleep,cancelled=None):
    """Current scene bounds ONLY: official bounded map GET, then Overpass.

    First source returns controls AND fresh road members in the same snapshot.
    No town IDs/coordinates, bundled town data or manual cache packs exist here.
    """
    validate_project(project,radius)
    try:
        return _acquire_map(root,project,radius,offline,refresh,opener,sleep,cancelled)
    except AcquisitionError as map_error:
        if cancelled and cancelled(): raise
        try:
            result=_acquire_overpass(root,project,radius,offline,refresh,opener,sleep,cancelled)
            result['audit']['map_api_failure']=map_error.audit
            result['audit']['source']='overpass-fallback'
            result['audit']['receipt_path']=write_new(Path(root)/'stop_give_way_cache','acquisition_success',result['audit'])
            return result
        except AcquisitionError as overpass_error:
            audit={'schema':2,'project':project,'radius_m':radius,'time_utc':now(),
                   'controls_complete':False,'context_complete':False,
                   'map_api':map_error.audit,'overpass':overpass_error.audit}
            audit['diagnostic_path']=write_new(Path(root)/'stop_give_way_cache','acquisition_failure',audit)
            raise AcquisitionError('OSM map API and Overpass unavailable; controls NOT confirmed absent. See '+audit['diagnostic_path'],audit) from overpass_error


def recover_scene(metadata,blend_file='',abspath=None,override=''):
    """Read persisted custom metadata, not runtime scene.tb048 RNA."""
    abspath=abspath or (lambda p:str(Path(p).expanduser()))
    project=json.loads(metadata.get('tb048_project','null'))
    if not isinstance(project,dict): raise ValueError('Missing saved TownBuilder origin')
    radius=float(metadata.get('tb045_expected_width_m',0))/2
    validate_project(project,radius)
    raw=metadata.get('tb048',{})
    if not hasattr(raw,'get'): raw={}
    roots=[]
    for value in ([override] if override.strip() else
                  [raw.get('cache',''),str(Path(abspath(metadata['tb2_output'])).parent.parent) if metadata.get('tb2_output') else '',
                   str(Path(abspath(blend_file)).parent) if blend_file else '']):
        if isinstance(value,str) and value.strip():
            p=Path(abspath(value)).expanduser()
            if p.is_dir() and p not in roots: roots.append(p)
    if not roots: raise ValueError('Saved cache folder unavailable; select moved cache root (no map regeneration)')
    root=max(roots,key=lambda p:(int((p/'stop_give_way_cache').is_dir()),int((p/'sources').is_dir())))
    return project,radius,str(root)


def road_ok(tags):
    return (tags.get('highway') in ROADS and tags.get('tunnel') in (None,'no') and
            tags.get('bridge') in (None,'no') and tags.get('junction')!='roundabout' and
            tags.get('layer','0') in ('0',0) and not any(tags.get(k) in ('no','private') for k in ('access','vehicle','motor_vehicle')))


def direction_for(node,way):
    """Return way-relative travel direction only; never guess numeric semantics."""
    tags=node.get('tags',{})
    hints=set()
    for key in ('direction','traffic_sign:direction'):
        value=tags.get(key)
        if value in ('forward','backward'): hints.add(1 if value=='forward' else -1)
        elif value not in (None,''): raise ValueError('Numeric/compass/ambiguous direction requires manual review')
    for suffix,value in (('forward',1),('backward',-1)):
        if classify({'traffic_sign':tags.get('traffic_sign:'+suffix,'')}): hints.add(value)
    if len(hints)>1: raise ValueError('Conflicting/bidirectional control; do not invent two approaches')
    return next(iter(hints),None)


def infer_direction(nid,graph,points,way):
    """Only a unique nearest same-network junction; explicitly inferred travel."""
    targets=[]
    for first in sorted(graph.get(nid,{})):
        queue=[(graph[nid][first],first)]
        visited={nid}
        while queue:
            dist,current=heapq.heappop(queue)
            if current in visited or dist>65: continue
            visited.add(current)
            if len(graph.get(current,{}))>=3:
                targets.append((dist,first,current)); break
            for other,length in graph.get(current,{}).items():
                if other not in visited: heapq.heappush(queue,(dist+length,other))
    if not targets: raise ValueError('No tagged direction and no nearby connected junction')
    targets.sort()
    if len(targets)>1 and targets[1][0]-targets[0][0]<15:
        raise ValueError('Two plausible junction directions; ambiguous')
    indices=[i for i,n in enumerate(way['nodes']) if n==nid]
    if len(indices)!=1: raise ValueError('Repeated node in way; ambiguous direction')
    i=indices[0]; first=targets[0][1]
    if i+1<len(way['nodes']) and way['nodes'][i+1]==first: return 1
    if i>0 and way['nodes'][i-1]==first: return -1
    raise ValueError('Junction direction is not on the selected way')


def plan(source,project,radius,allow_inferred=True):
    validate_project(project,radius)
    audit=source['audit']
    if not audit.get('controls_complete') or not audit.get('context_complete'):
        raise ValueError('Incomplete acquisition; cannot build a control preview')
    nodes={e['id']:e for e in source['roads'] if e['type']=='node'}
    ways={e['id']:e for e in source['roads'] if e['type']=='way'}
    points={nid:xy(n,project) for nid,n in nodes.items()}
    containing={}; graph={}
    for wid,way in ways.items():
        if not road_ok(way.get('tags',{})): continue
        for nid in way['nodes']: containing.setdefault(nid,set()).add(wid)
        for a,b in zip(way['nodes'],way['nodes'][1:]):
            if a not in points or b not in points: continue
            length=math.dist(points[a],points[b])
            if length<.01: continue
            graph.setdefault(a,{})[b]=length; graph.setdefault(b,{})[a]=length
    result={'schema':1,'version':VERSION,'features':[],'skipped':[],
            'mapped_counts':{'stop':0,'give_way':0},'acquisition':audit,
            'warnings':['Static mesh scenery only; no functional traffic rules.',
                        'Mapped evidence is not complete real-world coverage. Placement is inferred and must be reviewed.']}
    for node in sorted(source['controls'],key=lambda n:n['id']):
        try:
            kind=classify(node.get('tags',{}))
            if not kind: continue
            result['mapped_counts'][kind]+=1
            nid=node['id']; p=xy(node,project)
            if max(map(abs,p))>radius: continue
            if node.get('tags',{}).get('stop')=='all': raise ValueError('All-way stop layout needs manual review')
            if nid not in nodes: raise ValueError('Off-way pole: no connected road node; not snapping to a nearby street')
            if math.dist(p,points[nid])>.5: raise ValueError('Control moved >0.5 m since context; refresh, no silent mixing')
            if node.get('version') and nodes[nid].get('version') and node['version']!=nodes[nid]['version']:
                raise ValueError('Control/context node versions differ; refresh')
            if classify(nodes[nid].get('tags',{}))!=kind:
                raise ValueError('Control/context tags differ; refresh')
            connected=containing.get(nid,set())
            if len(connected)!=1 or len(graph.get(nid,{}))>2:
                raise ValueError('Junction-centre or split-way control; approach ambiguous')
            way=ways[next(iter(connected))]
            direction=direction_for(node,way)
            inferred=direction is None
            if inferred:
                if not allow_inferred: raise ValueError('Direction absent; inferred directions disabled')
                direction=infer_direction(nid,graph,points,way)
            tags=way.get('tags',{})
            oneway=tags.get('oneway')
            if oneway in ('yes','1','true') and direction==-1 or oneway=='-1' and direction==1:
                raise ValueError('Control direction conflicts with one-way travel')
            idx=way['nodes'].index(nid)
            target=idx+direction
            if 0<=target<len(way['nodes']):
                q=points[way['nodes'][target]]; dx,dy=q[0]-p[0],q[1]-p[1]
            elif 0<=idx-direction<len(way['nodes']):
                q=points[way['nodes'][idx-direction]]; dx,dy=p[0]-q[0],p[1]-q[1]
            else: raise ValueError('No usable road tangent')
            size=math.hypot(dx,dy)
            if size<.01: raise ValueError('Degenerate road tangent')
            travel=(dx/size,dy/size)
            left=(-travel[1],travel[0])  # AU left-hand approach; NEVER right verge.
            result['features'].append({'id':'osm_node_'+str(nid),'kind':kind,'osm_node':nid,
                'osm_way':way['id'],'source_tags':node.get('tags',{}),'source_xy':list(p),
                'source_latlon':[node['lat'],node['lon']],'travel':travel,'left':left,
                'normal':[-travel[0],-travel[1]],'inferred_direction':inferred,
                'direction_evidence':'nearest unique connected junction' if inferred else 'mapped way-relative direction',
                'inferred_placement':True,'evidence':'Mapped OSM '+kind+'; pole placement inferred on AU left verge',
                'xy':list(p),'footprint_radius_m':.62})
        except ValueError as exc:
            result['skipped'].append({'osm_node':node['id'],'tags':node.get('tags',{}),'reason':str(exc)})
    return result


def fit(feature,road_distance,height,building_distance,radius,clearance=.75,occupied=()):
    """Bounded AU left-verge search, never a radial search across carriageways."""
    p=feature['source_xy']; left=feature['left']; travel=feature['travel']; extent=.62
    accepted=[]
    for along in (0,-1,1,-2,2,-3,3):
        for step in range(4,49):
            offset=step*.25
            q=(p[0]+left[0]*offset+travel[0]*along,p[1]+left[1]*offset+travel[1]*along)
            if max(map(abs,q))+extent>=radius-1: continue
            gap=road_distance(*q)
            if gap is None or not math.isfinite(gap) or not extent+clearance<=gap<=extent+clearance+2: continue
            house=building_distance(*q)
            if math.isnan(house) or house<extent+.4: continue
            if any(math.dist(q,other)<extent+other_extent+.3 for other,other_extent in occupied): continue
            try: z=height(*q)
            except ValueError: continue
            if not math.isfinite(z): continue
            accepted.append((abs(along)*2+offset,q,z,gap))
    if not accepted: raise ValueError('No safe AU-left verge on actual mesh within 12 m lateral / 3 m along-road; skipped')
    _,q,z,gap=min(accepted)
    f=copy.deepcopy(feature)
    f.update(xy=list(q),z=z,road_mesh_clearance_m=gap,verge_adjustment_m=math.dist(p,q))
    return f