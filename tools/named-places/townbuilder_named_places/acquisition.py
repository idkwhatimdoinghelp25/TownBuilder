"""Portable, bounded OSM acquisition. No bpy imports or scene side effects."""
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4
import xml.etree.ElementTree as ET
from . import core

CACHE = 'named_places_cache'
MAP_API = 'https://api.openstreetmap.org/api/0.6/map'
FALLBACKS = ('https://overpass-api.de/api/interpreter',
             'https://overpass.private.coffee/api/interpreter')


class AcquisitionError(ValueError):
    def __init__(self,message,audit=None):
        super().__init__(message)
        self.audit=audit or {}


def digest(raw):
    return hashlib.sha256(raw if isinstance(raw,bytes) else raw.encode()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def append_json(folder,prefix,payload):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/(prefix+'_'+uuid4().hex+'.json')
    with path.open('x',encoding='utf-8') as stream:
        json.dump(payload,stream,indent=2,allow_nan=False,ensure_ascii=False)
    return path


def boxes(origin,radius):
    core.project_xy(origin['longitude'],origin['latitude'],origin)
    if type(radius) not in (int,float) or not math.isfinite(radius) or not 30 <= radius <= 3200:
        raise ValueError('Supported half extent is 30–3200 metres')
    n=max(1,math.ceil(radius/800))
    step=2*radius/n
    scale=111320*math.cos(math.radians(origin['latitude']))
    result=[]
    for y in range(n):
        for x in range(n):
            west=origin['longitude']+(-radius+x*step)/scale
            east=origin['longitude']+(-radius+(x+1)*step)/scale
            south=origin['latitude']+(-radius+y*step)/111320
            north=origin['latitude']+(-radius+(y+1)*step)/111320
            if not (-180 < west < east < 180 and -90 < south < north < 90):
                raise ValueError('Unsupported map bounds')
            result.append((west,south,east,north))
    return result


def map_url(box):
    return MAP_API+'?bbox='+','.join(map(str,box))


def overpass_query(box):
    west,south,east,north=box
    bounds=','.join(map(str,(south,west,north,east)))
    # Named inventory, unnamed footprints, sites and roads: not control-only filters.
    selectors=('name','official_name','brand','operator','building','amenity','shop',
               'office','tourism','leisure','craft','healthcare','historic','landuse','highway')
    return ('[out:json][timeout:25];('+''.join(f'nwr["{key}"]({bounds});' for key in selectors)+
            ');out meta;>>;out meta qt;')


def from_overpass(raw):
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get('remark') or data.get('error') or not isinstance(data.get('elements'),list):
        raise ValueError('Incomplete Overpass result, not an empty inventory')
    # Canonicalize through the same validated node/way/relation parser.
    root=ET.Element('osm',{'version':'0.6'})
    for item in data['elements']:
        if item.get('type') not in ('node','way','relation') or type(item.get('id')) is not int:
            raise ValueError('Malformed Overpass element')
        attrs={'id':str(item['id'])}
        if 'version' in item: attrs['version']=str(item['version'])
        if item['type']=='node':
            attrs.update(lon=str(item['lon']),lat=str(item['lat']))
        element=ET.SubElement(root,item['type'],attrs)
        if item['type']=='way':
            for ref in item['nodes']: ET.SubElement(element,'nd',{'ref':str(ref)})
        if item['type']=='relation':
            for member in item['members']:
                ET.SubElement(element,'member',{'type':member['type'],'ref':str(member['ref']),
                                                'role':member.get('role','')})
        for key,value in item.get('tags',{}).items():
            ET.SubElement(element,'tag',{'k':key,'v':value})
    return core.parse_xml(ET.tostring(root))


def merge(target,incoming):
    for key,value in incoming.items():
        if key in target and target[key] != value:
            raise AcquisitionError('Source changed/conflicting duplicate '+str(key)+'; no scene build permitted')
    target.update(incoming)


def request(root,url,*,query=None,box=None,offline=False,refresh=False,
            opener=urlopen,sleep=time.sleep,cancelled=lambda:False):
    folder=Path(root)/CACHE
    identity={'schema':core.SCHEMA,'url':url,'query':query,'box':box}
    key=digest(json.dumps(identity,sort_keys=True))
    audit={'request':identity,'attempts':[],'complete':False}

    def decode(raw):
        if len(raw)>core.MAX_BYTES: raise ValueError('Response exceeds 24 MiB')
        return from_overpass(raw) if query else core.parse_xml(raw,box)

    if not refresh or offline:
        for path in sorted(folder.glob(key+'_*.json'),key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True):
            try:
                saved=json.loads(path.read_text(encoding='utf-8'))
                if saved['identity']!=json.loads(json.dumps(identity)):
                    raise ValueError('Cache request mismatch')
                raw=saved['raw'].encode('utf-8')
                if saved['sha256']!=digest(raw): raise ValueError('Cache hash mismatch')
                records=decode(raw)
                audit.update(complete=True,cache_reused=True,path=path.name,fetched_at=saved['fetched_at'])
                return records,audit
            except (ValueError,KeyError,TypeError,OSError) as exc:
                audit['attempts'].append({'cache':path.name,'error':str(exc)})
    if not offline:
        for attempt in range(2):
            if cancelled(): raise AcquisitionError('Cancelled; existing scene output retained',audit)
            info={'attempt':attempt+1}
            transient=False
            try:
                data=urlencode({'data':query}).encode() if query else None
                req=Request(url,data=data,headers={'User-Agent':'TownBuilder-NamedPlaces/0.1'})
                with opener(req,timeout=35) as response:
                    raw=response.read(core.MAX_BYTES+1)
                if cancelled(): raise AcquisitionError('Cancelled; no new scene output',audit)
                records=decode(raw)
                stamp=now()
                path=append_json(folder,key,{'identity':identity,'raw':raw.decode('utf-8'),
                                             'sha256':digest(raw),'fetched_at':stamp})
                audit['attempts'].append({'attempt':attempt+1,'success':True,'bytes':len(raw)})
                audit.update(complete=True,cache_reused=False,path=path.name,fetched_at=stamp)
                return records,audit
            except AcquisitionError:
                raise
            except HTTPError as exc:
                info.update(http_status=exc.code,error=str(exc))
                transient=exc.code in (500,502,503,504)
            except (URLError,TimeoutError,ConnectionError) as exc:
                info['error']=str(exc)
                transient=True
            except (ValueError,KeyError,TypeError,OSError) as exc:
                info['error']=str(exc)
            audit['attempts'].append(info)
            if not transient or attempt: break
            sleep(2)
    audit['diagnostic']=append_json(folder,'unavailable_'+key,audit).name
    raise AcquisitionError('Source unavailable, not a confirmed empty inventory',audit)


def acquire(root,origin,radius,*,offline=False,refresh=False,opener=urlopen,
            sleep=time.sleep,cancelled=lambda:False):
    tiles=boxes(origin,radius)
    audit={'origin':origin,'half_extent_m':radius,'routes':[],
           'attribution':'© OpenStreetMap contributors, ODbL 1.0; https://www.openstreetmap.org/copyright'}
    options=dict(offline=offline,refresh=refresh,opener=opener,sleep=sleep,cancelled=cancelled)
    for route in ('official-osm-map-api',)+FALLBACKS:
        records={}
        receipt={'source':route,'requests':[],'complete':False}
        audit['routes'].append(receipt)
        try:
            for i,box in enumerate(tiles):
                if cancelled(): raise AcquisitionError('Cancelled',audit)
                if i and not offline: sleep(.5)
                items,r=request(root,map_url(box) if route=='official-osm-map-api' else route,
                                box=list(box) if route=='official-osm-map-api' else None,
                                query=None if route=='official-osm-map-api' else overpass_query(box),**options)
                receipt['requests'].append(r)
                merge(records,items)
            # Complete relevant named/building multipolygons; map API does not
            # guarantee all relation members. Sites keep explicit member evidence.
            required=[]
            for key,record in records.items():
                if key[0]!='relation' or record['tags'].get('type')!='multipolygon': continue
                if not core.named_premise(record['tags']) and record['tags'].get('building') in (None,'no'): continue
                if any((m['type'],m['ref']) not in records or
                       m['type']=='way' and any(('node',ref) not in records for ref in records[(m['type'],m['ref'])]['nodes'])
                       for m in record['members'] if m['role'] in ('','outer','inner')):
                    required.append(record['id'])
            if len(required)>64:
                raise AcquisitionError('More than 64 incomplete relevant relations; acquisition incomplete, output retained')
            for ident in required:
                if cancelled(): raise AcquisitionError('Cancelled',audit)
                items,r=request(root,f'https://api.openstreetmap.org/api/0.6/relation/{ident}/full',**options)
                if ('relation',ident) not in items:
                    raise AcquisitionError('Requested relation missing; incomplete response')
                receipt['requests'].append(r)
                merge(records,items)
            # Geometry failures remain explicit per-feature. A missing tile never
            # becomes a successful partial map or a confirmed empty inventory.
            receipt['complete']=True
            audit.update(complete=True,route=route,acquired_at=now())
            audit['receipt']=append_json(Path(root)/CACHE,'whole_map_receipt',audit).name
            return records,audit
        except AcquisitionError as exc:
            receipt['error']=str(exc)
            receipt['failure_audit']=exc.audit
            if cancelled(): raise
    audit['complete']=False
    audit['receipt']=append_json(Path(root)/CACHE,'whole_map_unavailable',audit).name
    raise AcquisitionError('Whole-map acquisition unavailable; existing output retained',audit)