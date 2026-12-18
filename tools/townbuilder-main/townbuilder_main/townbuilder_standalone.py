import bpy, numpy as np, math, json, csv, io, gzip, struct, hashlib, time
import urllib.request, urllib.parse, urllib.error
from pathlib import Path
from datetime import datetime
from uuid import uuid4
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt, tessellate_polygon
from mathutils.bvhtree import BVHTree
from bpy.props import StringProperty, FloatProperty, BoolProperty, PointerProperty, EnumProperty

UA={'User-Agent':'TownBuilder/0.5.6 Blender geographic map builder'}
QLD='https://spatial-img.information.qld.gov.au/arcgis/rest/services/'
MS='https://bfppub.blob.core.windows.net/%24web/2026-11-12/'
TB_VERSION='0.5.6'
TB_TAG='056'

_TB049_LOG=None

def tb049_status(message):
    line=time.strftime('%H:%M:%S')+' '+str(message)
    print('TownBuilder: '+line,flush=True)
    if _TB049_LOG is not None:
        try:
            with Path(_TB049_LOG).open('a',encoding='utf-8') as stream:stream.write(line+'\n')
        except OSError:pass

def tb049_source_label(url):
    parsed=urllib.parse.urlsplit(url);path=parsed.path.lower()
    if '/basemaps/' in path:return 'Queensland aerial imagery'
    if '/elevation/' in path:return 'Queensland terrain'
    if 'nominatim' in parsed.netloc:return 'Location name lookup'
    if 'overpass' in parsed.netloc:return 'OpenStreetMap roads'
    if 'blob.core.windows.net' in parsed.netloc:return 'Microsoft building footprints'
    return 'Source '+parsed.netloc

def download(folder,url,params=None,post=False,timeout=45,retries=1):
    if retries not in (0,1):raise ValueError('Only zero or one transient retry supported.')
    encoded=urllib.parse.urlencode(params or {})
    address=url+('?'+encoded if encoded and not post else '')
    path=folder/hashlib.sha256((address+(encoded if post else '')).encode()).hexdigest()
    label=tb049_source_label(url);endpoint=urllib.parse.urlsplit(url).path.rsplit('/',1)[-1]
    if path.is_file():
        tb049_status(label+' / '+endpoint+': using cached completed request')
        return path
    req=urllib.request.Request(address,data=encoded.encode() if post else None,headers=UA)
    for attempt in range(retries+1):
        tb049_status(label+' / '+endpoint+': downloading (attempt '+str(attempt+1)+'/'+str(retries+1)+', '+str(timeout)+'s socket timeout)')
        try:
            with urllib.request.urlopen(req,timeout=timeout) as response:raw=response.read(64_000_001)
            if len(raw)>64_000_000:raise RuntimeError('Source exceeds 64MB download limit.')
            if not raw:raise RuntimeError('Source returned no data.')
            if raw.lstrip()[:1]==b'{':
                error=json.loads(raw).get('error')
                if error:raise RuntimeError(str(error)[:300])
            path.write_bytes(raw)
            tb049_status(label+': received '+str(len(raw))+' bytes')
            return path
        except urllib.error.HTTPError as exc:
            if attempt>=retries or exc.code not in (429,500,502,503,504):
                message=label+' / '+endpoint+' failed: HTTP '+str(exc.code)+'. No substitute data used. See LAST_DOWNLOAD.log in your output root.'
                tb049_status(message);raise RuntimeError(message) from exc
            tb049_status(label+': temporary HTTP '+str(exc.code)+'; retrying once')
            time.sleep(2)
        except (urllib.error.URLError,TimeoutError,ConnectionError) as exc:
            reason=getattr(exc,'reason',exc)
            transient=isinstance(reason,(TimeoutError,ConnectionError)) or getattr(reason,'errno',None) in (-3,11,54,60,104,110,10054,10060)
            if attempt>=retries or not transient:
                detail='timed out' if isinstance(reason,TimeoutError) else str(reason)[:180]
                message=label+' / '+endpoint+' '+detail+'. No substitute data used. See LAST_DOWNLOAD.log in your output root.'
                tb049_status(message);raise RuntimeError(message) from exc
            tb049_status(label+': temporary connection failure; retrying once')
            time.sleep(2)
        except Exception as exc:
            message=label+' / '+endpoint+' failed: '+str(exc)[:220]
            tb049_status(message);raise RuntimeError(message) from exc

def js(folder,url,params=None,post=False):
    return json.loads(download(folder,url,params,post).read_bytes())

def tb054_validate_osm(obj):
    if not isinstance(obj,dict) or obj.get('error') or obj.get('remark'):
        raise RuntimeError('Overpass returned an error/partial-result remark; refusing incomplete roads.')
    elements=obj.get('elements')
    if not isinstance(elements,list) or not elements:
        raise RuntimeError('Overpass response has no geographic elements.')
    nodes={};ways=[]
    for item in elements:
        if not isinstance(item,dict) or not isinstance(item.get('id'),int):
            raise RuntimeError('Invalid Overpass element record.')
        if item.get('type')=='node':
            lat,lon=item.get('lat'),item.get('lon')
            if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in (lat,lon)) or not (-90<=lat<=90 and -180<=lon<=180):
                raise RuntimeError('Invalid Overpass node coordinates.')
            if item['id'] in nodes and nodes[item['id']]!=item:
                raise RuntimeError('Conflicting duplicate Overpass nodes.')
            nodes[item['id']]=item
        elif item.get('type')=='way':ways.append(item)
        else:raise RuntimeError('Unexpected Overpass element type for way/node query.')
    roads=0
    for item in ways:
        refs=item.get('nodes');tags=item.get('tags',{})
        if not isinstance(refs,list) or len(refs)<2 or not all(isinstance(i,int) and i in nodes for i in refs) or not isinstance(tags,dict):
            raise RuntimeError('Overpass way references missing/invalid nodes; refusing partial geometry.')
        if tags.get('highway'):roads+=1
    if not roads:raise RuntimeError('No highway ways returned for this area; cannot generate a road map.')
    return {'elements':len(elements),'nodes':len(nodes),'ways':len(ways),'highway_ways':roads}

def tb054_osm(cache,query):
    routes=['https://overpass-api.de/api/interpreter','https://overpass.private.coffee/api/interpreter']
    params={'data':query};encoded=urllib.parse.urlencode(params)
    # Preserve0.5.3 POST cache keys; try any complete validated cache before
    # networking so a successful alternate also remains usable offline.
    query_hash=hashlib.sha256(query.encode()).hexdigest()
    audit={'query_sha256':query_hash,'query':query,'attempts':[]}
    report=Path(cache).parent/'LAST_ROADS_ATTEMPT.json'
    validated=Path(cache)/('osm_validated_'+query_hash+'.json')
    def transient(exc):
        while exc is not None:
            if isinstance(exc,urllib.error.HTTPError):return exc.code in (429,500,502,503,504)
            if isinstance(exc,(TimeoutError,ConnectionError)):return True
            if isinstance(exc,urllib.error.URLError):
                reason=exc.reason
                return isinstance(reason,(TimeoutError,ConnectionError)) or getattr(reason,'errno',None) in (-3,11,54,60,104,110,10054,10060)
            exc=exc.__cause__
        return False
    def record():
        try:report.write_text(json.dumps(audit,indent=2))
        except OSError:pass
    def accept(path,url,cached):
        obj=json.loads(path.read_bytes());counts=tb054_validate_osm(obj)
        # Store only complete, validated responses here. Existing raw downloads
        # are preserved; partial/error responses never become the preferred cache.
        if not validated.exists():validated.write_bytes(path.read_bytes())
        audit.update(accepted=True,url=url,used_cache=cached,**counts);record()
        tb049_status('OpenStreetMap accepted: '+str(counts['highway_ways'])+' highway ways, '+str(counts['nodes'])+' nodes'+(' from cache' if cached else ' from '+urllib.parse.urlsplit(url).hostname))
        return obj
    if validated.is_file():
        try:return accept(validated,'local-validated-query-cache',True)
        except (RuntimeError,ValueError) as exc:
            audit['attempts'].append({'cached':True,'error':str(exc)});record()
    for url in routes:
        path=Path(cache)/hashlib.sha256((url+encoded).encode()).hexdigest()
        if path.is_file():
            try:return accept(path,url,True)
            except (RuntimeError,ValueError) as exc:
                audit['attempts'].append({'url':url,'cached':True,'error':str(exc)});record()
                # Do not delete a suspect cached file. Ignore it this attempt.
    errors=[];retry_primary=False
    for index,url in enumerate(routes+[routes[0]]):
        if index==2:
            if not retry_primary:break
            tb049_status('Road servers temporarily unavailable; pausing2s before ONE final primary retry')
            time.sleep(2)
        path=Path(cache)/hashlib.sha256((url+encoded).encode()).hexdigest()
        folder=Path(cache)
        if path.is_file():
            # A malformed or partial raw cache must not permanently block this
            # provider. Refresh in a NEW folder; never delete/overwrite its data.
            from uuid import uuid4
            folder=Path(cache)/('osm_refresh_'+uuid4().hex[:12]);folder.mkdir()
        tb049_status('Requesting unchanged OSM area/query from '+urllib.parse.urlsplit(url).hostname)
        try:
            # One request per independent instance. Move on after a gateway
            # failure instead of twice hitting the same failing instance.
            path=download(folder,url,params,True,timeout=45,retries=0)
            return accept(path,url,False)
        except (RuntimeError,ValueError) as exc:
            if index==0:retry_primary=transient(exc)
            errors.append(str(exc));audit['attempts'].append({'url':url,'cached':False,'error':str(exc)});record()
    audit['accepted']=False;record()
    raise RuntimeError('OpenStreetMap road sources unavailable or invalid. Completed terrain/aerial downloads retained. See LAST_ROADS_ATTEMPT.json and LAST_DOWNLOAD.log. '+'; '.join(errors))

def cut(poly,r):
    poly=[tuple(p) for p in poly]
    for axis,bound,sign in ((0,-r,1),(0,r,-1),(1,-r,1),(1,r,-1)):
        if not poly:return []
        out=[]; a=poly[-1]; ina=sign*(a[axis]-bound)>=0
        for b in poly:
            inb=sign*(b[axis]-bound)>=0
            if ina!=inb:
                t=(bound-a[axis])/(b[axis]-a[axis]);out.append(tuple(a[k]+t*(b[k]-a[k]) for k in (0,1)))
            if inb:out.append(b)
            a,ina=b,inb
        poly=out
    p=[]
    for q in poly:
        if not p or math.dist(q,p[-1])>1e-5:p.append(q)
    if len(p)>1 and math.dist(p[0],p[-1])<1e-5:p.pop()
    if len(p)<3:return []
    area=sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(p,p[1:]+p[:1]))
    return (p if area>0 else p[::-1]) if abs(area)>1e-7 else []

def inside(point,poly):
    x,y=point; yes=False; a=poly[-1]
    for b in poly:
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:yes=not yes
        a=b
    return yes

def band(points,width,r):
    p=np.array(points,float); closed=np.linalg.norm(p[0]-p[-1])<.01
    if closed:p=p[:-1]
    if len(p)<2:return []
    offsets=[]
    for i,v in enumerate(p):
        a=v-p[i-1] if i or closed else p[1]-v
        b=p[(i+1)%len(p)]-v if i<len(p)-1 or closed else a.copy()
        a/=max(np.linalg.norm(a),1e-9);b/=max(np.linalg.norm(b),1e-9)
        n=np.array([-a[1]-b[1],a[0]+b[0]])
        if np.linalg.norm(n)<.001:n=np.array([-b[1],b[0]])
        n/=max(np.linalg.norm(n),1e-9)
        offsets.append(n*min(width,width/2/max(.5,float(n@np.array([-b[1],b[0]])))))
    return [q for i in range(len(p) if closed else len(p)-1)
        for j in [(i+1)%len(p)] for q in [cut([p[i]+offsets[i],p[i]-offsets[i],p[j]-offsets[j],p[j]+offsets[j]],r)] if q]

def num(value,default):
    try:
        v=float(str(value).lower().removesuffix('m').strip())
        return v if math.isfinite(v) else default
    except (ValueError,TypeError):return default

def read_tiff(path):
    raw=path.read_bytes(); order='<' if raw[:2]==b'II' else '>'
    if raw[:2] not in (b'II',b'MM'):raise RuntimeError('DEM response is not TIFF.')
    def unpack(fmt,pos):return struct.unpack_from(order+fmt,raw,pos)
    if unpack('H',2)[0]!=42:raise RuntimeError('Unsupported TIFF version.')
    directory=unpack('I',4)[0]; tags={}
    for i in range(unpack('H',directory)[0]):
        pos=directory+2+12*i; tag,kind,count=unpack('HHI',pos)
        if kind not in (3,4):continue
        size,code=(2,'H') if kind==3 else (4,'I')
        start=pos+8 if count*size<=4 else unpack('I',pos+8)[0]
        tags[tag]=unpack(code*count,start)
    def one(k,d=None):return tags.get(k,(d,))[0]
    if (one(259,1),one(258),one(339),one(277,1))!=(1,32,3,1):raise RuntimeError('DEM needs uncompressed float32 TIFF.')
    w,h=one(256),one(257); a=np.full((h,w),np.nan)
    if 324 in tags:
        tw,th=one(322),one(323); cols=math.ceil(w/tw)
        for i,offset in enumerate(tags[324]):
            tile=np.frombuffer(raw,dtype=order+'f4',count=tw*th,offset=offset).reshape(th,tw)
            x,y=i%cols*tw,i//cols*th; hh,ww=min(th,h-y),min(tw,w-x)
            if hh>0 and ww>0:a[y:y+hh,x:x+ww]=tile[:hh,:ww]
    elif 273 in tags:
        rows=one(278,h)
        for i,offset in enumerate(tags[273]):
            start=i*rows; count=min(rows,h-start)
            a[start:start+count]=np.frombuffer(raw,dtype=order+'f4',count=count*w,offset=offset).reshape(count,w)
    else:raise RuntimeError('Unsupported TIFF storage.')
    if not np.all(np.isfinite(a)&(a>-1000)&(a<10000)):raise RuntimeError('DEM has missing/invalid heights; not substituting flat terrain.')
    return np.flipud(a)

def tb050_validate_dem(path,bounds,expected_crs=4326):
    """Validate unchanged reader output PLUS requested size/CRS/extent; no infill."""
    raw=path.read_bytes();order='<' if raw[:2]==b'II' else '>'
    if len(raw)<8 or raw[:2] not in (b'II',b'MM') or struct.unpack_from(order+'H',raw,2)[0]!=42:
        raise RuntimeError('Terrain response is not a supported classic TIFF.')
    directory=struct.unpack_from(order+'I',raw,4)[0];tags={}
    for i in range(struct.unpack_from(order+'H',raw,directory)[0]):
        pos=directory+2+12*i;tag,kind,count=struct.unpack_from(order+'HHI',raw,pos)
        if tag not in (256,257,33550,33922,34735):continue
        if kind not in (3,4,12) or count>1024:raise RuntimeError('Unexpected terrain georeferencing tags.')
        size,code={3:(2,'H'),4:(4,'I'),12:(8,'d')}[kind]
        start=pos+8 if size*count<=4 else struct.unpack_from(order+'I',raw,pos+8)[0]
        tags[tag]=struct.unpack_from(order+code*count,raw,start)
    if tags.get(256)!=(256,) or tags.get(257)!=(256,):
        raise RuntimeError('Terrain must be a full256x256 height grid, not a preview or partial download.')
    scale=tags.get(33550,());tie=tags.get(33922,());keys=tags.get(34735,())
    if len(scale)<2 or len(tie)<6 or len(keys)<4 or len(keys)!=4+4*keys[3]:
        raise RuntimeError('Terrain lacks usable GeoTIFF bounds/CRS; refusing unlocated heights.')
    geo={keys[i]:(keys[i+1],keys[i+2],keys[i+3]) for i in range(4,len(keys),4)}
    if expected_crs not in (4326,4283):raise RuntimeError('Unsupported terrain horizontal datum.')
    if geo.get(2048)!=(0,1,expected_crs) or geo.get(1024)!=(0,1,2) or geo.get(1025)!=(0,1,1):
        raise RuntimeError('Terrain must match the explicitly requested geographic CRS and pixel-area grid.')
    sx,sy=scale[:2]
    if not(math.isfinite(sx) and math.isfinite(sy) and sx>0 and sy>0):raise RuntimeError('Invalid terrain pixel spacing.')
    west=tie[3]-tie[0]*sx;north=tie[4]+tie[1]*sy
    actual=(west,north-256*sy,west+256*sx,north)
    if not all(math.isfinite(v) for v in actual):raise RuntimeError('Nonfinite terrain bounds.')
    for i,(got,expected) in enumerate(zip(actual,bounds)):
        if abs(got-expected)>max((sx if i%2==0 else sy)*.02,1e-8):
            raise RuntimeError('Terrain belongs to a different area or incomplete extent; refusing wrong-location heights.')
    try:a=read_tiff(path)
    except (ValueError,struct.error,IndexError) as exc:raise RuntimeError('Terrain TIFF has missing/truncated raster tiles; no complete height coverage. No replacement heights invented.') from exc
    return {'size':[256,256],'bounds_in_source_crs':list(actual),'bounds_wgs84':list(actual) if expected_crs==4326 else None,'crs':'EPSG:'+str(expected_crs),'height_encoding':'single-band uncompressed float32',
            'minimum_height_m':float(a.min()),'maximum_height_m':float(a.max()),'height_std_m':float(a.std()),
            'output_grid_spacing_degrees':[sx,sy],'valid_height_fraction':1.0,'sha256':hashlib.sha256(raw).hexdigest()}

def tb050_candidates(data):
    """Provider results only: no location table, pinned survey IDs or old assets."""
    import re
    if not isinstance(data,dict) or data.get('error'):raise RuntimeError('Terrain discovery returned an invalid/error response.')
    features=data.get('features')
    if features is None:features=data.get('catalogItems',{}).get('features')
    if not isinstance(features,list):raise RuntimeError('Terrain discovery did not return a catalog.')
    result=[]
    for feature in features:
        item=feature.get('attributes',{}) if isinstance(feature,dict) else {}
        if not isinstance(item,dict):continue
        item={str(k).lower():v for k,v in item.items()}
        if item.get('category',1)!=1 or item.get('is_public',1)==0:continue
        name=str(item.get('name') or item.get('title') or '')
        text=(name+' '+str(item.get('title',''))).lower().replace('_',' ').replace('-',' ')
        if re.search(r'\b(chm|dsm|canopy|bathymetry|bathymetric|hillshade|slope|aspect)\b',text):continue
        oid=item.get('objectid');spacing=num(item.get('res_value'),float('inf'))
        if not 0<spacing<float('inf'):spacing=num(item.get('lowps'),float('inf'))
        if isinstance(oid,bool) or not isinstance(oid,(int,float)) or not math.isfinite(oid) or oid<0 or int(oid)!=oid:continue
        if not name or not 0<spacing<=5:continue
        result.append({'id':int(oid),'name':name,'native_spacing_m':spacing,'year':num(item.get('year'),0)})
    return sorted(result,key=lambda row:(row['native_spacing_m'],-row['year'],row['id']))

def tb051_ga_terrain(cache,bounds,deadline,record):
    """Independent national 5m bare-earth dataset; discover current WCS from GA metadata.

    GDA94 is kept and labelled, not relabelled as WGS84. The geographic coordinates
    use an explicit null-offset approximation; metre-level horizontal uncertainty
    is reported. Not a survey-grade/time-dependent reference-frame conversion.
    """
    import xml.etree.ElementTree as ET
    ns={'gmd':'http://www.isotc211.org/2005/gmd','wcs':'http://www.opengis.net/wcs','gml':'http://www.opengis.net/gml'}
    def parse(path):
        try:return ET.fromstring(path.read_bytes())
        except ET.ParseError as exc:raise RuntimeError('GA metadata response is not valid XML; refusing webpage/error content.') from exc
    def get(url,params):
        remaining=deadline-time.monotonic()
        if remaining<1:raise RuntimeError('Terrain request scheduling budget exhausted.')
        return download(cache,url,params,timeout=min(25,max(1,int(remaining))),retries=0)
    catalog='https://ecat.ga.gov.au/geonetwork/srv/eng/csw'
    # Persistent NATIONAL DATASET metadata record, not a local survey or city ID.
    metadata=get(catalog,{'SERVICE':'CSW','REQUEST':'GetRecordById','VERSION':'2.0.2','ELEMENTSETNAME':'full','OUTPUTSCHEMA':'http://www.isotc211.org/2005/gmd','ID':'22be4b55-2465-4320-e053-10a3070a5236'})
    root=parse(metadata);urls=[]
    for element in root.findall('.//gmd:URL',ns):
        url=(element.text or '').strip();parsed=urllib.parse.urlsplit(url)
        if parsed.scheme=='https' and parsed.hostname=='services.ga.gov.au' and parsed.path.endswith('/WCSServer'):
            urls.append(urllib.parse.urlunsplit((parsed.scheme,parsed.netloc,parsed.path,'','')))
    if not urls:raise RuntimeError('GA national 5m metadata did not advertise a supported public WCS.')
    endpoint=urls[0]
    capabilities=get(endpoint,{'SERVICE':'WCS','VERSION':'1.0.0','REQUEST':'GetCapabilities'})
    root=parse(capabilities);offering=root.find('.//wcs:CoverageOfferingBrief',ns)
    if offering is None:raise RuntimeError('GA WCS returned no coverage.')
    coverage=offering.findtext('wcs:name',namespaces=ns)
    description=get(endpoint,{'SERVICE':'WCS','VERSION':'1.0.0','REQUEST':'DescribeCoverage','COVERAGE':coverage})
    root=parse(description)
    if root.findtext('.//wcs:nativeCRSs',namespaces=ns)!='EPSG:4283':raise RuntimeError('GA native CRS changed; refusing an assumed datum.')
    env=root.find('.//wcs:spatialDomain/gml:Envelope',ns)
    positions=env.findall('gml:pos',ns) if env is not None else []
    if len(positions)!=2:raise RuntimeError('GA coverage has no usable bounds.')
    west,south=map(float,positions[0].text.split());east,north=map(float,positions[1].text.split())
    w,s,e,n=bounds
    if not(west<=w<e<=east and south<=s<n<=north):raise RuntimeError('Requested area is outside GA coverage envelope.')
    path=get(endpoint,{'SERVICE':'WCS','VERSION':'1.0.0','REQUEST':'GetCoverage','COVERAGE':coverage,'CRS':'EPSG:4283','BBOX':','.join(map(str,bounds)),'WIDTH':256,'HEIGHT':256,'FORMAT':'GeoTIFF','INTERPOLATION':'bilinear'})
    validation=tb050_validate_dem(path,bounds,expected_crs=4283)
    warning='GA FALLBACK: 5m bare-earth LiDAR compilation (not 1m). Native GDA94 grid uses a null-offset approximation against WGS84 inputs; metre-level horizontal alignment uncertainty remains. Not survey-grade datum alignment. Service year is NOT local survey capture year.'
    report={'success':True,'service':endpoint,'source_label':'Geoscience Australia national LiDAR-derived 5m bare-earth DEM','source_id':coverage,'native_spacing_m':5,'source_year':None,'mixed_detail_fallback_used':False,'independent_provider_used':True,'validation':validation,'warnings':[warning],
            'source_crs':'EPSG:4283','input_crs':'EPSG:4326','coordinate_operation':'Explicit null-offset horizontal datum approximation, GDA94/WGS84; no GeoTIFF CRS relabelling',
            'catalog_record':'https://ecat.ga.gov.au/geonetwork/srv/eng/catalog.search#/metadata/22be4b55-2465-4320-e053-10a3070a5236',
            'attribution':'Commonwealth of Australia (Geoscience Australia), Digital Elevation Model of Australia derived from LiDAR 5 Metre Grid, CC BY 4.0; terrain resampled for this map.',
            'license_url':'https://creativecommons.org/licenses/by/4.0/',
            'quality_note':'Provider national 5m compilation; local capture year, vertical datum consistency and survey accuracy not independently certified. Full requested height grid is checked for valid heights; national envelope alone is not coverage proof.'}
    record('independent_provider_accepted',service=endpoint,validation=validation)
    tb049_status(warning)
    return path,report

def tb050_terrain(cache,lat,lon,bounds,allow_mixed=False):
    """Location-independent catalog -> identify -> second-provider routing.

    Only documented public Queensland services; all attempts use current input.
    A mixed-resolution statewide DTM is opt-in, never a hidden quality downgrade.
    """
    if len(bounds)!=4 or not all(math.isfinite(v) for v in (*bounds,lat,lon)):
        raise RuntimeError('Terrain centre/bounds must be finite.')
    w,s,e,n=bounds
    if not(-180<=w<lon<e<=180 and -90<s<lat<n<90):raise RuntimeError('Invalid terrain bounds or centre.')
    audit={'router_version':TB_VERSION,'centre_wgs84':[lat,lon],'requested_bounds_wgs84':list(bounds),
           'policy':'named <=5m native terrain; mixed statewide DTM '+('allowed' if allow_mixed else 'DISABLED'),
           'attempts':[],'warnings':[],'success':False}
    deadline=time.monotonic()+150;attempted=set();export_count=0
    transient_retry_used=False
    reportpath=Path(cache).parent/'LAST_TERRAIN_ATTEMPT.json'
    def record(stage,**details):
        audit['attempts'].append({'stage':stage,**details})
        reportpath.write_text(json.dumps(audit,indent=2),encoding='utf-8')
    def fetch(service,operation,params):
        nonlocal transient_retry_used
        while True:
            remaining=deadline-time.monotonic()
            if remaining<1:raise RuntimeError('Terrain request scheduling budget exhausted; stopped automatic attempts.')
            try:
                return download(cache,QLD+service+'/ImageServer/'+operation,params,timeout=min(18,max(1,int(remaining))),retries=0)
            except RuntimeError as exc:
                cause=exc.__cause__
                transient=isinstance(cause,urllib.error.HTTPError) and cause.code in (500,502,503,504)
                if transient_retry_used or not transient or deadline-time.monotonic()<4:raise
                transient_retry_used=True
                record('transient_retry',service=service,operation=operation,http_status=cause.code,backoff_seconds=2)
                tb049_status('Temporary terrain gateway/server error; retrying once after 2 seconds (one retry shared across all terrain routes)')
                time.sleep(2)
    def export(service,item=None):
        params={'f':'image','bbox':','.join(map(str,bounds)),'bboxSR':4326,'imageSR':4326,'size':'256,256',
                'format':'tiff','adjustAspectRatio':'false','pixelType':'F32','noData':-9999,
                'interpolation':'RSP_BilinearInterpolation','compressionQuality':100,
                'renderingRule':json.dumps({'rasterFunction':'None'})}
        if item is not None:params['mosaicRule']=json.dumps({'mosaicMethod':'esriMosaicLockRaster','lockRasterIds':[item['id']]})
        path=fetch(service,'exportImage',params);validation=tb050_validate_dem(path,bounds)
        label=item['name'] if item else 'Queensland QldDem statewide DTM mosaic; local survey/native detail unverified'
        if item is None:audit['warnings'].append('USER-ENABLED MIXED-DETAIL FALLBACK: native survey/date/detail unknown; underlying terrain may be30m or coarser. A256x256 output is NOT proof of high native detail.')
        audit.update({'success':True,'service':service,'source_label':label,'source_id':item['id'] if item else None,
                      'native_spacing_m':item['native_spacing_m'] if item else None,'source_year':item['year'] if item else None,
                      'mixed_detail_fallback_used':item is None,'validation':validation,
                      'quality_note':'Provider metadata/format checks, not survey/vertical-datum/seam accuracy certification.'})
        record('accepted',source=label)
        tb049_status('Terrain accepted: '+label)
        for warning in audit['warnings']:tb049_status('TERRAIN WARNING: '+warning)
        return path,audit
    geometry=json.dumps({'x':lon,'y':lat,'spatialReference':{'wkid':4326}})
    routes=[('Elevation/DEM_TimeSeries_AllUsers','query',{'f':'json','geometry':f'{lon},{lat}','geometryType':'esriGeometryPoint','inSR':4326,'spatialRel':'esriSpatialRelIntersects','where':'category=1','outFields':'*','returnGeometry':'false'}),
            ('Elevation/DEM_TimeSeries_AllUsers','identify',{'f':'json','geometry':geometry,'geometryType':'esriGeometryPoint','returnCatalogItems':'true','returnGeometry':'false'}),
            ('Elevation/QldDem','identify',{'f':'json','geometry':geometry,'geometryType':'esriGeometryPoint','returnCatalogItems':'true','returnGeometry':'false'})]
    for service,operation,params in routes:
        tb049_status('Discovering terrain for current coordinates: '+service+' / '+operation)
        try:
            data=json.loads(fetch(service,operation,params).read_bytes());items=tb050_candidates(data)
            record('discovery',service=service,operation=operation,usable_named_sources=len(items))
        except (RuntimeError,ValueError,OSError,struct.error) as exc:
            record('discovery_failed',service=service,operation=operation,error=str(exc)[:400]);continue
        for item in items:
            key=(service,item['id'])
            if key in attempted or export_count>=3:continue
            attempted.add(key);export_count+=1
            try:return export(service,item)
            except (RuntimeError,ValueError,OSError,struct.error) as exc:
                record('export_rejected',service=service,source=item['name'],error=str(exc)[:400])
    tb049_status('Queensland named terrain unavailable; trying independent Geoscience Australia national 5m bare-earth coverage')
    try:
        path,independent=tb051_ga_terrain(cache,bounds,deadline,record)
        audit.update(independent);record('accepted',source=audit['source_label'])
        return path,audit
    except (RuntimeError,ValueError,OSError,struct.error) as exc:
        record('independent_provider_failed',error=str(exc)[:500])
    if allow_mixed:
        tb049_status('Named high-detail sources unavailable; trying USER-ENABLED statewide mixed-detail DTM')
        try:return export('Elevation/QldDem')
        except (RuntimeError,ValueError,OSError,struct.error) as exc:record('mixed_fallback_failed',error=str(exc)[:400])
    record('all_routes_failed',mixed_fallback_disabled=not allow_mixed)
    raise RuntimeError('No valid terrain source could be acquired for these coordinates. All enabled routes failed or lacked acceptable coverage/detail. Nothing flattened or invented. See LAST_TERRAIN_ATTEMPT.json and LAST_DOWNLOAD.log in your output root.')

def tb053_tile_plan(xml_bytes,bounds,size=1600):
    import xml.etree.ElementTree as ET
    ns={'w':'http://www.opengis.net/wmts/1.0','o':'http://www.opengis.net/ows/1.1'}
    try:root=ET.fromstring(xml_bytes)
    except ET.ParseError as exc:raise RuntimeError('Imagery tile capabilities are not XML.') from exc
    layer=root.find('.//w:Layer',ns)
    if layer is None:raise RuntimeError('Imagery service advertises no tile layer.')
    resources=layer.findall('w:ResourceURL',ns)
    template=next((r.attrib.get('template','') for r in resources if r.attrib.get('resourceType')=='tile'),'')
    parsed=urllib.parse.urlsplit(template)
    if parsed.scheme!='https' or parsed.hostname!='spatial-img.information.qld.gov.au' or '/ImageServer/WMTS/tile/' not in parsed.path:
        raise RuntimeError('Imagery service did not advertise a supported HTTPS tile template.')
    style=layer.findtext('w:Style/o:Identifier',namespaces=ns)
    linked={n.findtext('w:TileMatrixSet',namespaces=ns) for n in layer.findall('w:TileMatrixSetLink',ns)}
    matrices=[]
    w,s,e,n=bounds
    if not(-180<=w<e<=180 and -85<s<n<85) or size!=1600:raise RuntimeError('Unsupported tile imagery bounds or output size.')
    def project(lon,lat):return 6378137*math.radians(lon),6378137*math.log(math.tan(math.pi/4+math.radians(lat)/2))
    xmin,ymin=project(w,s);xmax,ymax=project(e,n);target=min((xmax-xmin)/size,(ymax-ymin)/size)
    for group in root.findall('.//w:Contents/w:TileMatrixSet',ns):
        groupid=group.findtext('o:Identifier',namespaces=ns);crs=group.findtext('o:SupportedCRS',namespaces=ns) or ''
        if groupid not in linked or not crs.endswith(':3857'):continue
        for matrix in group.findall('w:TileMatrix',ns):
            spacing=float(matrix.findtext('w:ScaleDenominator',namespaces=ns))*.00028
            if not(0<spacing<=target):continue
            width=int(matrix.findtext('w:TileWidth',namespaces=ns));height=int(matrix.findtext('w:TileHeight',namespaces=ns))
            if (width,height)!=(256,256):continue
            ox,oy=map(float,matrix.findtext('w:TopLeftCorner',namespaces=ns).split())
            c0=math.floor((xmin-ox)/(256*spacing));c1=math.floor((xmax-ox)/(256*spacing))
            r0=math.floor((oy-ymax)/(256*spacing));r1=math.floor((oy-ymin)/(256*spacing))
            mw=int(matrix.findtext('w:MatrixWidth',namespaces=ns));mh=int(matrix.findtext('w:MatrixHeight',namespaces=ns))
            if not(0<=c0<=c1<mw and 0<=r0<=r1<mh):continue
            count=(c1-c0+1)*(r1-r0+1)
            if count>225:continue
            matrices.append({'matrix_set':groupid,'matrix':matrix.findtext('o:Identifier',namespaces=ns),'spacing_mercator_m':spacing,'origin':[ox,oy],'cols':[c0,c1],'rows':[r0,r1],'tile_count':count,'template':template,'style':style,'bounds_wgs84':list(bounds),'size':size})
    if not matrices:raise RuntimeError('No advertised tile grid meets requested image resolution and bounded tile count.')
    return max(matrices,key=lambda a:a['spacing_mercator_m'])

def tb053_tile_pixels(path):
    # Blender-native decoder: no Pillow installation needed on the user's PC.
    image=bpy.data.images.load(str(path),check_existing=False)
    try:
        # Preserve encoded RGB samples while mosaicking; the final PNG carries
        # sRGB metadata and enters the normal existing image-loading path once.
        image.colorspace_settings.name='Non-Color'
        width,height=tuple(image.size)
        if (width,height)!=(256,256):raise RuntimeError('Imagery tile has wrong dimensions.')
        channels=len(image.pixels)//(width*height)
        if channels not in (3,4):raise RuntimeError('Imagery tile has unsupported channels.')
        pixels=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(pixels)
        pixels=np.flipud(pixels.reshape(height,width,channels))
        if not np.isfinite(pixels).all():raise RuntimeError('Imagery tile has invalid pixels.')
        if channels==4 and not np.all(pixels[:,:,3]>.99):raise RuntimeError('Imagery tile is transparent/incomplete; no substitute pixels used.')
        return np.clip(pixels[:,:,:3],0,1).copy()
    finally:bpy.data.images.remove(image)

def tb053_write_png(path,rgb):
    import zlib
    if rgb.ndim!=3 or rgb.shape[2]!=3 or not np.isfinite(rgb).all():raise RuntimeError('Invalid assembled imagery.')
    a=np.rint(np.clip(rgb,0,1)*255).astype(np.uint8);height,width=a.shape[:2]
    def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    payload=b''.join(b'\0'+row.tobytes() for row in a)
    raw=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'sRGB',b'\0')+chunk(b'IDAT',zlib.compress(payload,6))+chunk(b'IEND',b'')
    path.write_bytes(raw)

def tb053_assemble_tiles(plan,tiles):
    c0,c1=plan['cols'];r0,r1=plan['rows'];spacing=plan['spacing_mercator_m'];ox,oy=plan['origin'];size=plan['size']
    mosaic=np.empty(((r1-r0+1)*256,(c1-c0+1)*256,3),np.float32)
    for row in range(r0,r1+1):
        for col in range(c0,c1+1):
            tile=tiles[(row,col)]
            if tile.shape!=(256,256,3) or not np.isfinite(tile).all():raise RuntimeError('Missing or invalid imagery tile; no empty infill.')
            mosaic[(row-r0)*256:(row-r0+1)*256,(col-c0)*256:(col-c0+1)*256]=tile
    w,s,e,n=plan['bounds_wgs84']
    lon=w+(np.arange(size)+.5)*(e-w)/size;lat=n-(np.arange(size)+.5)*(n-s)/size
    xs=(6378137*np.radians(lon)-ox)/spacing-c0*256-.5
    ys=(oy-6378137*np.log(np.tan(np.pi/4+np.radians(lat)/2)))/spacing-r0*256-.5
    if xs.min()<0 or ys.min()<0 or xs.max()>mosaic.shape[1]-1 or ys.max()>mosaic.shape[0]-1:
        raise RuntimeError('Imagery grid lacks full pixel-centre coverage; refusing edge extrapolation.')
    x0=np.floor(xs).astype(int);y0=np.floor(ys).astype(int);x1=np.minimum(x0+1,mosaic.shape[1]-1);y1=np.minimum(y0+1,mosaic.shape[0]-1)
    tx=(xs-x0)[None,:,None];ty=(ys-y0)[:,None,None]
    top=mosaic[y0[:,None],x0[None,:]]*(1-tx)+mosaic[y0[:,None],x1[None,:]]*tx
    bottom=mosaic[y1[:,None],x0[None,:]]*(1-tx)+mosaic[y1[:,None],x1[None,:]]*tx
    return top*(1-ty)+bottom*ty

def tb053_aerial_tiles(cache,bounds):
    from concurrent.futures import ThreadPoolExecutor,as_completed
    base=QLD+'Basemaps/LatestStateProgram_AllUsers/ImageServer/WMTS'
    routes=[(base,{'SERVICE':'WMTS','REQUEST':'GetCapabilities'}),(base+'/1.0.0/WMTSCapabilities.xml',None)]
    def cap_cached(route):
        url,params=route;encoded=urllib.parse.urlencode(params or {})
        return (Path(cache)/hashlib.sha256((url+('?'+encoded if encoded else '')).encode()).hexdigest()).is_file()
    routes.sort(key=lambda route:not cap_cached(route))
    errors=[]
    for url,params in routes:
        try:
            capabilities=download(cache,url,params,timeout=20,retries=1)
            plan=tb053_tile_plan(capabilities.read_bytes(),bounds);break
        except RuntimeError as exc:errors.append(str(exc))
    else:raise RuntimeError('Both advertised WMTS metadata addresses unavailable: '+'; '.join(errors))
    tb049_status('Using advertised imagery tile cache: '+str(plan['tile_count'])+' tiles, full1600x1600 output; same Queensland host, not an independent provider')
    deadline=time.monotonic()+120;paths={};blocked=set()
    def transient(exc):
        while exc is not None:
            if isinstance(exc,urllib.error.HTTPError):return exc.code in (429,500,502,503,504)
            if isinstance(exc,(TimeoutError,ConnectionError)):return True
            if isinstance(exc,urllib.error.URLError):
                reason=exc.reason
                return isinstance(reason,(TimeoutError,ConnectionError)) or getattr(reason,'errno',None) in (-3,11,54,60,104,110,10054,10060)
            exc=exc.__cause__
        return False
    def fetch(row,col):
        remaining=deadline-time.monotonic()
        if remaining<1:raise RuntimeError('Imagery tile scheduling budget exhausted.')
        url=plan['template'].format(Style=plan['style'],TileMatrixSet=plan['matrix_set'],TileMatrix=plan['matrix'],TileRow=row,TileCol=col)
        urls=[url]
        # ArcGIS REST tile indices are equivalent ONLY for the verified standard
        # Web-Mercator cache grid. Never assume an arbitrary WMTS grid matches.
        level=int(plan['matrix']) if str(plan['matrix']).isdigit() else -1
        ox,oy=plan['origin'];expected=2*math.pi*6378137/(256*2**level) if 0<=level<=24 else 0
        if expected and abs(plan['spacing_mercator_m']-expected)<expected*1e-7 and abs(ox+math.pi*6378137)<1e-4 and abs(oy-math.pi*6378137)<1e-4:
            urls.append(url.split('/WMTS/tile/')[0]+'/tile/'+str(level)+'/'+str(row)+'/'+str(col))
        # Use either completed cache entry first; a working alternate tile must
        # remain available offline even when its original WMTS URL failed.
        cached=[candidate for candidate in urls if (Path(cache)/hashlib.sha256(candidate.encode()).hexdigest()).is_file()]
        candidates=cached+[candidate for candidate in urls if candidate not in cached]
        last=None;retry_error=None
        for candidate in candidates:
            if candidate in blocked:continue
            remaining=deadline-time.monotonic()
            if remaining<1:raise RuntimeError('Imagery tile scheduling budget exhausted.')
            try:
                path=download(cache,candidate,timeout=min(12,max(1,int(remaining))),retries=0)
                head=path.read_bytes()[:8]
                if head[:3]!=b'\xff\xd8\xff' and head!=b'\x89PNG\r\n\x1a\n':raise RuntimeError('Tile response is not JPEG/PNG imagery; refusing error-page content.')
                return (row,col),path
            except RuntimeError as exc:
                last=exc
                if transient(exc):retry_error=exc
                else:blocked.add(candidate)
        raise RuntimeError('Imagery tile unavailable through bounded WMTS/REST routes: '+str(last)) from (retry_error or last)
    # Network only in workers. Blender image decoding stays on its main thread.
    c0,c1=plan['cols'];r0,r1=plan['rows']
    pending=[(row,col) for row in range(r0,r1+1) for col in range(c0,c1+1)]
    # One first pass, then ONE delayed retry of transiently missing tiles only.
    # This retains successful tiles and avoids hammering a flaky address while
    # the rest of the download queue is still active. Each URL has at most2 tries.
    for attempt in range(2):
        failed=[]
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures={pool.submit(fetch,row,col):(row,col) for row,col in pending}
            for future in as_completed(futures):
                try:
                    key,path=future.result();paths[key]=path
                except RuntimeError as exc:
                    if attempt or not transient(exc):raise
                    failed.append(futures[future])
        if not failed:break
        tb049_status(str(len(failed))+' imagery tiles had temporary gateway failures; pausing2s then retrying only those tiles once')
        time.sleep(2);pending=failed
    tiles={key:tb053_tile_pixels(path) for key,path in paths.items()}
    rgb=tb053_assemble_tiles(plan,tiles)
    key=hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest()
    output=Path(cache)/('aerial_wmts_'+key+'.png');tb053_write_png(output,rgb)
    audit={**plan,'route':'advertised WMTS cached tiles locally resampled to WGS84 grid','output_format':'PNG RGB','output_size':[1600,1600],'independent_host':False,'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'source':'Queensland LatestStateProgram_AllUsers tile mosaic; survey/date not individually locked'}
    (Path(cache).parent/'LAST_IMAGERY_SOURCE.json').write_text(json.dumps(audit,indent=2))
    return output,'Queensland LatestStateProgram advertised cached tiles, locally aligned to WGS84; capture date unverified'



#0.5.6 independent imagery discovery / bounded raster acquisition.
import re,zlib

def validate_bounds(bounds):
    if len(bounds) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in bounds):
        raise ValueError('Bounds must contain four finite numbers.')
    w, s, e, n = bounds
    if not (-180 <= w < e <= 180 and -85 < s < n < 85):
        raise ValueError('Invalid bounds; polar/dateline-crossing maps are not supported.')
    return tuple(bounds)

def covers_extent(source_bounds, requested):
    try:
        a, b, c, d = validate_bounds(source_bounds)
        w, s, e, n = validate_bounds(requested)
        return a <= w and b <= s and c >= e and d >= n
    except (ValueError, TypeError):
        return False

def secure_public_url(url, hosts):
    if not isinstance(url, str):
        raise ValueError('Source URL must be text.')
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ('http', 'https') or p.hostname not in hosts or p.username or p.password or p.port not in (None, 80, 443):
        raise ValueError('Unexpected public source host or URL.')
    # Legacy catalogue records advertise HTTP. Never disable TLS to use them.
    return urllib.parse.urlunsplit(('https', p.hostname, p.path, p.query, ''))

def read_live_json(url, allowed_hosts, timeout=18, max_bytes=2_000_000):
    url = secure_public_url(url, allowed_hosts)
    class SameHosts(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, target):
            checked = secure_public_url(urllib.parse.urljoin(req.full_url, target), allowed_hosts)
            return super().redirect_request(req, fp, code, msg, headers, checked)
    opener = urllib.request.build_opener(SameHosts())
    req = urllib.request.Request(url, headers={'User-Agent': 'TownBuilder source-discovery development', 'Accept': 'application/json', 'Cache-Control': 'no-cache'})
    with opener.open(req, timeout=timeout) as response:
        raw = response.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise RuntimeError('Catalogue response exceeds bounded discovery limit.')
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get('error'):
        raise RuntimeError('Catalogue returned malformed/error metadata.')
    return data

def oam_candidate(record, bounds, target_spacing_m):
    """Return a plan, never a claim that pixels are available/complete."""
    properties = record.get('properties')
    if not isinstance(properties, dict):
        raise ValueError('Missing imagery properties.')
    # The API envelope's CC-BY label is NOT an image licence: real records
    # override it with e.g. CC BY-NC. Require explicit accepted record rights.
    licence = properties.get('license')
    normalized = ''.join(c.lower() for c in licence if c.isalnum()) if isinstance(licence, str) else ''
    if normalized not in {'ccby40', 'creativecommonsattribution40', 'cc010', 'publicdomain'}:
        raise ValueError('Missing or unsupported per-image reuse licence.')
    if not covers_extent(record.get('bbox'), bounds):
        raise ValueError('Image extent does not contain the whole requested map.')
    spacing = properties.get('resolution_in_meters')
    # Do not interpret old gsd values in degrees as metres.
    if isinstance(spacing, bool) or not isinstance(spacing, (int, float)) or not math.isfinite(spacing) or not 0 < spacing <= target_spacing_m:
        raise ValueError('Native resolution is unknown or below requested detail.')
    if properties.get('colorinterp') != ['red', 'green', 'blue'] or properties.get('dtype') != 'uint8':
        raise ValueError('Not a verified natural-colour uint8 RGB source.')
    provider = record.get('provider')
    if not isinstance(provider, str) or not provider.strip():
        raise ValueError('Missing image attribution.')
    assets = {}
    for key in ('tilejson', 'wmts', 'tms'):
        value = properties.get(key)
        if value:
            assets[key] = secure_public_url(value, {'tiles.openaerialmap.org'})
    raw_url = properties.get('url')
    if isinstance(raw_url, str) and raw_url.startswith('s3://oin-hotosm/'):
        key = raw_url[len('s3://oin-hotosm/'):]
        if '..' not in key.split('/') and key.endswith('.tif'):
            uuid = record.get('uuid')
            if isinstance(uuid, str):
                p = urllib.parse.urlsplit(uuid)
                if p.scheme == 'https' and p.hostname in {'oin-hotosm-temp.s3.amazonaws.com','oin-hotosm-temp.s3.us-east-1.amazonaws.com'} and p.path.lstrip('/') == key and not p.query and not p.fragment and not p.username and not p.password and p.port in (None,443):
                    # The catalogue itself advertises this second public bucket.
                    # Use its standard endpoint; do not follow arbitrary redirects.
                    assets['geotiff'] = 'https://oin-hotosm-temp.s3.amazonaws.com/' + urllib.parse.quote(key, safe='/')
    if not assets:
        raise ValueError('No supported advertised public assets.')
    return {'provider': 'OpenAerialMap', 'record_id': record.get('_id'), 'title': record.get('title'),
            'attribution': provider, 'license': licence, 'capture_end': record.get('acquisition_end'),
            'native_spacing_m': spacing, 'source_bounds': record['bbox'], 'requested_bounds': list(bounds),
            'assets': assets, 'status': 'CANDIDATE_NOT_PIXEL_VERIFIED',
            'required_before_use': ['actual asset download', 'georeferencing/CRS validation',
                                    'complete requested pixel-grid coverage', 'no-data/mask checks',
                                    'supported projection/resampling', 'attribution retained']}

def discover_oam(bounds, reader=read_live_json, page_limit=3):
    bounds = validate_bounds(bounds)
    if not isinstance(page_limit, int) or not 1 <= page_limit <= 3:
        raise ValueError('Discovery is bounded to one through three pages.')
    w, s, e, n = bounds
    # Match the existing1600-pixel map output without silently lowering detail.
    spacing = min((e - w) * 111320 * math.cos(math.radians((s + n) / 2)), (n - s) * 111320) / 1600
    audit = {'provider': 'OpenAerialMap', 'requested_bounds': list(bounds), 'target_spacing_m': spacing,
             'online_requests': [], 'candidates': [], 'rejected': [], 'complete_catalogue_scan': False,
             'status': 'DISCOVERING', 'usable_pixels_verified': False}
    seen = set()
    try:
        for page in range(1, page_limit + 1):
            params = {'bbox': ','.join(map(str, bounds)), 'limit': 25, 'page': page}
            url = 'https://api.openaerialmap.org/meta?' + urllib.parse.urlencode(params)
            audit['online_requests'].append(url)
            data = reader(url, {'api.openaerialmap.org'})
            rows = data.get('results');meta = data.get('meta')
            if not isinstance(rows, list) or not isinstance(meta, dict) or isinstance(meta.get('found'), bool) or not isinstance(meta.get('found'), int) or meta['found'] < 0:
                raise RuntimeError('Invalid catalogue result structure/count.')
            total = meta['found']
            if total == 0 and rows:
                raise RuntimeError('Catalogue count conflicts with its records.')
            fresh = 0
            for record in rows:
                if not isinstance(record, dict) or not isinstance(record.get('_id'), str):
                    raise RuntimeError('Catalogue record has no stable identifier.')
                if record['_id'] in seen:
                    continue
                seen.add(record['_id']);fresh += 1
                try:
                    audit['candidates'].append(oam_candidate(record, bounds, spacing))
                except (ValueError, TypeError) as exc:
                    audit['rejected'].append({'record_id': record['_id'], 'reason': str(exc)})
            audit['reported_records'] = total
            if len(seen) >= total:
                audit['complete_catalogue_scan'] = True
                break
            if not fresh:
                raise RuntimeError('Catalogue pagination stopped advancing before all records were checked.')
        audit['checked_records'] = len(seen)
        if audit['candidates']:
            audit['status'] = 'CANDIDATES_REQUIRE_PIXEL_VERIFICATION'
        elif audit['complete_catalogue_scan']:
            audit['status'] = 'NO_ACCEPTED_COVERAGE'
        else:
            audit['status'] = 'DISCOVERY_LIMIT_REACHED_NOT_PROOF_OF_NO_COVERAGE'
    except Exception as exc:
        audit['status'] = 'DISCOVERY_FAILED'
        audit['error'] = str(exc)[:350]
    return audit

class OAMRangeReader:
    """Public TIFF byte ranges, bounded reads, stable ETag, no credentials."""
    def __init__(self,url,timeout_seconds=120):
        p=urllib.parse.urlsplit(url)
        if p.scheme!='https' or p.hostname!='oin-hotosm-temp.s3.amazonaws.com' or p.port not in (None,443) or p.username or p.password or p.query or p.fragment or not p.path.endswith('.tif'):
            raise RuntimeError('Unsupported public imagery storage URL.')
        self.url=url;self.deadline=time.monotonic()+timeout_seconds;self.blocks={};self.bytes_fetched=0;self.requests=0;self.etag=None;self.length=None
        self._fetch(0)
    def _fetch(self,block):
        if block in self.blocks:return self.blocks[block]
        remaining=self.deadline-time.monotonic()
        if remaining<1 or self.requests>=512 or self.bytes_fetched>=32*1024*1024:raise RuntimeError('Imagery byte-range acquisition budget exhausted.')
        start=block*65536;end=start+65535
        if self.length is not None:end=min(end,self.length-1)
        if end<start:raise RuntimeError('Range outside imagery file.')
        headers={'Range':f'bytes={start}-{end}','User-Agent':'TownBuilder public imagery reader','Accept-Encoding':'identity'}
        if self.etag:headers['If-Match']=self.etag
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):raise RuntimeError('Imagery range redirect refused; source URL requires revalidation.')
        self.requests+=1
        with urllib.request.build_opener(NoRedirect()).open(urllib.request.Request(self.url,headers=headers),timeout=min(15,max(1,remaining))) as response:
            if response.status!=206:raise RuntimeError('Source ignored bounded byte-range request.')
            match=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',response.headers.get('Content-Range',''))
            if not match:raise RuntimeError('Missing/invalid imagery Content-Range.')
            a,b,total=map(int,match.groups());etag=response.headers.get('ETag')
            if not 8<=total<=512*1024*1024 or a!=start or b!=min(end,total-1) or not etag or etag.startswith('W/'):
                raise RuntimeError('Unexpected imagery byte range/size/identity.')
            if self.length is not None and (total!=self.length or etag!=self.etag):raise RuntimeError('Source changed during image acquisition.')
            data=response.read(b-a+2)
            if len(data)!=b-a+1:raise RuntimeError('Truncated/excessive imagery range response.')
        self.length=total;self.etag=etag;self.bytes_fetched+=len(data);self.blocks[block]=data
        return data
    def __len__(self):return self.length
    def __getitem__(self,key):
        if not isinstance(key,slice) or key.step not in (None,1):raise RuntimeError('Only bounded contiguous imagery reads supported.')
        start=key.start or 0;stop=key.stop if key.stop is not None else self.length
        if start<0 or stop<start or stop>self.length or stop-start>8_000_000:raise RuntimeError('Invalid/oversize imagery read.')
        if start==stop:return b''
        first=start//65536;last=(stop-1)//65536
        result=b''.join(self._fetch(block) for block in range(first,last+1))
        return result[start-first*65536:stop-first*65536]

def oam_tiff(raw):
    if not 8 <= len(raw) <= 512*1024*1024 or raw[:4] not in (b'II*\0',b'MM\0*'):
        raise RuntimeError('Unsupported/oversize imagery TIFF (classic TIFF only).')
    endian='<' if raw[:2]==b'II' else '>'
    def unpack(fmt,offset):
        size=struct.calcsize(endian+fmt)
        if offset<0 or offset+size>len(raw):raise RuntimeError('Truncated TIFF structure.')
        return struct.unpack(endian+fmt,raw[offset:offset+size])
    types={1:('B',1),2:('B',1),3:('H',2),4:('I',4),7:('B',1),12:('d',8)}
    offset=unpack('I',4)[0];seen=set();frames=[]
    wanted={254,256,257,258,259,262,266,277,284,317,322,323,324,325,338,339,347,33550,33922,34264,34735,42113}
    while offset:
        if offset in seen or len(seen)>=24:raise RuntimeError('Invalid/excessive TIFF directory chain.')
        seen.add(offset);count=unpack('H',offset)[0]
        if count>256:raise RuntimeError('Excessive TIFF tag count.')
        tags={}
        for i in range(count):
            pos=offset+2+12*i;tag,kind,n,value=unpack('HHII',pos)
            if tag not in wanted:continue
            if tag in tags or kind not in types or n<1 or n>1_000_000:raise RuntimeError('Unsupported/duplicate TIFF tag '+str(tag)+', type '+str(kind)+'.')
            fmt,size=types[kind];p=pos+8 if n*size<=4 else value
            vals=unpack(str(n)+fmt,p)
            tags[tag]=bytes(vals) if kind in (1,2,7) else vals
        offset=unpack('I',offset+2+12*count)[0]
        frames.append(tags)
    if not frames:raise RuntimeError('No TIFF directories.')
    base=frames[0]
    keys=base.get(34735,())
    if len(keys)<4 or keys[:3]!=(1,1,0) or len(keys)!=4+4*keys[3]:raise RuntimeError('Missing/invalid GeoTIFF keys.')
    geo={}
    for i in range(4,len(keys),4):
        key,location,n,value=keys[i:i+4]
        if key in geo:raise RuntimeError('Duplicate GeoTIFF key.')
        if location==0 and n==1:geo[key]=value
    if geo.get(1024)!=1 or geo.get(1025)!=1 or geo.get(3072)!=3857 or geo.get(3076)!=9001:
        raise RuntimeError('Only explicit EPSG3857 metre, PixelIsArea imagery is supported.')
    scale=base.get(33550,());tie=base.get(33922,())
    if 34264 in base or len(scale)!=3 or len(tie)!=6 or not all(math.isfinite(v) for v in scale+tie) or scale[0]<=0 or scale[1]<=0 or tie[:3]!=(0.,0.,0.):
        raise RuntimeError('Unsupported/invalid imagery georeferencing.')
    width=base.get(256,(0,))[0];height=base.get(257,(0,))[0]
    if not 1<=width<=200_000 or not 1<=height<=200_000:raise RuntimeError('Invalid imagery dimensions.')
    return {'raw':raw,'frames':frames,'width':width,'height':height,'sx':scale[0],'sy':scale[1],'ox':tie[3],'oy':tie[4]}

def oam_tile(dataset,frame,index,decode_jpeg,mask=False):
    raw=dataset['raw'];tw=frame.get(322,(0,))[0];th=frame.get(323,(0,))[0]
    if tw not in (256,512) or th not in (256,512) or frame.get(284,(1,))!=(1,) or frame.get(266,(1,))!=(1,):
        raise RuntimeError('Unsupported imagery tile layout.')
    width=frame.get(256,(0,))[0];height=frame.get(257,(0,))[0]
    count=math.ceil(width/tw)*math.ceil(height/th)
    offsets=frame.get(324,());lengths=frame.get(325,())
    if len(offsets)!=count or len(lengths)!=count or not 0<=index<count:raise RuntimeError('Invalid tile directory.')
    off=offsets[index];length=lengths[index]
    if off<8 or not 0<length<=4_000_000 or off+length>len(raw):raise RuntimeError('Truncated/oversize tile payload.')
    payload=raw[off:off+length];compression=frame.get(259,(0,))[0]
    if mask:
        if frame.get(258)!=(1,) or frame.get(277)!=(1,) or frame.get(262)!=(4,) or compression not in (8,32946) or frame.get(317,(1,))!=(1,):
            raise RuntimeError('Unsupported validity mask encoding.')
        expected=((tw+7)//8)*th
    else:
        if frame.get(258)!=(8,8,8) or frame.get(277)!=(3,) or frame.get(339,(1,1,1))!=(1,1,1) or 338 in frame or 42113 in frame:
            raise RuntimeError('Unsupported RGB sample/nodata format.')
        if compression==7:
            if frame.get(262) not in ((2,),(6,)):raise RuntimeError('Unsupported JPEG photometric interpretation.')
            tables=frame.get(347,b'')
            if tables:
                if not tables.startswith(b'\xff\xd8') or not tables.endswith(b'\xff\xd9') or not payload.startswith(b'\xff\xd8'):
                    raise RuntimeError('Invalid TIFF JPEG tables/payload.')
                payload=tables[:-2]+payload[2:]
            rgb=decode_jpeg(payload)
            if not isinstance(rgb,np.ndarray) or rgb.dtype!=np.uint8 or rgb.shape!=(th,tw,3):raise RuntimeError('JPEG decoder returned invalid pixels.')
            return rgb
        if compression not in (8,32946) or frame.get(262)!=(2,) or frame.get(317,(1,)) not in ((1,),(2,)):
            raise RuntimeError('Unsupported imagery compression.')
        expected=tw*th*3
    inflater=zlib.decompressobj();decoded=inflater.decompress(payload,expected+1)
    if len(decoded)!=expected or not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:
        raise RuntimeError('Invalid/truncated/excessive tile expansion.')
    if mask:return np.unpackbits(np.frombuffer(decoded,np.uint8)).reshape(th,tw)>0
    rgb=np.frombuffer(decoded,np.uint8).reshape(th,tw,3).copy()
    if frame.get(317,(1,))==(2,):rgb=np.cumsum(rgb,axis=1,dtype=np.uint32).astype(np.uint8)
    return rgb

def oam_resample(raw,bounds,size,decode_jpeg):
    if size!=1600:raise RuntimeError('Imagery output must retain1600x1600 resolution.')
    w,s,e,n=bounds
    if not all(math.isfinite(v) for v in bounds) or not(-180<=w<e<=180 and -85<s<n<85):raise RuntimeError('Invalid imagery bounds.')
    ds=oam_tiff(raw)
    def project(lon,lat):return 6378137*math.radians(lon),6378137*math.log(math.tan(math.pi/4+math.radians(lat)/2))
    xmin,ymin=project(w,s);xmax,ymax=project(e,n)
    targetx=(xmax-xmin)/size;targety=(ymax-ymin)/size
    plans=[]
    for frame in ds['frames']:
        if frame.get(254,(0,))[0] not in (0,1) or frame.get(277)!=(3,):continue
        fw=frame.get(256,(0,))[0];fh=frame.get(257,(0,))[0]
        if not 1<=fw<=ds['width'] or not 1<=fh<=ds['height']:continue
        sx=ds['sx']*ds['width']/fw;sy=ds['sy']*ds['height']/fh
        if sx>targetx*(1+1e-8) or sy>targety*(1+1e-8):continue
        # A real matching internal mask is mandatory, even if bbox claims coverage.
        masks=[m for m in ds['frames'] if m.get(254,(0,))[0] in (4,5) and m.get(256)==(fw,) and m.get(257)==(fh,)]
        if len(masks)!=1:continue
        plans.append((max(sx,sy),frame,masks[0],sx,sy))
    if not plans:raise RuntimeError('No supported RGB/mask overview meets requested native detail; no upsampling fallback.')
    _,frame,mask,sx,sy=max(plans,key=lambda p:p[0]);fw=frame[256][0];fh=frame[257][0]
    if frame.get(322)!=mask.get(322) or frame.get(323)!=mask.get(323):raise RuntimeError('Image and mask tile grids differ.')
    lon=w+(np.arange(size)+.5)*(e-w)/size;lat=n-(np.arange(size)+.5)*(n-s)/size
    xs=(6378137*np.radians(lon)-ds['ox'])/sx-.5
    ys=(ds['oy']-6378137*np.log(np.tan(np.pi/4+np.radians(lat)/2)))/sy-.5
    # Full requested extent and all bilinear neighbours must be inside the raster.
    if xmin<ds['ox'] or xmax>ds['ox']+fw*sx or ymax>ds['oy'] or ymin<ds['oy']-fh*sy or xs.min()<0 or ys.min()<0 or xs.max()>fw-1 or ys.max()>fh-1:
        raise RuntimeError('Raster does not cover requested area/pixel neighbours; no extrapolation.')
    x0=np.floor(xs).astype(int);x1=np.minimum(x0+1,fw-1);y0=np.floor(ys).astype(int);y1=np.minimum(y0+1,fh-1)
    tw=frame[322][0];th=frame[323][0];c0=int(x0.min())//tw;c1=int(x1.max())//tw;r0=int(y0.min())//th;r1=int(y1.max())//th
    tile_count=(c1-c0+1)*(r1-r0+1)
    if tile_count>64:raise RuntimeError('Requested image exceeds bounded64-tile processing budget; no detail reduction.')
    rgb=np.empty(((r1-r0+1)*th,(c1-c0+1)*tw,3),np.uint8);valid=np.zeros(rgb.shape[:2],bool)
    for row in range(r0,r1+1):
        for col in range(c0,c1+1):
            index=row*math.ceil(fw/tw)+col;rr=(row-r0)*th;cc=(col-c0)*tw
            rgb[rr:rr+th,cc:cc+tw]=oam_tile(ds,frame,index,decode_jpeg)
            valid[rr:rr+th,cc:cc+tw]=oam_tile(ds,mask,index,decode_jpeg,mask=True)
    x0-=c0*tw;x1-=c0*tw;y0-=r0*th;y1-=r0*th
    for yy in (y0,y1):
        for xx in (x0,x1):
            if not valid[yy[:,None],xx[None,:]].all():raise RuntimeError('Source has no-data holes in requested sampling grid; refusing blank/filled imagery.')
    # Test every source validity cell overlapping the complete requested extent,
    # not just output samples: a small hole may sit between output pixels.
    ax=max(0,math.floor((xmin-ds['ox'])/sx)-c0*tw);bx=min(rgb.shape[1],math.ceil((xmax-ds['ox'])/sx)-c0*tw)
    ay=max(0,math.floor((ds['oy']-ymax)/sy)-r0*th);by=min(rgb.shape[0],math.ceil((ds['oy']-ymin)/sy)-r0*th)
    if ax>=bx or ay>=by or not valid[ay:by,ax:bx].all():raise RuntimeError('Source mask contains holes within requested extent; no infill used.')
    tx=(xs-np.floor(xs))[None,:,None];ty=(ys-np.floor(ys))[:,None,None]
    top=rgb[y0[:,None],x0[None,:]].astype(np.float32)*(1-tx)+rgb[y0[:,None],x1[None,:]].astype(np.float32)*tx
    bottom=rgb[y1[:,None],x0[None,:]].astype(np.float32)*(1-tx)+rgb[y1[:,None],x1[None,:]].astype(np.float32)*tx
    result=np.clip((top*(1-ty)+bottom*ty)/255,0,1).astype(np.float32)
    audit={'crs':'EPSG:3857','native_dimensions':[ds['width'],ds['height']],'selected_dimensions':[fw,fh],
           'selected_spacing_mercator_m':[sx,sy],'output_size':[size,size],'tile_count':tile_count,
           'complete_requested_extent_mask_checked':True,'bilinear_neighbour_masks_checked':True,'bounds_wgs84':list(bounds),
           'resampling':'bilinear to north-up WGS84 grid; source no coarser than requested projected pixel spacing'}
    return result,audit

def tb056_jpeg_decoder(cache,payload):
    if not payload.startswith(b'\xff\xd8') or len(payload)>4_000_000:raise RuntimeError('Invalid JPEG tile stream.')
    path=Path(cache)/('oam_tile_'+hashlib.sha256(payload).hexdigest()+'.jpg')
    if not path.is_file():path.write_bytes(payload)
    image=bpy.data.images.load(str(path),check_existing=False)
    try:
        image.colorspace_settings.name='Non-Color'
        width,height=tuple(image.size)
        if width not in (256,512) or height not in (256,512):raise RuntimeError('Unexpected JPEG tile dimensions.')
        channels=len(image.pixels)//(width*height)
        if channels not in (3,4):raise RuntimeError('Unsupported JPEG decoded channels.')
        pixels=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(pixels)
        pixels=np.flipud(pixels.reshape(height,width,channels))
        if not np.isfinite(pixels).all() or (channels==4 and not np.all(pixels[:,:,3]>.99)):raise RuntimeError('Invalid/transparent JPEG decoded pixels.')
        return np.rint(np.clip(pixels[:,:,:3],0,1)*255).astype(np.uint8)
    finally:bpy.data.images.remove(image)

def tb056_oam_aerial(cache,bounds):
    bounds=validate_bounds(bounds);cache=Path(cache);cache.mkdir(exist_ok=True)
    key=hashlib.sha256(json.dumps({'schema':'oam056-v1','bounds':list(bounds),'size':1600},sort_keys=True).encode()).hexdigest()
    index=cache/('oam_verified_'+key+'.json')
    errors=[]
    if index.is_file():
        try:
            if index.stat().st_size>100_000:raise RuntimeError('Oversize cached imagery manifest.')
            saved=json.loads(index.read_text());name=saved.get('output_file','')
            if not isinstance(name,str) or Path(name).name!=name or not name.startswith('oam_output_') or not name.endswith('.png'):raise RuntimeError('Invalid cached imagery path.')
            path=cache/name
            if saved.get('status')!='VERIFIED_AT_SELECTED_RASTER_DETAIL' or saved.get('bounds_wgs84')!=list(bounds) or saved.get('output_size')!=[1600,1600] or not 32<=path.stat().st_size<=16_000_000:
                raise RuntimeError('Cached imagery metadata/size mismatch.')
            raw=path.read_bytes()
            if raw[:8]!=b'\x89PNG\r\n\x1a\n' or hashlib.sha256(raw).hexdigest()!=saved.get('output_sha256'):raise RuntimeError('Cached imagery integrity mismatch.')
            (cache.parent/'LAST_IMAGERY_SOURCE.json').write_text(json.dumps({**saved,'completed_cache_reused':True},indent=2))
            tb049_status('Reusing completed, hash-verified OpenAerialMap image for these exact bounds')
            return path,saved['source_label']
        except (RuntimeError,ValueError,KeyError,OSError,TypeError) as exc:
            errors.append('Previous completed imagery cache rejected/preserved: '+str(exc)[:200])
    tb049_status('Discovering OpenAerialMap imagery online for this map extent; no predefined town/data file')
    discovery=discover_oam(bounds);discovery['cached_output_warnings']=errors
    attempt=cache.parent/'LAST_IMAGERY_ATTEMPT.json'
    attempt.write_text(json.dumps(discovery,indent=2))
    if not discovery['candidates']:
        raise RuntimeError('OpenAerialMap '+discovery['status']+'. See LAST_IMAGERY_ATTEMPT.json; no lower-detail/partial substitute used.')
    deadline=time.monotonic()+180
    for candidate in sorted(discovery['candidates'],key=lambda x:x['native_spacing_m'])[:2]:
        try:
            remaining=deadline-time.monotonic()
            if remaining<1:raise RuntimeError('Independent imagery processing budget exhausted.')
            url=candidate['assets'].get('geotiff')
            if not url:raise RuntimeError('No supported, advertised direct GeoTIFF route for this record.')
            tb049_status('Testing real OpenAerialMap GeoTIFF pixels: '+str(candidate['title']))
            reader=OAMRangeReader(url,timeout_seconds=min(120,remaining))
            rgb,raster=oam_resample(reader,bounds,1600,lambda payload:tb056_jpeg_decoder(cache,payload))
            path=cache/('oam_output_'+key+'_'+uuid4().hex[:8]+'.png')
            tb053_write_png(path,rgb)
            source_label='OpenAerialMap / '+candidate['attribution']+' / '+str(candidate['title'])+' / '+str(candidate['capture_end'])+' / '+candidate['license']
            audit={**raster,'status':'VERIFIED_AT_SELECTED_RASTER_DETAIL','source_label':source_label,
                   'record_id':candidate['record_id'],'license':candidate['license'],'attribution':candidate['attribution'],
                   'capture_end':candidate['capture_end'],'source_url':url,'source_etag':reader.etag,
                   'source_file_bytes':len(reader),'fetched_range_bytes':reader.bytes_fetched,'range_requests':reader.requests,
                   'output_file':path.name,'output_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                   'independent_host':True,'no_infill_or_lower_detail_substitute':True,
                   'mask_scope':'Entire requested extent at selected source overview detail, plus all bilinear neighbours. Not a survey or full-native-resolution mask guarantee.'}
            index.write_text(json.dumps(audit,indent=2))
            (cache.parent/'LAST_IMAGERY_SOURCE.json').write_text(json.dumps(audit,indent=2))
            discovery['status']='VERIFIED_AT_SELECTED_RASTER_DETAIL';discovery['usable_pixels_verified']=True
            discovery['selected_record']=candidate['record_id'];attempt.write_text(json.dumps(discovery,indent=2))
            return path,source_label
        except (RuntimeError,ValueError,OSError,KeyError,TypeError) as exc:
            errors.append(str(candidate['record_id'])+': '+str(exc)[:350])
    discovery['status']='NO_VERIFIED_PIXELS_FROM_BOUNDED_CANDIDATES';discovery['pixel_acquisition_errors']=errors
    attempt.write_text(json.dumps(discovery,indent=2))
    raise RuntimeError('OpenAerialMap candidates failed pixel verification. '+ '; '.join(errors)[-650:]+'. See LAST_IMAGERY_ATTEMPT.json.')

def tb056_aerial(cache,lat,lon,bounds):
    try:return qld_source(cache,'Basemaps/LatestStateProgram_AllUsers',lat,lon,bounds)
    except (RuntimeError,ValueError,OSError) as primary:
        tb049_status('Queensland imagery routes unavailable; trying independent, coordinate-driven OpenAerialMap discovery')
        try:return tb056_oam_aerial(cache,bounds)
        except (RuntimeError,ValueError,OSError) as alternate:
            raise RuntimeError('No verified aerial imagery for this map. Queensland: '+str(primary)[:220]+' Independent OpenAerialMap: '+str(alternate)[:550]+'. Existing downloads retained; no scene generated from incomplete sources.') from alternate

def tb056_imagery_report(cache,bounds,label):
    if not label.startswith('OpenAerialMap /'):
        return {'source_label':label,'bounds_wgs84':list(bounds),'status':'LEGACY_QUEENSLAND_ACQUISITION','warning':'Existing Queensland attribution/reuse conditions apply; no new date or native-detail validation claim.'}
    audit=json.loads((Path(cache).parent/'LAST_IMAGERY_SOURCE.json').read_text())
    if audit.get('source_label')!=label or audit.get('bounds_wgs84')!=list(bounds) or audit.get('status')!='VERIFIED_AT_SELECTED_RASTER_DETAIL':
        raise RuntimeError('Independent imagery provenance does not match the acquired map; refusing untracked source.')
    audit['license_url']='https://creativecommons.org/publicdomain/zero/1.0/' if ''.join(c.lower() for c in audit['license'] if c.isalnum()) in {'cc010','publicdomain'} else 'https://creativecommons.org/licenses/by/4.0/'
    audit['modifications']='Imagery cropped, bilinearly resampled to WGS84 and used as a reference for inferred map scenery/materials; not an unmodified survey.'
    return audit

def tb056_package_imagery(source_scene,root,track):
    encoded=source_scene.get('tb056_imagery_report')
    if not encoded:return ''
    audit=json.loads(encoded)
    if not isinstance(audit,dict) or not isinstance(audit.get('source_label'),str):raise RuntimeError('Invalid imagery attribution metadata.')
    text='IMAGERY SOURCE\n'+audit['source_label']+'\n'
    for key in ('attribution','license','license_url','source_url','capture_end','modifications','mask_scope','warning'):
        if audit.get(key):text+=key+': '+str(audit[key])+'\n'
    # data/ is already preserved by the metres-corrected ZIP builder, unlike
    # development-only files at the package root.
    (Path(root)/'IMAGERY_SOURCE.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    (Path(track)/'data'/'IMAGERY_SOURCE.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    (Path(track)/'data'/'IMAGERY_ATTRIBUTION.txt').write_text(text,encoding='utf-8')
    return '\n'+text

def qld_source(cache,service,lat,lon,bounds,dem=False):
    base=QLD+service+'/ImageServer/'
    if not dem:
        # Request the service's available mosaic directly. Do NOT force a potentially
        # unhealthy individual survey or require its catalog query to succeed first.
        # Same full bounds and1600x1600 grid as before, no resolution/area reduction.
        params={'f':'image','bbox':','.join(map(str,bounds)),'bboxSR':4326,'imageSR':4326,
                'format':'jpg','adjustAspectRatio':'false','size':'1600,1600'}
        tb049_status('Requesting full-area aerial imagery through Queensland default mosaic')
        try:
            path=download(cache,base+'exportImage',params)
            signature=path.read_bytes()[:3]
            if signature!=b'\xff\xd8\xff':raise RuntimeError('Queensland aerial imagery did not return a JPEG. No substitute image used.')
            return path,'Queensland LatestStateProgram default mosaic (survey/date not individually locked)'
        except RuntimeError as original:
            tb049_status('Full aerial export unavailable; trying advertised cached imagery tiles with local reprojection')
            try:return tb053_aerial_tiles(cache,bounds)
            except (RuntimeError,ValueError,OSError,KeyError) as alternate:
                raise RuntimeError('Aerial export AND tile route failed. Export: '+str(original)[:180]+' Tiles: '+str(alternate)[:220]) from alternate
    data=js(cache,base+'query',{'f':'json','geometry':f'{lon},{lat}','geometryType':'esriGeometryPoint',
        'inSR':4326,'spatialRel':'esriSpatialRelIntersects','where':'category=1','outFields':'*','returnGeometry':'false'})
    items=[f['attributes'] for f in data.get('features',[])]
    if not items:raise RuntimeError('No Queensland source at this location.')
    item=min(items,key=lambda a:(num(a.get('lowps'),1e9),-num(a.get('year'),0)))
    params={'f':'image','bbox':','.join(map(str,bounds)),'bboxSR':4326,'imageSR':4326,
        'size':'256,256' if dem else '1600,1600','format':'tiff' if dem else 'jpg',
        'adjustAspectRatio':'false','mosaicRule':json.dumps({'mosaicMethod':'esriMosaicLockRaster','lockRasterIds':[item['objectid']]})}
    if dem:params.update({'pixelType':'F32','noData':-9999,'interpolation':'RSP_BilinearInterpolation','compression':'LZ77','compressionQuality':100})
    # Float TIFF is requested uncompressed; the reader verifies the result.
    if dem:params.pop('compression',None)
    path=download(cache,base+'exportImage',params)
    return path,item.get('name',str(item['objectid']))

def quadkey(lon,lat):
    x=int((lon+180)/360*512);y=int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*512)
    return ''.join(str((1 if x&(1<<i) else 0)+(2 if y&(1<<i) else 0)) for i in range(8,-1,-1))

def tb055_ms_tile(cache,url,max_bytes=512*1024*1024):
    # Large Microsoft partitions must not use download()'s in-memory64MB path.
    # Keep that guard unchanged for every other source.
    from uuid import uuid4
    import zlib
    parsed=urllib.parse.urlsplit(url)
    if parsed.scheme!='https' or parsed.hostname!='bfppub.blob.core.windows.net' or not parsed.path.endswith('.csv.gz') or parsed.username or parsed.password:
        raise RuntimeError('Unexpected Microsoft building tile URL; refusing download.')
    if not isinstance(max_bytes,int) or not 1<=max_bytes<=512*1024*1024:
        raise ValueError('Microsoft tile cap must be between1 byte and512MiB.')
    cache=Path(cache);path=cache/hashlib.sha256(url.encode()).hexdigest()
    chunk_size=1024*1024;deadline=time.monotonic()+180
    label='Microsoft building footprints / '+parsed.path.rsplit('/',1)[-1]
    def validate(candidate):
        size=candidate.stat().st_size
        if not 0<size<=max_bytes:raise RuntimeError('Microsoft tile is empty or exceeds512MiB safety cap.')
        with candidate.open('rb') as stream:
            if stream.read(3)!=b'\x1f\x8b\x08':raise RuntimeError('Microsoft tile is not GZIP data; refusing error-page content.')
        # Check the complete GZIP stream/CRC before promoting a new download.
        # Both validation and transfer use fixed-size chunks, not read-all.
        expanded=0
        with gzip.open(candidate,'rb') as stream:
            while True:
                if time.monotonic()>deadline:raise RuntimeError('Microsoft tile validation time budget exceeded.')
                block=stream.read(chunk_size)
                if not block:break
                expanded+=len(block)
                if expanded>4*1024*1024*1024:raise RuntimeError('Microsoft tile exceeds4GiB expanded-data safety cap.')
        return size
    if path.is_file():
        try:
            size=validate(path);tb049_status(label+': using validated cached tile ('+str(size)+' bytes)');return path
        except (RuntimeError,OSError,EOFError,zlib.error) as exc:
            # Preserve suspect old files; refreshed good data gets a new cache
            # slot rather than overwriting or deleting the original.
            tb049_status(label+': old tile rejected, preserving it and refreshing: '+str(exc))
            slots=sorted(cache.glob(path.name+'.validated.*'))
            for slot in slots:
                try:validate(slot);tb049_status(label+': using validated recovery cache');return slot
                except (RuntimeError,OSError,EOFError,zlib.error):pass
            destination=cache/(path.name+'.validated.'+uuid4().hex[:12])
    else:destination=path
    for attempt in range(2):
        partial=cache/(path.name+'.'+uuid4().hex[:12]+'.part')
        try:
            tb049_status(label+': streaming to disk (attempt '+str(attempt+1)+'/2,512MiB cap)')
            req=urllib.request.Request(url,headers={**UA,'Accept-Encoding':'identity'})
            total=0;next_progress=16*1024*1024
            with urllib.request.urlopen(req,timeout=45) as response:
                header=response.headers.get('Content-Length');expected=int(header) if header is not None else None
                if expected is not None and not 0<expected<=max_bytes:raise RuntimeError('Microsoft tile advertised size exceeds the allowed cap or is empty.')
                with partial.open('xb') as stream:
                    while True:
                        if time.monotonic()>deadline:raise RuntimeError('Microsoft tile transfer time budget exceeded.')
                        block=response.read(min(chunk_size,max_bytes-total+1))
                        if not block:break
                        total+=len(block)
                        if total>max_bytes:raise RuntimeError('Microsoft tile exceeds512MiB safety cap.')
                        stream.write(block)
                        if total>=next_progress:
                            tb049_status(label+': streamed '+str(total//(1024*1024))+'MiB');next_progress+=16*1024*1024
            if expected is not None and total!=expected:raise RuntimeError('Microsoft tile transfer was incomplete (Content-Length mismatch).')
            validate(partial)
            partial.rename(destination)
            tb049_status(label+': received and validated '+str(total)+' bytes; extracting local footprints next')
            return destination
        except Exception as exc:
            if isinstance(exc,urllib.error.HTTPError):transient=exc.code in (429,500,502,503,504)
            else:
                reason=getattr(exc,'reason',exc)
                transient=isinstance(reason,(TimeoutError,ConnectionError)) or getattr(reason,'errno',None) in (-3,11,54,60,104,110,10054,10060)
            if attempt==0 and transient and time.monotonic()+2<deadline:
                tb049_status(label+': transient failure; retrying once. Any partial file is not treated as a cache hit.');time.sleep(2);continue
            raise RuntimeError(label+' failed: '+str(exc)[:220]+'. Completed caches and any partial file are retained.') from exc

def ms_footprints(cache,bounds):
    w,s,e,n=bounds; keys={quadkey(x,y) for x in (w,e) for y in (s,n)}
    rows=csv.DictReader(io.StringIO(download(cache,MS+'dataset-links.csv').read_text(encoding='utf-8-sig')))
    rows=[row for row in rows if row['QuadKey'].zfill(9) in keys]
    if {row['QuadKey'].zfill(9) for row in rows}!=keys:raise RuntimeError('Microsoft footprint tile coverage is incomplete.')
    kept=[]
    for row in rows:
        parsed=urllib.parse.urlsplit(row['Url'])
        url='https://bfppub.blob.core.windows.net/%24web'+parsed.path if parsed.hostname.endswith('.web.core.windows.net') else row['Url']
        path=tb055_ms_tile(cache,url)
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            for line in stream:
                f=json.loads(line);g=f.get('geometry',{})
                if g.get('type')!='Polygon' or len(g['coordinates'])!=1:continue
                ring=g['coordinates'][0]
                if not any(w<=p[0]<=e and s<=p[1]<=n for p in ring):continue
                kept.append(ring)
    return kept

def smooth(a,r):
    r=max(1,int(r));k=2*r+1;p=np.pad(a.astype(float),r,mode='edge')
    s=np.pad(p,((1,0),(1,0))).cumsum(0).cumsum(1)
    return (s[k:,k:]-s[:-k,k:]-s[k:,:-k]+s[:-k,:-k])/(k*k)

def morph(a,dilate=False):
    p=np.pad(a,1);out=np.zeros_like(a) if dilate else np.ones_like(a)
    for y in range(3):
        for x in range(3):
            v=p[y:y+a.shape[0],x:x+a.shape[1]]
            if dilate:out|=v
            else:out&=v
    return out

def canopy(rgb,metres):
    r,g,b=np.moveaxis(rgb,-1,0);light=.2126*r+.7152*g+.0722*b
    veg=(g>r*1.01)&(g>b*1.06)&(2*g-r-b>.02)
    radius=max(1,round(2.5/metres));texture=np.sqrt(np.maximum(0,smooth(light*light,radius)-smooth(light,radius)**2))
    mask=(smooth(veg,round(1/metres))>.60)&(smooth(light,round(1/metres))<.53)&(texture>.035)&(light>.12)
    mask=morph(morph(mask,True));mask=morph(morph(mask),True)
    dist=np.zeros(mask.shape);core=mask.copy()
    for depth in range(1,max(3,math.ceil(12/metres))+1):
        if not core.any():break
        dist[core]=depth*metres;core=morph(core)
    score=dist+np.minimum(texture,.2)*.1;radius=max(1,round(2/metres));p=np.pad(score,radius)
    maximum=np.zeros_like(score)
    for y in range(2*radius+1):
        for x in range(2*radius+1):maximum=np.maximum(maximum,p[y:y+len(score),x:x+score.shape[1]])
    return np.nonzero(mask&(dist>=max(2.4,metres))&(score>=maximum)),score,dist

def raster(polygons,shape,r):
    h,w=shape;mask=np.zeros(shape,bool)
    for poly in polygons:
        if len(poly)<3:continue
        p=np.asarray(poly,float)
        x0=max(0,int((p[:,0].min()+r)/(2*r)*w)-1);x1=min(w,int((p[:,0].max()+r)/(2*r)*w)+2)
        y0=max(0,int((p[:,1].min()+r)/(2*r)*h)-1);y1=min(h,int((p[:,1].max()+r)/(2*r)*h)+2)
        if x0>=x1 or y0>=y1:continue
        x=-r+(np.arange(x0,x1)+.5)*2*r/w;y=-r+(np.arange(y0,y1)+.5)*2*r/h
        xx,yy=np.meshgrid(x,y);hit=np.zeros(xx.shape,bool);a=p[-1]
        for b in p:
            if abs(b[1]-a[1])>1e-12:
                hit^=((a[1]>yy)!=(b[1]>yy))&(xx<(b[0]-a[0])*(yy-a[1])/(b[1]-a[1])+a[0])
            a=b
        mask[y0:y1,x0:x1]|=hit
    return mask

def surface_masks(rgb):
    c=np.clip(rgb,0,1);red,green,blue=np.moveaxis(c,-1,0)
    light=.2126*red+.7152*green+.0722*blue
    # Inferred broad land appearance, NOT surveyed semantic labels.
    vegetation=(green>red*1.015)&(green>blue*1.05)
    warm=np.clip((red-blue-.025)/.15,0,1)
    dirt=smooth(warm*(~vegetation),3)
    sealed=smooth((np.ptp(c,axis=2)<.055)&(light>.24)&(light<.63)&(~vegetation),2)
    sealed=np.clip((sealed-.35)*1.2,0,.8)
    return dirt.astype(np.float32),sealed.astype(np.float32)

def road_fit(points,width,rgb,r,maxshift=2.5,evidence=None):
    """Bounded lateral evidence fit; declines weak/ambiguous profiles."""
    h,w=rgb.shape[:2];p=np.asarray(points,float);values=[]
    if evidence is None:
        light=rgb.mean(2);chroma=np.ptp(rgb,axis=2)
        evidence=np.clip((.18-chroma)/.18,0,1)*np.clip((light-.08)/.12,0,1)*np.clip((.73-light)/.22,0,1)
    likelihood=evidence
    def sample(q):
        ix=np.clip(((q[...,0]+r)/(2*r)*w).astype(int),0,w-1)
        iy=np.clip(((q[...,1]+r)/(2*r)*h).astype(int),0,h-1)
        return likelihood[iy,ix]
    for a,b in zip(p,p[1:]):
        d=b-a;length=float(np.linalg.norm(d))
        if length<18:continue
        normal=np.array([-d[1],d[0]])/length
        samples=np.linspace(.15,.85,min(16,max(3,int(length/6))))
        centers=a[None,:]+samples[:,None]*d
        if np.max(np.abs(centers))>r-12:continue
        offsets=np.arange(-maxshift,maxshift+.01,.5);scores=[]
        inner=np.linspace(-width*.48,width*.48,13)
        outer=np.array([-width*.5-.6,width*.5+.6])
        for offset in offsets:
            q=centers[:,None,:]+(inner+offset)[None,:,None]*normal
            edge=centers[:,None,:]+(outer+offset)[None,:,None]*normal
            scores.append(float(sample(q).mean()-.4*sample(edge).mean()-.006*offset*offset))
        best=int(np.argmax(scores));zero=len(offsets)//2
        if scores[best]-scores[zero]>.045 and abs(offsets[best])<maxshift and scores[best]>.35:
            values.append((normal*offsets[best],length,scores[best]-scores[zero]))
    if len(values)>=2 or (len(values)==1 and values[0][1]>=35 and values[0][2]>.09):
        return np.median([v[0] for v in values],axis=0)
    return np.zeros(2)

def deck_profile(points,height):
    p=np.asarray(points,float);lengths=np.linalg.norm(np.diff(p,axis=0),axis=1)
    arc=np.r_[0,np.cumsum(lengths)];total=max(float(arc[-1]),1e-9)
    start,end=height(*p[0])+.05,height(*p[-1])+.05
    def sample(x,y):
        q=np.array([x,y]);best=(float('inf'),0.)
        for i,(a,b) in enumerate(zip(p,p[1:])):
            d=b-a;t=float(np.clip(np.dot(q-a,d)/max(np.dot(d,d),1e-12),0,1));dist=float(np.linalg.norm(q-a-t*d))
            if dist<best[0]:best=(dist,float(arc[i]+t*lengths[i]))
        return start+(end-start)*best[1]/total
    return sample

def paint_evidence(points,width,rgb,r):
    h,w=rgb.shape[:2];hits=0;total=0
    for a,b in zip(points,points[1:]):
        a=np.array(a);d=np.array(b)-a;length=np.linalg.norm(d)
        if length<12:continue
        direction=d/length;normal=np.array([-direction[1],direction[0]])
        centers=a+np.arange(4,length-4,1.5)[:,None]*direction
        if not len(centers):continue
        sample=centers[:,None,:]+np.linspace(-.8,.8,5)[None,:,None]*normal
        valid=(np.abs(sample[:,:,0])<r)&(np.abs(sample[:,:,1])<r)
        ix=np.clip(((sample[:,:,0]+r)/(2*r)*w).astype(int),0,w-1);iy=np.clip(((sample[:,:,1]+r)/(2*r)*h).astype(int),0,h-1)
        c=rgb[iy,ix];white=(c.mean(2)>.55)&(np.ptp(c,axis=2)<.13)&valid
        hits+=int(np.count_nonzero(np.any(white,axis=1)));total+=len(centers)
    return total>=10 and .06<hits/total<.7

def tb046_width(base,multiplier):
    if not math.isfinite(multiplier) or not 1<=multiplier<=1.2:raise ValueError('Road width multiplier must be 1.00 to 1.20.')
    return float(base)*multiplier

def tb046_project(point,points):
    """Nearest polyline station, distance, total length; deterministic local metres."""
    q=np.asarray(point,float);p=np.asarray(points,float);arc=0.;best=(float('inf'),0.)
    for a,b in zip(p,p[1:]):
        d=b-a;length=float(np.linalg.norm(d))
        if length<1e-8:continue
        t=float(np.clip(np.dot(q-a,d)/(length*length),0,1));distance=float(np.linalg.norm(q-a-t*d))
        if distance<best[0]:best=(distance,arc+t*length)
        arc+=length
    return best[1],best[0],arc

def tb046_bridge_plan(bridge,roadways,height,reach=35.,lift=.35):
    """Targeted deck tied to actual connected road alignments, no DEM excavation."""
    feature,points,width=bridge;p=np.asarray(points,float)
    if len(p)<2 or np.linalg.norm(p[-1]-p[0])<1:raise RuntimeError('Bridge alignment is too short.')
    approaches=[]
    for end in (0,-1):
        endpoint=feature['nodes'][end];origin=p[end];outward=origin-p[-1 if end==0 else 0]
        outward/=np.linalg.norm(outward);candidates=[]
        for f,path,w in roadways:
            if f['id']==feature['id'] or f.get('tags',{}).get('bridge') not in (None,'no'):continue
            ids=f['nodes']
            for i,node in enumerate(ids):
                if node!=endpoint:continue
                for branch in (path[i:],list(reversed(path[:i+1]))):
                    if len(branch)<2:continue
                    direction=np.asarray(branch[1])-origin;length=np.linalg.norm(direction)
                    if length<.01:continue
                    score=float(direction@outward/length)
                    if score<.35:continue
                    if f.get('tags',{}).get('name')==feature.get('tags',{}).get('name'):score+=1
                    candidates.append((score,branch,w,f['id']))
        if not candidates:raise RuntimeError('Target bridge has no safe connected approach; stopped instead of raising a disconnected slab.')
        _,path,w,wayid=max(candidates,key=lambda v:v[0]);trim=[tuple(origin)];distance=0.
        for a,b in zip(path,path[1:]):
            a=np.array(a);b=np.array(b);length=float(np.linalg.norm(b-a))
            if length<1e-8:continue
            if distance+length>=reach:
                trim.append(tuple(a+(b-a)*(reach-distance)/length));distance=reach;break
            trim.append(tuple(b));distance+=length
        if distance<8:raise RuntimeError('Bridge approach shorter than 8m; needs inspection.')
        values=np.asarray(trim);margin=w/2+.5
        approaches.append({'points':trim,'width':float(w),'length':distance,'way':wayid,
                           'bounds':[float(values[:,0].min()-margin),float(values[:,1].min()-margin),
                                     float(values[:,0].max()+margin),float(values[:,1].max()+margin)]})
    a=np.array(approaches[0]['points'][-1]);b=np.array(approaches[1]['points'][-1]);direction=b-a
    denominator=float(direction@direction)
    if denominator<1:raise RuntimeError('Bridge anchor separation invalid.')
    za=height(*a)+.05;zb=height(*b)+.05
    def bank_plane(q):return za+(zb-za)*float((np.asarray(q)-a)@direction)/denominator+lift
    across=np.array([-(p[-1]-p[0])[1],(p[-1]-p[0])[0]])
    across/=np.linalg.norm(across)
    start=max(bank_plane(p[0]),*(height(*(p[0]+across*width*t))+.05 for t in (-.5,0,.5)))
    finish=max(bank_plane(p[-1]),*(height(*(p[-1]+across*width*t))+.05 for t in (-.5,0,.5)))
    return {'id':feature['id'],'points':[tuple(v) for v in p],'start_z':start,'end_z':finish,
            'approaches':approaches,'width':float(width),'extra_lift_m':lift,
            'old_start_z':height(*p[0])+.05,'old_end_z':height(*p[-1])+.05}

def tb046_deck_z(plan,x,y):
    station,_,length=tb046_project((x,y),plan['points'])
    return plan['start_z']+(plan['end_z']-plan['start_z'])*station/max(length,1e-9)

def tb046_road_z(x,y,height,plans):
    base=height(x,y)+.05;result=base
    for plan in plans:
        for i,approach in enumerate(plan['approaches']):
            bounds=approach['bounds']
            if x<bounds[0] or y<bounds[1] or x>bounds[2] or y>bounds[3]:continue
            station,distance,total=tb046_project((x,y),approach['points'])
            if distance>approach['width']/2+.5 or station>=total:continue
            # C1 blend: full deck height/slope at bridge; original road at outer anchor.
            q=1-station/max(total,1e-9);weight=q*q*(3-2*q)
            # Extend the same deck grade along the approach, rather than a flat plateau.
            p=np.asarray(plan['points']);axis=p[-1]-p[0]
            t=float((np.array([x,y])-p[0])@axis/max(axis@axis,1e-9))
            target=plan['start_z']+(plan['end_z']-plan['start_z'])*t
            result=max(result,base+max(0,target-base)*weight)
    return result

def tb046_rgba_png(path,rgba):
    import zlib
    a=np.asarray(rgba,dtype=np.uint8)
    if a.ndim!=3 or a.shape[2]!=4:raise ValueError('Expected RGBA array.')
    h,w=a.shape[:2]
    def chunk(kind,payload):return struct.pack('>I',len(payload))+kind+payload+struct.pack('>I',zlib.crc32(kind+payload)&0xffffffff)
    scan=b''.join(b'\0'+row.tobytes() for row in a)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))+
                     chunk(b'IDAT',zlib.compress(scan))+chunk(b'IEND',b''))

def tb046_map_assets(folder,r,roadways):
    """North-up map in AC coordinates X,-BlenderY; no AI line dependency."""
    extent=float(r)*1.04;size=1024
    polys=[poly for f,points,width in roadways for poly in band(points,width,r)]
    mask=np.flipud(raster(polys,(size,size),extent))
    rgba=np.full((size,size,4),255,np.uint8);rgba[:,:,3]=mask.astype(np.uint8)*255
    tb046_rgba_png(folder/'map.png',rgba)
    scale=2*extent/size
    (folder/'map.ini').write_text(f'[PARAMETERS]\nWIDTH={size}\nHEIGHT={size}\nMARGIN=0\nSCALE_FACTOR={scale:.9f}\nX_OFFSET={extent:.6f}\nZ_OFFSET={extent:.6f}\nDRAWING_SIZE=10\n',encoding='utf-8')
    # Use polygon outlines clipped to the build boundary, not unbounded OSM ways.
    lines=[[[float(x),float(-y)] for x,y in poly+[poly[0]]] for poly in polys]
    data={'extent_m':extent,'lines':lines,'world_axes':'AC X,Z; north is negative Z','version':'0.4.6'}
    (folder/'MINIMAP.json').write_text(json.dumps(data,separators=(',',':')),encoding='utf-8')
    return {'native_map_pixels':size,'map_extent_m':extent,'outline_count':len(lines)}

def tb046_app_source():
    # AC embeds older Python: no f-strings, pathlib, numpy, third-party dependencies.
    return '''import ac, acsys, os, json, math
app = 0
map_data = None
zoom = 1.0
follow = False
warned = False
last_pos = None
heading = (0.0, -1.0)
def bigger(*args):
    global zoom
    zoom = min(16.0, zoom * 1.4)
def smaller(*args):
    global zoom
    zoom = max(1.0, zoom / 1.4)
def toggle(*args):
    global follow, zoom
    follow = not follow
    if follow and zoom < 2.0: zoom = 3.0
    if not follow: zoom = 1.0
def clip(x0,y0,x1,y1):
    dx,dy=x1-x0,y1-y0
    lo,hi=0.0,1.0
    for p,q in ((-dx,x0-10),(dx,330-x0),(-dy,y0-35),(dy,330-y0)):
        if abs(p)<1e-12:
            if q<0: return None
        else:
            t=q/p
            if p<0: lo=max(lo,t)
            else: hi=min(hi,t)
            if lo>hi: return None
    return (x0+lo*dx,y0+lo*dy,x0+hi*dx,y0+hi*dy)
def acMain(ac_version):
    global app, map_data
    app=ac.newApp('TownBuilderMap046')
    ac.setTitle(app,'TownBuilder Map 0.4.6')
    ac.setSize(app,340,375)
    ac.setBackgroundOpacity(app,0.65)
    try:
        name=ac.getTrackName(0)
        with open(os.path.join(os.path.dirname(__file__),'maps',name+'.json'),'r') as stream:
            map_data=json.load(stream)
    except Exception as exc: ac.log('TownBuilderMap046 map load: '+str(exc))
    for title,x,callback in (('+',10,bigger),('-',65,smaller),('Follow / Whole',120,toggle)):
        button=ac.addButton(app,title)
        ac.setPosition(button,x,340)
        ac.setSize(button,45 if x<120 else 150,25)
        ac.addOnClickedListener(button,callback)
    if map_data is None:
        label=ac.addLabel(app,'No TownBuilder map for this track')
        ac.setPosition(label,12,45)
    ac.addRenderCallback(app,on_render)
    return 'TownBuilderMap046'
def on_render(delta_t):
    global warned,last_pos,heading
    if map_data is None: return
    try:
        pos=ac.getCarState(0,acsys.CS.WorldPosition)
        x,z=float(pos[0]),float(pos[2])
        if last_pos is not None:
            dx,dz=x-last_pos[0],z-last_pos[1]
            length=math.sqrt(dx*dx+dz*dz)
            if length>0.01: heading=(dx/length,dz/length)
        last_pos=(x,z)
        cx,cz=(x,z) if follow else (0.0,0.0)
        factor=145.0*zoom/max(1.0,map_data['extent_m'])
        def project(a,b):return (170+(a-cx)*factor,182.5+(b-cz)*factor)
        ac.glColor4f(0.9,0.9,0.85,0.95)
        ac.glBegin(acsys.GL.Lines)
        for line in map_data['lines']:
            for a,b in zip(line,line[1:]):
                p=project(a[0],a[1]);q=project(b[0],b[1]);segment=clip(p[0],p[1],q[0],q[1])
                if segment is not None:
                    ac.glVertex2f(segment[0],segment[1]);ac.glVertex2f(segment[2],segment[3])
        ac.glEnd()
        px,py=project(x,z)
        if 18<px<322 and 43<py<322:
            dx,dz=heading
            ac.glColor4f(1.0,0.25,0.1,1.0)
            ac.glBegin(acsys.GL.Triangles)
            ac.glVertex2f(px+dx*7,py+dz*7)
            ac.glVertex2f(px-dx*4-dz*4,py-dz*4+dx*4)
            ac.glVertex2f(px-dx*4+dz*4,py-dz*4-dx*4)
            ac.glEnd()
    except Exception as exc:
        if not warned: ac.log('TownBuilderMap046 render: '+str(exc)); warned=True
'''

def tb048_slug(name):
    import re,unicodedata
    text=unicodedata.normalize('NFKD',str(name)).encode('ascii','ignore').decode().lower()
    slug=re.sub('[^a-z0-9]+','_',text).strip('_')[:40].rstrip('_') or 'location'
    reserved={'con','prn','aux','nul'}|{'com'+str(i) for i in range(1,10)}|{'lpt'+str(i) for i in range(1,10)}
    return 'project_'+slug if slug in reserved else slug

def tb049_coordinates(query):
    """Decimal lat,lon or Google-Maps-style DMS. Reject malformed coordinates locally."""
    import re
    text=query.strip().replace('−','-').replace('′',"'").replace('‘',"'").replace('’',"'").replace('″','"').replace('“','"').replace('”','"')
    # Copy/paste from chat often includes quotation marks around the ENTIRE
    # coordinate pair. Strip paired wrappers only, not DMS second/minute marks.
    while len(text)>=2 and text[0]==text[-1] and text[0] in ('"',"'",'`'):
        text=text[1:-1].strip()
    def checked(lat,lon):
        if not(math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180):
            raise RuntimeError('Latitude must be -90 to90 and longitude -180 to180, with finite numbers.')
        return lat,lon
    try:
        parts=text.split(',')
        if len(parts)==2:return checked(float(parts[0]),float(parts[1]))
    except ValueError:pass
    if not re.search(r'[0-9]',text):return None
    if '°' not in text:
        if re.fullmatch(r'[0-9+.,\s-]+',text):raise RuntimeError('Use decimal latitude,longitude, e.g. -27.55005556,151.94511111.')
        return None
    pattern=r'(\d{1,3})\s*°\s*(\d{1,2})\s*\x27\s*(\d{1,2}(?:\.\d+)?)\s*"?\s*([NSEW])'
    matches=list(re.finditer(pattern,text,re.I))
    remaining=re.sub(pattern,'',text,flags=re.I).strip(' ,;\t\r\n')
    if len(matches)!=2 or remaining:raise RuntimeError('DMS coordinates must be like 27°33\x2700.2"S 151°56\x2742.4"E.')
    values={}
    for match in matches:
        degrees,minutes,seconds,hemisphere=match.groups();degrees=float(degrees);minutes=float(minutes);seconds=float(seconds);hemisphere=hemisphere.upper()
        if minutes>=60 or seconds>=60:raise RuntimeError('Coordinate minutes and seconds must be less than60.')
        axis='lat' if hemisphere in ('N','S') else 'lon'
        if axis in values:raise RuntimeError('Coordinates need one N/S latitude and one E/W longitude.')
        values[axis]=(degrees+minutes/60+seconds/3600)*(-1 if hemisphere in ('S','W') else 1)
    return checked(values['lat'],values['lon'])

def tb048_location(cache,query,override=''):
    """Freeze a project identity at generation; never derive it from later UI edits."""
    query=query.strip()
    if not query:raise RuntimeError('Enter a Queensland location or latitude,longitude.')
    parsed=tb049_coordinates(query);numeric=parsed is not None
    if numeric:lat,lon=parsed
    else:
        hits=js(cache,'https://nominatim.openstreetmap.org/search',{'q':query,'format':'json','limit':1,'countrycodes':'au','addressdetails':1})
        if not hits:raise RuntimeError('Location not found; enter latitude,longitude and an optional project name.')
        hit=hits[0];lat,lon=float(hit['lat']),float(hit['lon'])
    if not(math.isfinite(lat) and math.isfinite(lon) and -60<lat<75 and -179<lon<179):
        raise RuntimeError('Coordinates outside supported range.')
    # Millimetre-scale canonical precision gives equivalent decimal and DMS
    # inputs the same source request instead of needlessly distinct URLs.
    lat,lon=round(lat,8),round(lon,8)
    name=override.strip();label=hit.get('display_name','') if not numeric else '';naming='user override' if name else 'place query'
    if not name and not numeric:name=query.split(',')[0].strip()
    if not name:
        try:
            hit=js(cache,'https://nominatim.openstreetmap.org/reverse',{'lat':lat,'lon':lon,'format':'json','zoom':14,'addressdetails':1})
            address=hit.get('address',{})
            name=next((str(address[k]) for k in ('city','town','village','suburb','hamlet','municipality') if address.get(k)),'')
            label=hit.get('display_name','');naming='reverse geocoder'
        except Exception:
            # Naming failure must not block numeric source generation or invent a town.
            name='';naming='coordinate fallback'
    if not name:name=f'Location {lat:.5f}, {lon:.5f}';naming='coordinate fallback'
    if len(name)>100:raise RuntimeError('Project name must be100 characters or shorter.')
    if any(ord(c)<32 for c in name):raise RuntimeError('Project name cannot contain control characters.')
    return {'name':name,'slug':tb048_slug(name),'latitude':lat,'longitude':lon,
            'input':query,'naming':naming,'geocoder_label':label,'version':TB_VERSION}

def tb048_project(report):
    project=report.get('project')
    if not isinstance(project,dict) or not isinstance(project.get('name'),str) or not project['name'].strip():
        raise RuntimeError('Missing project identity. Generate and package with the portable tool first.')
    if project.get('slug')!=tb048_slug(project['name']):raise RuntimeError('Invalid project slug; stopped.')
    return project

def tb048_pc_file():
    return Path(bpy.utils.user_resource('CONFIG',path='townbuilder',create=True))/'pc_settings.json'

def tb048_save_pc(scene):
    editor=scene.tb04.editor.strip().strip('"')
    if editor:
        path=Path(bpy.path.abspath(editor)).expanduser().resolve()
        if not path.is_file() or path.name.lower()!='kseditor.exe':raise RuntimeError('Choose the existing ksEditor.exe, or leave it blank for generation only.')
        editor=str(path)
    output=scene.tb048.cache.strip()
    if not output:raise RuntimeError('Choose your output folder.')
    output=str(Path(bpy.path.abspath(output)).expanduser().resolve())
    payload={'schema':1,'editor':editor,'output_folder':output}
    path=tb048_pc_file();temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(payload,indent=2),encoding='utf-8');temporary.replace(path)
    if json.loads(path.read_text(encoding='utf-8'))!=payload:raise RuntimeError('PC settings read-back failed.')
    scene.tb04.editor=editor;scene.tb048.cache=output
    return str(path)

def tb048_load_pc(scene):
    path=tb048_pc_file()
    if not path.is_file():return False
    payload=json.loads(path.read_text(encoding='utf-8'))
    if payload.get('schema')!=1 or not all(isinstance(payload.get(k),str) for k in ('editor','output_folder')):
        raise RuntimeError('Invalid saved PC settings; set paths and save again.')
    if not payload['output_folder'].strip():raise RuntimeError('Saved output folder is empty.')
    scene.tb04.editor=payload['editor'];scene.tb048.cache=payload['output_folder']
    return True

def build(context,settings):
    if context.mode!='OBJECT':raise RuntimeError('Switch to Object Mode.')
    root=Path(bpy.path.abspath(settings.cache)).expanduser().resolve();root.mkdir(parents=True,exist_ok=True)
    global _TB049_LOG
    _TB049_LOG=root/'LAST_DOWNLOAD.log'
    tb049_status('--- NEW '+TB_VERSION+' generation attempt; independent location-based source routing ---')
    cache=root/'sources';cache.mkdir(exist_ok=True)
    project=tb048_location(cache,settings.location,settings.project_name)
    lat,lon=project['latitude'],project['longitude']
    tb049_status('Project '+project['name']+'; centre '+str(lat)+','+str(lon))
    export_settings={key:getattr(context.scene.tb04,key) for key in ('editor','texture_size','heading')}
    if export_settings['editor'].strip():export_settings['editor']=str(Path(bpy.path.abspath(export_settings['editor'].strip().strip('"'))).expanduser().resolve())
    r=float(settings.radius)
    if not math.isfinite(r) or r<1:raise RuntimeError('Half extent must be finite and at least 1 metre.')
    factor=111320*math.cos(math.radians(lat));dy=r/111320;dx=r/factor
    bounds=(lon-dx,lat-dy,lon+dx,lat+dy);w,s,e,n=bounds
    def xy(p):return ((p[0]-lon)*factor,(p[1]-lat)*111320)
    notes=[]
    print('TownBuilder: acquiring DEM, aerial, OSM and building footprints. Cached sources are reused.',flush=True)
    # No source is a .blend file or an object from a previous generation.
    dempath,terrain_report=tb050_terrain(cache,lat,lon,bounds,getattr(settings,'allow_mixed_terrain',False))
    demname=terrain_report['source_label']
    raw=read_tiff(dempath);datum=math.floor(float(raw.min()));raw-=datum
    imagepath,imagename=tb056_aerial(cache,lat,lon,bounds)
    imagery_report=tb056_imagery_report(cache,bounds,imagename)
    tb049_status('Terrain and aerial imagery acquired; requesting roads and buildings next')
    query=f'[out:json][timeout:30];(way[highway]({s},{w},{n},{e});way[building]({s},{w},{n},{e});way[amenity=parking]({s},{w},{n},{e});way[leisure=pitch]({s},{w},{n},{e});way[landuse]({s},{w},{n},{e});way[leisure=park]({s},{w},{n},{e});way[natural]({s},{w},{n},{e}););out body;>;out skel qt;'
    tb049_status(f'OSM bbox (south,west,north,east): {s},{w},{n},{e}; half extent {r}m')
    tb049_status('OSM exact query: '+query)
    osm=tb054_osm(cache,query)
    nodes={v['id']:v for v in osm.get('elements',[]) if v['type']=='node'};ways=[]
    for f in osm.get('elements',[]):
        ids=f.get('nodes',[])
        if f['type']=='way' and len(ids)>1 and all(i in nodes for i in ids):
            ways.append((f,[xy((nodes[i]['lon'],nodes[i]['lat'])) for i in ids]))
    try:ms=ms_footprints(cache,bounds)
    except Exception as exc:
        raise RuntimeError('Building source unavailable; not silently substituting sparse OSM only. '+str(exc))
    if not ms:raise RuntimeError('No ML building footprints in this area; source coverage needs checking.')
    tb049_status('All geographic sources acquired; beginning geometry generation')
    notes.extend('TERRAIN WARNING: '+warning for warning in terrain_report.get('warnings',[]))
    # Resample pixel-centre DEM to a grid reaching the full build boundary.
    count=raw.shape[0];ticks=np.linspace(-r,r,count+1)
    src=-r+(np.arange(count)+.5)*2*r/count
    horizontal=np.array([np.interp(ticks,src,row) for row in raw])
    grid=np.array([np.interp(ticks,src,horizontal[:,i]) for i in range(len(ticks))]).T
    step=2*r/count
    def z(x,y):
        gx=float(np.clip((x+r)/step,0,count));gy=float(np.clip((y+r)/step,0,count))
        i,j=min(int(gx),count-1),min(int(gy),count-1);u,v=gx-i,gy-j
        a,b,c,d=grid[j,i],grid[j,i+1],grid[j+1,i],grid[j+1,i+1]
        return float(a*(1-u)+b*(u-v)+d*v if u>=v else a*(1-v)+d*u+c*(v-u))
    allowed={'motorway','trunk','primary','secondary','tertiary','unclassified','residential','living_street','primary_link','secondary_link','tertiary_link','service'}
    roadways=[];polys=[];spawn=[];uses={}
    for f,p in ways:
        t=f.get('tags',{})
        if t.get('highway') not in allowed or any(t.get(k) in ('no','private') for k in ('access','vehicle','motor_vehicle')):continue
        if t.get('tunnel') not in (None,'no'):continue
        width=tb046_width(max(2,min(30,num(t.get('width'),4 if t['highway']=='service' else 5.5 if t.get('junction')=='roundabout' else 7))),settings.road_width)
        q=band(p,width,r)
        if not q:continue
        if t.get('bridge') in (None,'no'):polys+=q
        roadways.append((f,p,width))
        for node in set(f['nodes']):uses[node]=uses.get(node,0)+1
        for a,b in zip(p,p[1:]):
            mid=tuple((a[i]+b[i])/2 for i in (0,1))
            if max(map(abs,mid))<r-15 and math.dist(a,b)>15:spawn.append((math.dist(a,b),mid,(b[0]-a[0],b[1]-a[1])))
    if not polys or not spawn:raise RuntimeError('No supported roads in requested area.')
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid4().hex[:6];out=root/project['slug']/('build_'+stamp);out.mkdir(parents=True,exist_ok=False)
    backup=out/'BEFORE.blend';result=bpy.ops.wm.save_as_mainfile(filepath=str(backup),copy=True)
    if 'FINISHED' not in result or not backup.is_file():raise RuntimeError('Automatic safety backup failed.')
    scene=bpy.data.scenes.new(project['name'][:24]+'_'+stamp);context.window.scene=scene
    scene.unit_settings.system='METRIC';scene.unit_settings.scale_length=1
    for key in ('location','project_name','radius','cache','markings','reference_photo','align_roads'):setattr(scene.tb048,key,getattr(settings,key))
    scene.tb048.cache=str(root)
    for key,value in export_settings.items():setattr(scene.tb04,key,value)
    scene.tb04.identifier=project['slug'];scene.tb04.display_name=project['name']
    scene['tb048_project']=json.dumps(project)
    scene['tb050_terrain_report']=json.dumps(terrain_report)
    scene['tb056_imagery_report']=json.dumps(imagery_report)
    scene.tb048.allow_mixed_terrain=bool(getattr(settings,'allow_mixed_terrain',False))
    (out/'PROJECT.json').write_text(json.dumps(project,indent=2),encoding='utf-8')
    scene['tb045_expected_width_m']=2*r
    for key in ('road_width','bridge_reach','bridge_lift','ground_gain','minimap'):setattr(scene.tb048,key,getattr(settings,key))
    col=bpy.data.collections.new('TOWNBUILDER_'+stamp);scene.collection.children.link(col)
    def material(name,colour):
        m=bpy.data.materials.new(name);m.diffuse_color=(*colour,1);m.use_nodes=True
        bs=next(v for v in m.node_tree.nodes if v.type=='BSDF_PRINCIPLED');bs.inputs['Base Color'].default_value=(*colour,1);bs.inputs['Roughness'].default_value=.9
        return m
    grass=material('TB_GROUND',(.06,.095,.025));asphalt=material('TB_ASPHALT',(.027,.029,.032));wall=material('TB_ASSUMED_WALL',(.36,.34,.29));white=material('TB_ESTIMATED_PAINT',(.55,.55,.50))
    def mesh(name,vertices,faces,mats):
        if not faces:raise RuntimeError('No faces for '+name)
        data=bpy.data.meshes.new(name);data.from_pydata(vertices,[],faces);data.update()
        for m in mats:data.materials.append(m)
        obj=bpy.data.objects.new(name,data);col.objects.link(obj)
        uv=data.uv_layers.new(name='UVMap')
        for loop in data.loops:
            p=data.vertices[loop.vertex_index].co;uv.data[loop.index].uv=((p.x+r)/(2*r),(p.y+r)/(2*r))
        return obj
    groundverts=[(float(x),float(y),float(grid[j,i])) for j,y in enumerate(ticks) for i,x in enumerate(ticks)]
    groundfaces=[]
    for j in range(count):
        for i in range(count):
            a=j*(count+1)+i;groundfaces.extend(((a,a+1,a+count+2),(a,a+count+2,a+count+1)))
    terrain=mesh('1GRASS',groundverts,groundfaces,[grass])
    # Cached imagery has no suffix; create an extension-bearing copy for Blender.
    jpg=out/('aerial_reference.png' if imagepath.read_bytes()[:8]==b'\x89PNG\r\n\x1a\n' else 'aerial_reference.jpg');jpg.write_bytes(imagepath.read_bytes())
    image=bpy.data.images.load(str(jpg),check_existing=False);image.pack()
    iw,ih=tuple(image.size);channels=len(image.pixels)//(iw*ih);pixels=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(pixels);rgb=pixels.reshape(ih,iw,channels)[:,:,:3]
    if iw!=1600 or ih!=1600 or not np.isfinite(rgb).all() or float(np.ptp(rgb))<.005:
        raise RuntimeError('Aerial imagery is wrong-sized or effectively blank. No invented substitute image used; stop and report LAST_DOWNLOAD.log.')
    # Classification consumes imagery, but the normal ground material does NOT display it.
    dirtmask,sealedmask=surface_masks(rgb)
    groundmasks=[];dirtpolys=[];hardpolys=[]
    for feature,points in ways:
        tags=feature.get('tags',{})
        if points[0]!=points[-1]:continue
        if tags.get('surface') in ('dirt','earth','sand','unpaved') or tags.get('natural') in ('sand','bare_rock'):dirtpolys.append(points[:-1])
        elif tags.get('surface') in ('asphalt','concrete','paved'):hardpolys.append(points[:-1])
        elif tags.get('landuse') in ('grass','meadow','recreation_ground','village_green','forest') or tags.get('natural') in ('wood','scrub','grassland') or tags.get('leisure') in ('park','pitch'):groundmasks.append(points[:-1])
    greenmask=raster(groundmasks,(ih,iw),r)
    dirtmask[greenmask]=0;sealedmask[greenmask]=0
    dirtmask[raster(dirtpolys,(ih,iw),r)]=1
    hardmask=raster(hardpolys,(ih,iw),r);sealedmask[hardmask]=1;dirtmask[hardmask]=0
    dirtknown=raster(dirtpolys,(ih,iw),r);sealedmask[dirtknown]=0
    # Keep vegetation/soil transitions distinct; generic grey imagery is weak evidence
    # for concrete. Explicit mapped surfaces override the uncertain image masks.
    dirtmask=np.clip((dirtmask-.08)/.78,0,1);sealedmask=np.clip((sealedmask-.25)/.65,0,1)
    dirtmask[greenmask]=0;sealedmask[greenmask]=0
    dirtmask[dirtknown]=1;sealedmask[dirtknown]=0
    sealedmask[hardmask]=1;dirtmask[hardmask]=0
    def mask_image(name,values):
        im=bpy.data.images.new(name,width=iw,height=ih,alpha=True);im.colorspace_settings.name='Non-Color'
        a=np.ones((ih,iw,4),np.float32);a[:,:,:3]=values[:,:,None];im.pixels.foreach_set(a.ravel());im.update();im.pack();return im
    mask_images=[mask_image('TB_DIRT_CLASSIFICATION',dirtmask),mask_image('TB_SEALED_CLASSIFICATION',sealedmask)]
    def procedural_ground(mat):
        tree=mat.node_tree;nodes=tree.nodes;links=tree.links;bs=next(v for v in nodes if v.type=='BSDF_PRINCIPLED')
        if settings.reference_photo:
            tex=nodes.new('ShaderNodeTexImage');tex.image=image;links.new(tex.outputs['Color'],bs.inputs['Base Color']);return
        coord=nodes.new('ShaderNodeTexCoord');noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=2.5;noise.inputs['Detail'].default_value=3
        links.new(coord.outputs['Object'],noise.inputs['Vector'])
        colors=[((.025,.060,.012),(.105,.155,.034)),((.075,.027,.009),(.22,.105,.035)),((.055,.056,.052),(.12,.12,.107))];outputs=[]
        for a,b in colors:
            ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=(*(v*settings.ground_gain for v in a),1);ramp.color_ramp.elements[1].color=(*(v*settings.ground_gain for v in b),1);links.new(noise.outputs['Fac'],ramp.inputs['Fac']);outputs.append(ramp.outputs['Color'])
        value=outputs[0]
        for output,im in zip(outputs[1:],mask_images):
            tex=nodes.new('ShaderNodeTexImage');tex.image=im;mix=nodes.new('ShaderNodeMixRGB');links.new(tex.outputs['Color'],mix.inputs[0]);links.new(value,mix.inputs[1]);links.new(output,mix.inputs[2]);value=mix.outputs[0]
        links.new(value,bs.inputs['Base Color']);bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.18;bump.inputs['Distance'].default_value=.035;links.new(noise.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],bs.inputs['Normal'])
    procedural_ground(grass)
    # Split physics surface names as well as blending visible materials.
    centers=np.array([np.mean([groundverts[i][:2] for i in face],axis=0) for face in groundfaces])
    cx=np.clip(((centers[:,0]+r)/(2*r)*iw).astype(int),0,iw-1);cy=np.clip(((centers[:,1]+r)/(2*r)*ih).astype(int),0,ih-1)
    classes=np.where(sealedmask[cy,cx]>.55,2,np.where(dirtmask[cy,cx]>.55,1,0))
    terrain.hide_set(True);terrain.hide_render=True;terrain.name='TB_REFERENCE_TERRAIN_NOT_EXPORTED'
    for k,name in enumerate(('1GRASS','1DIRT','1CONCRETE')):
        faces=[face for face,label in zip(groundfaces,classes) if label==k]
        if faces:mesh(name,groundverts,faces,[grass])
    aligned=0
    if settings.align_roads:
        light=rgb.mean(2);chroma=np.ptp(rgb,axis=2)
        evidence=np.clip((.18-chroma)/.18,0,1)*np.clip((light-.08)/.12,0,1)*np.clip((.73-light)/.22,0,1)
        shifts={}
        for feature,points,width in roadways:
            tags=feature.get('tags',{})
            if tags.get('bridge') not in (None,'no') or tags.get('junction')=='roundabout':continue
            shift=road_fit(points,width,rgb,r,evidence=evidence)
            if np.linalg.norm(shift)>.1:aligned+=1
            for nodeid in set(feature['nodes']):shifts.setdefault(nodeid,[]).append(shift)
        shared={key:np.mean(value,axis=0) for key,value in shifts.items()}
        roadways=[(feature,[(float(p[0]+shared.get(key,(0,0))[0]),float(p[1]+shared.get(key,(0,0))[1])) for key,p in zip(feature['nodes'],points)],width) for feature,points,width in roadways]
    polys=[poly for feature,points,width in roadways if feature.get('tags',{}).get('bridge') in (None,'no') for poly in band(points,width,r)]
    bridgeways=[(feature,points,width) for feature,points,width in roadways if feature.get('tags',{}).get('bridge') not in (None,'no')]
    target_bridge_ids=(253924790,253924791)
    bridgeplans=[tb046_bridge_plan(bridge,roadways,z,settings.bridge_reach,settings.bridge_lift)
                 for bridge in bridgeways if bridge[0]['id'] in target_bridge_ids]
    for plan in bridgeplans:
        notes.append('Bridge'+str(plan['id'])+' corrected from its own connected bank-road anchors; approach blend '+str(settings.bridge_reach)+'m; manual bank lift '+str(settings.bridge_lift)+'m. Not surveyed.')
    accepted_bridge_ids={plan['id'] for plan in bridgeplans}
    for feature,points in ways:
        if feature['id'] in target_bridge_ids and feature['id'] not in accepted_bridge_ids:
            raise RuntimeError('Target bridge'+str(feature['id'])+' was present but not accepted as a bridge; stopped.')
    def road_z(x,y):return tb046_road_z(x,y,z,bridgeplans)
    spawn=[]
    for feature,points,width in roadways:
        if feature.get('tags',{}).get('bridge') not in (None,'no'):continue
        for a,b in zip(points,points[1:]):
            midpoint=tuple((a[i]+b[i])/2 for i in (0,1))
            if max(map(abs,midpoint))<r-15 and math.dist(a,b)>15:spawn.append((math.dist(a,b),midpoint,(b[0]-a[0],b[1]-a[1])))
    if not spawn:raise RuntimeError('No safe provisional ground-road spawn candidate after fitting.')
    def colour_at(p):
        ix=int(np.clip((p[0]+r)/(2*r)*iw,0,iw-1));iy=int(np.clip((p[1]+r)/(2*r)*ih,0,ih-1))
        c=np.median(rgb[max(0,iy-2):iy+3,max(0,ix-2):ix+3].reshape(-1,3),axis=0)
        if image.colorspace_settings.name.lower()=='srgb':c=np.where(c<=.04045,c/12.92,((c+.055)/1.055)**2.4)
        return tuple(np.clip(c,.025,.65))
    def bbox(p):return (min(v[0] for v in p),min(v[1] for v in p),max(v[0] for v in p),max(v[1] for v in p))
    def touch(a,b):return not(a[2]<b[0] or a[0]>b[2] or a[3]<b[1] or a[1]>b[3])
    pb=[bbox(p) for p in polys]
    def onroad(p):return any(b[0]<=p[0]<=b[2] and b[1]<=p[1]<=b[3] and inside(p,q) for q,b in zip(polys,pb))
    # Each tile includes terrain triangle constraints so road height follows the same mesh.
    roadverts=[];roadfaces=[];weld={};seen=set()
    tile=150;nt=math.ceil(2*r/tile)
    for ty in range(nt):
        for tx in range(nt):
            x0,y0=-r+tx*tile,-r+ty*tile;x1,y1=min(r,x0+tile),min(r,y0+tile)
            selected=[p for p,b in zip(polys,pb) if touch(b,(x0,y0,x1,y1))]
            if not selected:continue
            coords=[];edges=set();ids={}
            def add(p):
                k=tuple(round(float(v),5) for v in p)
                if k not in ids:ids[k]=len(coords);coords.append(Vector(k))
                return ids[k]
            def constrain(p,dense=False):
                loop=[]
                for a,b in zip(p,p[1:]+p[:1]):
                    steps=max(1,math.ceil(math.dist(a,b)/2)) if dense else 1
                    for k in range(steps):loop.append(add(tuple(a[d]+(b[d]-a[d])*k/steps for d in (0,1))))
                edges.update(tuple(sorted((a,b))) for a,b in zip(loop,loop[1:]+loop[:1]) if a!=b)
            # Reuse square clipper in tile-centred coordinates.
            def tileclip(p):
                q=p
                for axis,bound,sign in ((0,x0,1),(0,x1,-1),(1,y0,1),(1,y1,-1)):
                    if not q:return []
                    outp=[];a=q[-1];ina=sign*(a[axis]-bound)>=0
                    for b in q:
                        inb=sign*(b[axis]-bound)>=0
                        if ina!=inb:
                            t=(bound-a[axis])/(b[axis]-a[axis]);outp.append(tuple(a[d]+t*(b[d]-a[d]) for d in (0,1)))
                        if inb:outp.append(tuple(b))
                        a,ina=b,inb
                    q=outp
                return q if len(q)>=3 else []
            constrain([(x0,y0),(x1,y0),(x1,y1),(x0,y1)],True)
            for p in selected:
                q=tileclip(p)
                if q:constrain(q,True)
            ix0,ix1=max(0,int((x0+r)/step)-1),min(count,math.ceil((x1+r)/step)+1)
            iy0,iy1=max(0,int((y0+r)/step)-1),min(count,math.ceil((y1+r)/step)+1)
            boxes=[bbox(p) for p in selected]
            for j in range(iy0,iy1):
                for i in range(ix0,ix1):
                    a,b,c,d=(ticks[i],ticks[j]),(ticks[i+1],ticks[j]),(ticks[i+1],ticks[j+1]),(ticks[i],ticks[j+1])
                    if not any(touch((a[0],a[1],c[0],c[1]),box) for box in boxes):continue
                    for tri in ([a,b,c],[a,c,d]):
                        q=tileclip(tri)
                        if q:constrain(q)
            vv,_,ff,_,_,_=delaunay_2d_cdt(coords,list(edges),[],0,.00001)
            for f in ff:
                center=tuple(sum(vv[i][d] for i in f)/len(f) for d in (0,1))
                if not onroad(center):continue
                indices=[]
                for i in f:
                    p=vv[i];key=(round(p.x,5),round(p.y,5))
                    if key not in weld:weld[key]=len(roadverts);roadverts.append((p.x,p.y,road_z(p.x,p.y)))
                    indices.append(weld[key])
                if len(set(indices))!=3:continue
                a,b,c=[roadverts[i] for i in indices];area=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
                key=tuple(sorted(indices))
                if abs(area)>1e-8 and key not in seen:roadfaces.append(tuple(indices if area>0 else indices[::-1]));seen.add(key)
    roads=mesh('1ROAD',roadverts,roadfaces,[asphalt])
    # Fill the sides of the raised approaches instead of leaving floating road edges.
    fillmat=material('TB_BRIDGE_BANK_SOIL',(.10,.043,.014))
    for plan in bridgeplans:
        for sideindex,approach in enumerate(plan['approaches']):
            vertices=[];faces=[];path=approach['points'];half=approach['width']/2
            for a,b in zip(path,path[1:]):
                a=np.array(a);b=np.array(b);delta=b-a;length=float(np.linalg.norm(delta))
                if length<.01:continue
                normal=np.array([-delta[1],delta[0]])/length
                steps=max(1,math.ceil(length))
                for side in (-1,1):
                    previous=None
                    for stepindex in range(steps+1):
                        centre=a+delta*stepindex/steps;inner=centre+normal*half*side;outer=centre+normal*(half+2.5)*side
                        index=len(vertices)
                        vertices.extend([(*inner,road_z(*inner)-.012),(*outer,z(*outer)+.015)])
                        if previous is not None:
                            face=(previous,index,index+1,previous+1)
                            aa,bb,cc=[vertices[i] for i in face[:3]]
                            if (bb[0]-aa[0])*(cc[1]-aa[1])-(bb[1]-aa[1])*(cc[0]-aa[0])<0:face=face[::-1]
                            faces.append(face)
                        previous=index
            if faces:mesh('1DIRT_BRIDGE_APPROACH_FILL_'+str(plan['id'])+'_'+str(sideindex),vertices,faces,[fillmat])
    # Bridges use an endpoint-supported deck, never a road draped into the creek.
    # Heights/dimensions are estimates from DEM and OSM, not structural measurements.
    bridgeobjects=[];bridgeprofiles={};bridgecount=0
    for feature,points,width in bridgeways:
        if math.dist(points[0],points[-1])<1:notes.append('Closed bridge alignment skipped: '+str(feature['id']));continue
        plan=next((plan for plan in bridgeplans if plan['id']==feature['id']),None)
        profile=(lambda x,y,plan=plan:tb046_deck_z(plan,x,y)) if plan else deck_profile(points,z)
        bridgeprofiles[feature['id']]=profile
        vertices=[];faces=[]
        for a,b in zip(points,points[1:]):
            a=np.array(a);b=np.array(b);d=b-a;length=np.linalg.norm(d)
            if length<.01:continue
            normal=np.array([-d[1],d[0]])/length*width/2
            for i in range(max(1,math.ceil(length/1.5))):
                steps=max(1,math.ceil(length/1.5));u=a+d*i/steps;v=a+d*(i+1)/steps
                poly=cut([u+normal,u-normal,v-normal,v+normal],r)
                if len(poly)<3:continue
                offset=len(vertices);vertices.extend((*p,profile(*p)) for p in poly);vertices.extend((*p,profile(*p)-.45) for p in poly);size=len(poly)
                faces.extend(tuple(offset+i for i in (0,j,j+1)) for j in range(1,size-1))
                faces.extend((offset+i,offset+(i+1)%size,offset+(i+1)%size+size,offset+i+size) for i in range(size))
                faces.extend(tuple(offset+size+i for i in (0,j+1,j)) for j in range(1,size-1))
        if faces:
            obj=mesh('1ROAD_BRIDGE_'+str(feature['id']),vertices,faces,[asphalt]);obj['basis']=('OSM bridge; connected-bank grade with blended approaches' if plan else 'OSM bridge; DEM endpoint deck')+'; assumed slab thickness0.45m. Not surveyed/tested.';bridgeobjects.append(obj);bridgecount+=1
    def roadheight(feature,x,y):
        profile=bridgeprofiles.get(feature['id'])
        return profile(x,y) if profile else road_z(x,y)
    hardstand=material('TB_PAVED_PATH',(.11,.108,.09));courtmat=material('TB_GENERIC_COURT',(.055,.12,.08))
    # Recorded paved paths and mapped court/parking footprints.
    extras=0
    for feature,points in ways:
        tags=feature.get('tags',{});parts=[]
        if tags.get('highway') in ('footway','path','cycleway') and tags.get('surface') in ('paved','asphalt','concrete') and tags.get('bridge') in (None,'no') and tags.get('tunnel') in (None,'no'):
            parts=band(points,max(.5,min(5,num(tags.get('width'),1.5))),r)
        elif points[0]==points[-1] and (tags.get('amenity')=='parking' and tags.get('surface') in ('paved','asphalt','concrete','gravel') or tags.get('sport')=='tennis'):
            part=cut(points[:-1],r)
            if part:parts=[part]
        if not parts:continue
        vertices=[];faces=[]
        for part in parts:
            vectors=[Vector((*p,0)) for p in part]
            for triangle in tessellate_polygon([vectors]):
                indices=[int(v) if isinstance(v,(int,np.integer)) else min(range(len(vectors)),key=lambda i:(vectors[i]-v).length_squared) for v in triangle]
                tri=np.array([part[i] for i in indices]);stack=[tri]
                while stack:
                    tri=stack.pop();lengths=[np.linalg.norm(tri[(i+1)%3]-tri[i]) for i in range(3)];i=int(np.argmax(lengths))
                    if lengths[i]>2:
                        a,b,c=tri[i],tri[(i+1)%3],tri[(i+2)%3];mid=(a+b)/2;stack.extend((np.array([a,mid,c]),np.array([mid,b,c])));continue
                    if onroad(tri.mean(0)):continue
                    offset=len(vertices);vertices.extend((float(p[0]),float(p[1]),z(*p)+.035) for p in tri);faces.append((offset,offset+1,offset+2))
        if faces:
            mesh('MAPPED_SURFACE_'+str(feature['id']),vertices,faces,[courtmat if tags.get('sport')=='tennis' else hardstand]);extras+=1
    building_polys=[];buildings=[];roofmats={};skips=0
    candidates=[]
    for f,p in ways:
        t=f.get('tags',{})
        if t.get('building') not in (None,'no') and p[0]==p[-1]:candidates.append((p[:-1],num(t.get('height'),num(t.get('building:levels'),1)*3),'OSM'))
    candidates += [([xy(p) for p in ring[:-1]],3.,'Microsoft ML') for ring in ms if len(ring)>3]
    for points,height,source in candidates:
        p=cut(points,r)
        if not p:continue
        box=bbox(p)
        duplicate=False
        for old in building_polys:
            b=bbox(old);over=max(0,min(box[2],b[2])-max(box[0],b[0]))*max(0,min(box[3],b[3])-max(box[1],b[1]))
            minimum=min((box[2]-box[0])*(box[3]-box[1]),(b[2]-b[0])*(b[3]-b[1]))
            if minimum>0 and over/minimum>.35:duplicate=True;break
        if duplicate:skips+=1;continue
        size=len(p);low=min(z(*v) for v in p)-.2;top=max(z(*v) for v in p)+max(2,min(100,height))
        vertices=[(*v,low) for v in p]+[(*v,top) for v in p]
        faces=[(i,(i+1)%size,(i+1)%size+size,i+size) for i in range(size)]
        roofstart=len(faces)
        # Generic hip roofs only on near-rectangular four-corner footprints.
        edges2=[np.array(p[(i+1)%size])-p[i] for i in range(size)]
        rectangular=size==4 and all(abs(np.dot(edges2[i],edges2[(i+1)%4]))/max(1e-9,np.linalg.norm(edges2[i])*np.linalg.norm(edges2[(i+1)%4]))<.12 for i in range(4))
        if rectangular:
            if np.linalg.norm(edges2[0])<np.linalg.norm(edges2[1]):p=p[1:]+p[:1];vertices=[(*v,low) for v in p]+[(*v,top) for v in p]
            a=(np.array(p[0])+p[3])/2;b=(np.array(p[1])+p[2])/2;axis=b-a;length=np.linalg.norm(axis);axis/=max(length,1e-9)
            inset=min(np.linalg.norm(np.array(p[3])-p[0])/2,length/2);a+=axis*inset;b-=axis*inset
            if np.linalg.norm(b-a)<.5:
                center=np.mean(p,axis=0);vertices.append((*center,top+1.2))
                faces.extend((4+i,4+(i+1)%4,8) for i in range(4))
            else:
                vertices.extend([(*a,top+1.2),(*b,top+1.2)])
                faces.extend([(4,5,9,8),(5,6,9),(6,7,8,9),(7,4,8)])
        else:
            vectors=[Vector((v[0],v[1],top)) for v in p]
            for tri in tessellate_polygon([vectors]):
                ids=[int(v) if isinstance(v,(int,np.integer)) else min(range(size),key=lambda i:(vectors[i]-v).length_squared) for v in tri]
                faces.append(tuple(i+size for i in ids))
        colour=colour_at(np.mean(p,axis=0));key=tuple(round(v*16)/16 for v in colour)
        if key not in roofmats:roofmats[key]=material('TB_AERIAL_ROOF',key)
        obj=mesh('HOUSE_'+str(len(buildings)),vertices,faces,[wall,roofmats[key]])
        for face in list(obj.data.polygons)[roofstart:]:face.material_index=1
        obj['basis']=source+' footprint; heights/roof form assumed unless OSM height/levels supplied.'
        buildings.append(obj);building_polys.append(p)
    def flat_bvh(objects):
        vertices=[];faces=[]
        for obj in objects:
            obj.data.calc_loop_triangles();offset=len(vertices);vertices.extend((v.co.x,v.co.y,0) for v in obj.data.vertices)
            for t in obj.data.loop_triangles:
                p=[vertices[offset+i] for i in t.vertices];a,b,c=p
                if abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))>1e-8:faces.append(tuple(offset+i for i in t.vertices))
        return BVHTree.FromPolygons(vertices,faces,all_triangles=True) if faces else None
    rb,hb=flat_bvh([roads]+bridgeobjects),flat_bvh(buildings)
    bark=material('TB_BARK',(.14,.1,.06));leaf=material('TB_LEAVES',(.075,.13,.035))
    tv=[];tf=[];tm=[]
    def ellipsoid(cx,cy,cz,rx,ry,rz,matindex):
        start=len(tv);rings=8;segments=12
        for j in range(rings+1):
            phi=math.pi*(.01+.98*j/rings)
            for i in range(segments):
                angle=i*2*math.pi/segments;tv.append((cx+rx*math.sin(phi)*math.cos(angle),cy+ry*math.sin(phi)*math.sin(angle),cz+rz*math.cos(phi)))
        for j in range(rings):
            for i in range(segments):
                a=start+j*segments+i;b=start+j*segments+(i+1)%segments;tf.append((a,a+segments,b+segments,b));tm.append(matindex)
        tf.append(tuple(start+i for i in range(segments)));tm.append(matindex)
        tf.append(tuple(start+rings*segments+i for i in reversed(range(segments))));tm.append(matindex)
    ellipsoid(0,0,2.5,.16,.16,2.5,0)
    for args in [(-.7,.2,5.4,1.9,1.7,2.1),(.8,-.4,5.9,1.6,1.9,2.2),(0,.3,7,1.5,1.5,1.5)]:ellipsoid(*args,1)
    prototype=mesh('TB_TREE_PROTOTYPE',tv,tf,[bark,leaf]);prototype.hide_render=True;prototype.hide_set(True)
    for face,mi in zip(prototype.data.polygons,tm):face.material_index=mi;face.use_smooth=True
    tree_variants=[prototype.data]
    for variant in range(1,4):
        data=prototype.data.copy()
        for vertex in data.vertices:
            if vertex.index<108:continue
            shape=1+.1*math.sin(vertex.index*1.71+variant*2)
            vertex.co.x*=shape*(.85+.1*variant)
            vertex.co.y*=shape*(1.15-.08*variant)
        tree_variants.append(data)
    (ys,xs),score,dist=canopy(rgb,2*r/iw);order=np.argsort(score[ys,xs])[::-1];bins={};trees=0
    for k in order:
        x=-r+(xs[k]+.5)*2*r/iw;y=-r+(ys[k]+.5)*2*r/ih;p=Vector((x,y,0));cell=(math.floor(x/4.5),math.floor(y/4.5))
        radius=float(np.clip(dist[ys[k],xs[k]]*.75,1.7,4.8))
        if any((x-q[0])**2+(y-q[1])**2<max(4.5,.85*(radius+q[2]))**2 for dx in range(-2,3) for dy in range(-2,3) for q in bins.get((cell[0]+dx,cell[1]+dy),[])):continue
        if rb.find_nearest(p,max(1.5,radius*.6))[0] is not None or (hb and hb.find_nearest(p,max(1.2,radius*.4))[0] is not None):continue
        obj=bpy.data.objects.new('TREE_AERIAL_CANDIDATE',tree_variants[trees%4]);col.objects.link(obj);obj.location=(x,y,z(x,y));obj.scale=(radius/2.7,radius/2.7,float(np.clip(radius*2.1,5,12))/8.5);obj.rotation_euler.z=(trees*2.39996)%(2*math.pi)
        bins.setdefault(cell,[]).append((x,y,radius));trees+=1
        if trees>=10000:notes.append('Tree safety limit reached: output incomplete above 10000 candidates.');break
    markingverts=[];markingfaces=[]
    if settings.markings:
        junctions=[p for feature,points,width in roadways for nodeid,p in zip(feature['nodes'],points) if uses.get(nodeid,0)>1]
        for f,p,width in roadways:
            t=f.get('tags',{})
            if t.get('junction')=='roundabout' or width<5 or t.get('lane_markings')=='no' or t.get('oneway') in ('yes','1','true'):continue
            if t.get('lane_markings')!='yes' and not paint_evidence(p,width,rgb,r):continue
            travelled=0.
            for a,b in zip(p,p[1:]):
                a=np.array(a);b=np.array(b);d=b-a;length=np.linalg.norm(d)
                if length<.01:continue
                direction=d/length;normal=np.array([-direction[1],direction[0]])*.05
                start=math.ceil(travelled/9)*9-travelled
                for along in np.arange(start,max(start,length-3),9):
                    c=a+direction*(along+1.5)
                    if max(abs(c[0]),abs(c[1]))>r-5 or any(math.dist(c,q)<12 for q in junctions):continue
                    q=[c-direction*1.5+normal,c-direction*1.5-normal,c+direction*1.5-normal,c+direction*1.5+normal];offset=len(markingverts);markingverts.extend((float(v[0]),float(v[1]),roadheight(f,*v)+.015) for v in q);markingfaces.extend(((offset,offset+1,offset+2),(offset,offset+2,offset+3)))
                travelled+=length
        if markingfaces:mesh('EVIDENCE_GUIDED_ESTIMATED_CENTRE_DASHES',markingverts,markingfaces,[white])
    _,p,d=max(spawn,key=lambda v:v[0]);length=math.hypot(*d)
    for name,shift in [('AC_START_0',0),('AC_PIT_0',-5)]:
        x,y=p[0]+d[0]/length*shift,p[1]+d[1]/length*shift;obj=bpy.data.objects.new(name,None);col.objects.link(obj);obj.location=(x,y,z(x,y)+.2);obj.rotation_euler=Vector((*d,0)).to_track_quat('Y','Z').to_euler();obj.empty_display_size=2
    scene['tb2_output']=str(out);scene['tb2_collection']=col.name
    scene['tb046_bridge_report']=json.dumps(bridgeplans)
    scene['tb046_minimap']=bool(settings.minimap)
    if settings.minimap:
        map_report=tb046_map_assets(out,r,roadways)
        notes.append('Minimap assets generated: '+str(map_report))
    (out/'TERRAIN_SOURCE.json').write_text(json.dumps(terrain_report,indent=2),encoding='utf-8')
    (out/'IMAGERY_SOURCE.json').write_text(json.dumps(imagery_report,indent=2),encoding='utf-8')
    (out/('TWEAKS_'+TB_TAG+'.json')).write_text(json.dumps({'road_width_multiplier':settings.road_width,'bridge_plans':bridgeplans,'ground_gain':settings.ground_gain,'minimap':settings.minimap},indent=2),encoding='utf-8')
    report=['TOWNBUILDER '+TB_VERSION+' — PORTABLE FRESH-DOWNLOAD TEST','Project: '+project['name'],f'Location {lat},{lon}; {2*r}m square',f'DEM {demname}; datum {datum}m subtracted',f'Aerial {imagename} (classification reference, not ground colour unless checkbox enabled)',f'Road triangles {len(roadfaces)}',f'Bridge decks {bridgecount}; bank-supported IDs {sorted(accepted_bridge_ids)}; other bridges endpoint DEM profile',f'Road ways with bounded alignment evidence {aligned}',f'Mapped path/court/parking surfaces {extras}',f'Buildings {len(buildings)}; duplicate candidates skipped {skips}',f'Tree candidates {trees}',f'Estimated centreline dashes {len(markingfaces)//2}',*notes,
        'No earlier scripts, objects or blend files used. Sources cached under '+str(cache),
        'Building heights, roof geometry and tree geometry are approximations. Not photogrammetry.',
        'Tree locations are imagery-derived candidates, not surveyed trees. Hedges/shadows may be misclassified.',
        'Markings: source lane_markings=yes or white-centre imagery evidence; pattern/dimensions remain inferred, NOT exact paint extraction.',
        'Paved path widths default to assumed1.5m unless tagged. Court/parking surfaces use generic materials.',
        'Grass/dirt/sealed masks are inferred from imagery plus mapped surface/landuse hints. Dry grass versus bare soil is uncertain.',
        'Road fitting is bounded2.5m evidence-based lateral translation, shared-node coherent, NOT surveying or per-edge reconstruction.',
        'Bridges have approximate decks only; no verified clearance/structure/railings. Tunnels/private roads omitted.',
        'Complete sidewalk networks, signs, kerbs, driveways, AI and traffic not completed.',
        'Roads need topology/collision/clearance and spawn checks. Not a finished AC track.',
        'Procedural Blender ground shaders require texture baking/recreation before AC export; FBX does not preserve those shader nodes.',
        'OSM contributors ODbL; Microsoft building footprints CDLA-Permissive-2.0.',
        'Queensland imagery/elevation attribution and reuse conditions must be checked before distribution.',
        'KN5 conversion/material setup in ksEditor and an AC test are still required.']
    text=bpy.data.texts.new('TOWNBUILDER_RESULT_'+stamp);text.write('\n'.join(report));(out/'RESULT.txt').write_text(text.as_string(),encoding='utf-8')
    for area in context.screen.areas:
        if area.type=='TEXT_EDITOR':area.spaces.active.text=text
        if area.type=='VIEW_3D':
            view=area.spaces.active;view.clip_start=1;view.clip_end=max(5000,r*8);view.shading.type='MATERIAL';view.region_3d.view_location=(0,0,float(np.median(grid)));view.region_3d.view_distance=r*2.1
            if view.local_view:
                region=next(v for v in area.regions if v.type=='WINDOW')
                with context.temp_override(area=area,region=region):bpy.ops.view3d.localview(frame_selected=False)
    result=bpy.ops.wm.save_as_mainfile(filepath=str(out/(project['slug']+'.blend')))
    if 'FINISHED' not in result or not (out/(project['slug']+'.blend')).is_file():raise RuntimeError('Final save failed. Safety copy: '+str(backup))
    return f'Built {len(buildings)} buildings and {trees} tree candidates. See result report.'

class TB048_Settings(bpy.types.PropertyGroup):
    location:StringProperty(name='Location / coordinates',default='',description='Queensland town, decimal latitude,longitude or Google Maps DMS such as 28°00\x2739.8"S 153°22\x2708.2"E. Quoted copies are accepted too.')
    project_name:StringProperty(name='Project name (optional)',default='',description='Blank: use town query or reverse-geocode coordinates. Set this to name a neighbourhood or override lookup.')
    radius:FloatProperty(name='Half extent (m)',default=800,min=1,description='No tool upper cap. Full width is twice this. Larger area uses more memory and coarser source detail.')
    cache:StringProperty(name='Cache / output folder',subtype='DIR_PATH',default=str(Path.home()/'Downloads'/'TownBuilder'))
    markings:BoolProperty(name='Evidence-guided estimated markings',default=True)
    reference_photo:BoolProperty(name='Show aerial photo instead of ground materials',default=False)
    align_roads:BoolProperty(name='Conservative aerial road alignment',default=True)
    road_width:FloatProperty(name='Road width multiplier',default=1.06,min=1,max=1.2,description='1.06 = 6 percent wider overall, including bridge decks')
    bridge_reach:FloatProperty(name='Bridge approach blend (m)',default=35,min=12,max=60)
    bridge_lift:FloatProperty(name='Bridge above bank grade (m)',default=.35,min=0,max=2,description='Extra lift above bank-road grade, NOT above the gully bottom')
    ground_gain:FloatProperty(name='Ground albedo strength',default=.8,min=.35,max=1.4,description='Lower is darker; does not change AC exposure/weather')
    minimap:BoolProperty(name='Include minimap + optional Python app',default=True)
    allow_mixed_terrain:BoolProperty(name='Allow mixed-detail terrain fallback',default=False,description='OFF: require a named terrain source at5m native spacing or better. ON: if discovery fails, allow statewide DTM mosaic of unknown local survey/detail, possibly30m or coarser. Warning and manifest retained. Never flat substitute terrain.')

class TB048_OT_build(bpy.types.Operator):
    bl_idname='tb048.build';bl_label='Generate From Source Data'
    def execute(self,context):
        try:self.report({'INFO'},bpy.app.driver_namespace['townbuilder_build_v048'](context,context.scene.tb048));return {'FINISHED'}
        except Exception as exc:
            import traceback;traceback.print_exc();self.report({'ERROR'},str(exc));return {'CANCELLED'}

class TB045_OT_export(bpy.types.Operator):
    bl_idname='tb045.export';bl_label='Export FBX Source'
    def execute(self,context):
        col=bpy.data.collections.get(context.scene.get('tb2_collection',''))
        if col is None:self.report({'ERROR'},'Generate a map first.');return {'CANCELLED'}
        selected=list(context.selected_objects);active=context.view_layer.objects.active
        path=Path(context.scene['tb2_output'])/('town_'+uuid4().hex[:6]+'.fbx')
        try:
            for obj in selected:obj.select_set(False)
            for obj in col.all_objects:
                if not obj.hide_get():obj.select_set(True)
            result=bpy.ops.export_scene.fbx(filepath=str(path),use_selection=True,object_types={'MESH','EMPTY'},axis_forward='-Z',axis_up='Y',apply_unit_scale=True,bake_anim=False,path_mode='COPY')
            if 'FINISHED' not in result or not path.is_file():raise RuntimeError('No FBX file produced.')
            self.report({'INFO'},'FBX source exported: '+str(path));return {'FINISHED'}
        except Exception as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}
        finally:
            for obj in col.all_objects:obj.select_set(False)
            for obj in selected:obj.select_set(True)
            context.view_layer.objects.active=active

class TB048_PT_panel(bpy.types.Panel):
    bl_label='TownBuilder '+TB_VERSION+' — Generate';bl_idname='TB048_PT_panel';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='TownBuilder';bl_order=1
    def draw(self,context):
        layout=self.layout;s=context.scene.tb048
        for key in ('location','project_name','radius','markings','reference_photo','align_roads'):layout.prop(s,key)
        layout.label(text='QLD + OpenAerialMap imagery; QLD + GA terrain.')
        layout.label(text='No old blend files required. Sources cached.')
        layout.label(text=f'Map width: {2*s.radius:g} m; no upper extent cap.')
        for key in ('road_width','bridge_reach','bridge_lift','ground_gain','minimap'):layout.prop(s,key)
        layout.label(text='Foundation geometry/colours unchanged from 0.4.7.')
        layout.label(text='Automatic imagery discovery; coverage not guaranteed.')
        layout.prop(s,'allow_mixed_terrain')
        if s.allow_mixed_terrain:layout.label(text='WARNING: fallback terrain detail may be30m or coarser.',icon='ERROR')
        else:layout.label(text='Terrain: named source at5m native detail or better.')
        layout.label(text='Download details: LAST_DOWNLOAD.log in output root.')
        layout.label(text='Bank-height fixes remain specific to two River Road spans.')
        layout.operator('tb048.build')

# Replace UI panels only, retaining all older maps, settings, objects and files.
for old_panel in list(bpy.types.Panel.__subclasses__()):
    if (getattr(old_panel,'is_registered',False) and getattr(old_panel,'bl_category','')=='TownBuilder'
            and old_panel.__name__.startswith('TB')):bpy.utils.unregister_class(old_panel)
bpy.app.driver_namespace['townbuilder_build_v048']=build
if not hasattr(bpy.types.Scene,'tb048'):
    for cls in (TB048_Settings,TB048_OT_build):bpy.utils.register_class(cls)
    bpy.types.Scene.tb048=PointerProperty(type=TB048_Settings)
bpy.utils.register_class(TB048_PT_panel)

# 0.4.1 adds conservative per-mesh FBX limits; accepted 0.3 generation is retained.
# Nothing is installed into Steam or removed from the source scene by this stage.
def ac_surface_ini():
    result=[]
    for index,(key,friction,dirt) in enumerate((('ROAD',1.,0),('GRASS',.6,1),('DIRT',.65,1),('CONCRETE',.95,0))):
        result.append(f'[SURFACE_{index}]\nKEY={key}\nFRICTION={friction}\nDAMPING=0\nWAV=\nWAV_PITCH=0\nFF_EFFECT=NULL\nDIRT_ADDITIVE={dirt}\nIS_VALID_TRACK=1\nBLACK_FLAG_TIME=0\nSIN_HEIGHT=0\nSIN_LENGTH=0\nIS_PITLANE=0\nVIBRATION_GAIN=0\nVIBRATION_LENGTH=0\n')
    return '\n'.join(result)

def ac_marker_name(name):
    import re
    name=name.split('.')[0]
    return name if re.fullmatch(r'AC_(START|PIT|HOTLAP_START)_\d+',name) else None

def flat_png(path,linear):
    """Encode an explicit sRGB RGBA8 swatch, without Pillow or extra packages."""
    import zlib
    c=np.clip(np.array(linear,dtype=float)[:3],0,1)
    c=np.where(c<=.0031308,c*12.92,1.055*np.power(c,1/2.4)-.055)
    pixel=bytes(int(round(v*255)) for v in c)+b'\xff'
    def chunk(kind,payload):return struct.pack('>I',len(payload))+kind+payload+struct.pack('>I',zlib.crc32(kind+payload)&0xffffffff)
    data=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',8,8,8,6,0,0,0))+chunk(b'sRGB',b'\x00')
    data+=chunk(b'IDAT',zlib.compress((b'\x00'+pixel*8)*8))+chunk(b'IEND',b'')
    path.write_bytes(data)

def ac_triangle_batches(triangles,max_corners=48000):
    """Bound even fully UV/normal/material-split FBX vertices, not just Blender vertices."""
    if not isinstance(max_corners,int) or not 3<=max_corners<=60000:
        raise ValueError('AC corner budget must be between 3 and 60000.')
    batch=[]
    for index,triangle in enumerate(triangles):
        if len(triangle)!=3:raise ValueError('AC partition input must be triangulated.')
        if (len(batch)+1)*3>max_corners:
            yield batch;batch=[]
        batch.append(index)
    if batch:yield batch

def ac_single_material_exports(collection,objects):
    """Avoid importer multi-material fallback: one explicitly assigned material per mesh."""
    result=[];report=[];cache={}
    for obj in objects:
        if obj.type!='MESH':result.append(obj);continue
        data=obj.data
        used=sorted({p.material_index for p in data.polygons})
        if not used:raise RuntimeError('Export mesh has no material-bearing faces: '+obj.name)
        if any(i<0 or i>=len(data.materials) or data.materials[i] is None for i in used):
            raise RuntimeError('Missing material assignment on '+obj.name)
        if len(data.materials)==1 and used==[0]:result.append(obj);continue
        if obj.modifiers or data.shape_keys:
            raise RuntimeError('Cannot safely separate modified mesh: '+obj.name)
        key=data.as_pointer()
        if key not in cache:
            data.calc_loop_triangles();groups={i:[] for i in used}
            for tri in data.loop_triangles:groups[data.polygons[tri.polygon_index].material_index].append(tri)
            pieces=[]
            for material_index,triangles in groups.items():
                vertices=[];faces=[];source_loops=[];source_polys=[];remap={}
                for tri in triangles:
                    face=[]
                    for vertex in tri.vertices:
                        if vertex not in remap:
                            remap[vertex]=len(vertices);vertices.append(tuple(data.vertices[vertex].co))
                        face.append(remap[vertex])
                    faces.append(face);source_loops.extend(tri.loops);source_polys.append(tri.polygon_index)
                piece=bpy.data.meshes.new(data.name+'_MAT_'+str(material_index))
                piece.from_pydata(vertices,[],faces);piece.update()
                piece.materials.append(data.materials[material_index])
                for target,source_index in zip(piece.polygons,source_polys):
                    target.material_index=0;target.use_smooth=data.polygons[source_index].use_smooth
                for source_uv in data.uv_layers:
                    target_uv=piece.uv_layers.new(name=source_uv.name)
                    values=np.array([tuple(source_uv.data[i].uv) for i in source_loops],dtype=np.float32)
                    target_uv.data.foreach_set('uv',values.ravel());target_uv.active_render=source_uv.active_render
                if data.uv_layers.active:piece.uv_layers.active=piece.uv_layers[data.uv_layers.active.name]
                piece.normals_split_custom_set([tuple(data.corner_normals[i].vector) for i in source_loops])
                pieces.append((material_index,piece))
            cache[key]=pieces
        for index,piece in cache[key]:
            replacement=obj.copy();replacement.data=piece
            replacement.name=obj.name.split('.')[0]+'_MAT_'+str(index).zfill(2)
            collection.objects.link(replacement);replacement.hide_set(False)
            replacement.hide_viewport=False;replacement.hide_render=False
            result.append(replacement)
        report.append({'source_object':obj.name,'parts':len(cache[key]),
                       'materials':[piece.materials[0].name for _,piece in cache[key]]})
        obj.select_set(False);obj.hide_set(True);obj.hide_render=True
    for obj in result:
        if obj.type=='MESH' and (len(obj.data.materials)!=1 or obj.data.materials[0] is None
                                or any(p.material_index!=0 for p in obj.data.polygons)):
            raise RuntimeError('Single-material preflight failed: '+obj.name)
    return result,report

def ac_limit_export_meshes(collection,objects,max_corners=48000):
    """Partition export copies after baking; original map/data is never edited/deleted."""
    result=[];report=[];cache={}
    for obj in objects:
        if obj.type!='MESH':result.append(obj);continue
        data=obj.data;data.calc_loop_triangles()
        corners=len(data.loop_triangles)*3
        if corners<=max_corners and len(data.vertices)<=max_corners:
            result.append(obj);continue
        if obj.modifiers or data.shape_keys:
            raise RuntimeError('Cannot safely partition modified mesh: '+obj.name)
        if not data.loop_triangles:raise RuntimeError('Oversize mesh has no faces: '+obj.name)
        key=data.as_pointer()
        if key not in cache:
            pieces=[]
            for part,indices in enumerate(ac_triangle_batches((t.loops for t in data.loop_triangles),max_corners)):
                vertices=[];faces=[];source_loops=[];source_polys=[];remap={}
                for index in indices:
                    tri=data.loop_triangles[index];face=[]
                    for vertex in tri.vertices:
                        if vertex not in remap:
                            remap[vertex]=len(vertices);vertices.append(tuple(data.vertices[vertex].co))
                        face.append(remap[vertex])
                    faces.append(face);source_loops.extend(tri.loops);source_polys.append(tri.polygon_index)
                piece=bpy.data.meshes.new(data.name+'_ACPART_'+str(part))
                piece.from_pydata(vertices,[],faces);piece.update()
                for mat in data.materials:piece.materials.append(mat)
                for target,source_index in zip(piece.polygons,source_polys):
                    original=data.polygons[source_index]
                    target.material_index=original.material_index;target.use_smooth=original.use_smooth
                for source_uv in data.uv_layers:
                    target_uv=piece.uv_layers.new(name=source_uv.name)
                    values=np.array([tuple(source_uv.data[i].uv) for i in source_loops],dtype=np.float32)
                    target_uv.data.foreach_set('uv',values.ravel())
                    target_uv.active_render=source_uv.active_render
                if data.uv_layers.active:
                    piece.uv_layers.active=piece.uv_layers[data.uv_layers.active.name]
                # Preserve source corner normals to avoid smoothing seams at the cuts.
                normals=[tuple(data.corner_normals[i].vector) for i in source_loops]
                piece.normals_split_custom_set(normals)
                if len(piece.loops)>max_corners or len(piece.vertices)>max_corners:
                    raise RuntimeError('AC partition exceeded its vertex budget.')
                pieces.append(piece)
            cache[key]=pieces
        replacements=[]
        for part,piece in enumerate(cache[key]):
            replacement=obj.copy();replacement.data=piece
            replacement.name=obj.name.split('.')[0]+'_PART_'+str(part).zfill(3)
            collection.objects.link(replacement);replacement.hide_set(False)
            replacement.hide_viewport=False;replacement.hide_render=False
            replacements.append(replacement)
        report.append({'source_object':obj.name,'source_vertices':len(data.vertices),
                       'source_triangle_corners':corners,'parts':len(replacements),
                       'max_part_corners':max(len(p.data.loops) for p in replacements)})
        # Retain the unsplit EXPORT copy hidden for inspection, not in the FBX selection.
        obj.select_set(False);obj.hide_set(True);obj.hide_render=True
        result.extend(replacements)
    # Conservative final preflight. One FBX vertex cannot need more than one per corner.
    for obj in result:
        if obj.type=='MESH':
            obj.data.calc_loop_triangles()
            if max(len(obj.data.vertices),3*len(obj.data.loop_triangles))>max_corners:
                raise RuntimeError('AC vertex preflight failed: '+obj.name)
    return result,report

def make_export_meshes_unique(objects):
    """0.4.3 trial: isolate each final export mesh; preserve the source map."""
    meshes=[obj for obj in objects if obj.type=='MESH']
    result={'mesh_objects':len(meshes),'unique_meshes_before':len({obj.data.as_pointer() for obj in meshes})}
    for obj in meshes:
        if len(obj.data.materials)!=1 or obj.data.materials[0] is None:
            raise RuntimeError('Expected exactly one material on '+obj.name)
        if any(poly.material_index!=0 for poly in obj.data.polygons):
            raise RuntimeError('Unexpected material index on '+obj.name)
        if obj.modifiers or obj.data.shape_keys:
            raise RuntimeError('Cannot flatten modified export mesh '+obj.name)
    for obj in meshes:
        material=obj.data.materials[0]
        obj.data=obj.data.copy()
        obj.material_slots[0].link='DATA'
        obj.material_slots[0].material=material
        obj.data.materials[0]=material
    result['unique_meshes_after']=len({obj.data.as_pointer() for obj in meshes})
    if result['unique_meshes_after']!=result['mesh_objects']:
        raise RuntimeError('Export meshes are still sharing geometry.')
    return result

def ac_material_ini(entries):
    """AC Tools v3 FBX material-sidecar schema; no default/null texture substitution."""
    lines=['[HEADER]','VERSION=3','','[MATERIAL_LIST]','COUNT='+str(len(entries)),'']
    properties=[('ksAmbient',0),('ksDiffuse',1),('ksSpecular',0),('ksSpecularEXP',10),('ksEmissive',0),('ksAlphaRef',0)]
    for index,(name,texture) in enumerate(entries):
        if any(c in name+texture for c in '\r\n[]=;') or '/' in texture or '\\' in texture:
            raise RuntimeError('Unsafe material or texture name in FBX settings.')
        lines+=['[MATERIAL_'+str(index)+']','NAME='+name,'SHADER=ksPerPixel','ALPHABLEND=0','ALPHATEST=0','DEPTHMODE=0','VARCOUNT='+str(len(properties))]
        for p,(key,value) in enumerate(properties):
            prefix='VAR_'+str(p)
            lines+=[prefix+'_NAME='+key,prefix+'_FLOAT1='+str(value),prefix+'_FLOAT2=0,0',prefix+'_FLOAT3=0,0,0',prefix+'_FLOAT4=0,0,0,0']
        lines+=['RESCOUNT=1','RES_0_NAME=txDiffuse','RES_0_SLOT=0','RES_0_TEXTURE='+texture,'']
    return '\n'.join(lines)+'\n'

def prepare_ac_package(context):
    import re
    source_scene=context.scene;options=source_scene.tb04
    if context.mode!='OBJECT':raise RuntimeError('Switch to Object Mode before packaging.')
    source_collection=bpy.data.collections.get(source_scene.get('tb2_collection',''))
    if source_collection is None:raise RuntimeError('No generated map in this scene. Generate once, or switch to its scene.')
    originals=[o for o in source_collection.all_objects if o.type in ('MESH','EMPTY') and not o.hide_get() and not o.hide_render]
    if not originals:raise RuntimeError('The generated collection has no visible export objects.')
    project=tb048_project({'project':json.loads(source_scene.get('tb048_project','null'))})
    trackbase=project['slug']
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid4().hex[:6]
    root=Path(source_scene.get('tb2_output',str(Path.home()/'Downloads'/'TownBuilder')))/('AC_PACKAGE_'+stamp)
    source=root/'source';textures=source/'texture';trackid=trackbase+'_'+stamp.lower()
    track=root/'INSTALL_AFTER_KN5'/'content'/'tracks'/trackid
    for folder in (source,textures,track/'data',track/'ui'):folder.mkdir(parents=True,exist_ok=True)
    if source_scene.get('tb046_minimap',False):
        buildfolder=Path(source_scene['tb2_output'])
        for filename in ('map.png','map.ini','MINIMAP.json'):
            import shutil
            original_map=buildfolder/filename
            if not original_map.is_file():raise RuntimeError('Missing generated minimap asset: '+str(original_map))
            destination=track/'data'/'map.ini' if filename=='map.ini' else track/filename
            shutil.copyfile(original_map,destination)
    source_scene['tb04_last_package']=str(root)
    backup=root/'BEFORE_AC_EXPORT.blend'
    status=bpy.ops.wm.save_as_mainfile(filepath=str(backup),copy=True)
    if 'FINISHED' not in status or not backup.is_file():raise RuntimeError('Export safety backup failed.')
    export_scene=bpy.data.scenes.new('AC_EXPORT_'+stamp);export_scene.unit_settings.system='METRIC';export_scene.unit_settings.scale_length=1
    collection=bpy.data.collections.new('AC_EXPORT_OBJECTS_'+stamp);export_scene.collection.children.link(collection)
    mesh_cache={};material_cache={};objects=[];grounds=[];roads=[];markers={};renamed=[]
    previous_active=context.view_layer.objects.active
    heading=math.radians(options.heading)
    try:
        # Rename only conflicting spawn empties while writing FBX/library; restore in finally.
        # This is necessary because Blender object names are global across scenes.
        wanted={ac_marker_name(o.name) for o in originals if o.type=='EMPTY'}-{None}
        if not {'AC_START_0','AC_PIT_0'}<=wanted:raise RuntimeError('Map needs AC_START_0 and AC_PIT_0 markers.')
        for name in sorted(wanted):
            blocker=bpy.data.objects.get(name)
            if blocker is not None:
                renamed.append((blocker,name));blocker.name='TB_TEMP_MARKER_'+uuid4().hex
        for index,original in enumerate(originals):
            # A source marker might just have been renamed. Recover its recorded name.
            original_name=next((name for obj,name in renamed if obj==original),original.name)
            marker=ac_marker_name(original_name) if original.type=='EMPTY' else None
            obj=original.copy();obj.parent=None;obj.matrix_world=original.matrix_world.copy();collection.objects.link(obj)
            obj.name=marker or original_name.split('.')[0]+'_EXPORT_'+str(index)
            obj.hide_viewport=False;obj.hide_render=False
            if original.type=='MESH':
                key=original.data.as_pointer()
                if key not in mesh_cache:
                    data=original.data.copy();mesh_cache[key]=data
                    for slot,mat in enumerate(list(data.materials)):
                        if mat is None:continue
                        mk=mat.as_pointer()
                        if mk not in material_cache:material_cache[mk]=mat.copy()
                        data.materials[slot]=material_cache[mk]
                obj.data=mesh_cache[key]
                # Only the generated terrain classes use the shared procedural-ground atlas.
                if re.fullmatch(r'1(GRASS|DIRT|CONCRETE)(\.\d+)?',original_name):grounds.append(obj)
                if original_name.startswith('1ROAD'):roads.append(obj)
            if marker:
                markers[marker]=obj;obj.rotation_euler.z+=heading
            objects.append(obj)
        if not grounds or not roads:raise RuntimeError('Expected generated terrain and ROAD meshes were not found.')
        context.window.scene=export_scene;context.view_layer.update()
        # Snap provisional spawns to the actual exported road surface, not the DEM.
        vertices=[];triangles=[]
        for obj in roads:
            obj.data.calc_loop_triangles();offset=len(vertices)
            vertices.extend(tuple(obj.matrix_world@v.co) for v in obj.data.vertices)
            triangles.extend(tuple(offset+i for i in tri.vertices) for tri in obj.data.loop_triangles)
        road_bvh=BVHTree.FromPolygons(vertices,triangles,all_triangles=True)
        ceiling=max(v[2] for v in vertices)+20
        for name,obj in markers.items():
            point=Vector((obj.location.x,obj.location.y,ceiling));hit,normal,_,_=road_bvh.ray_cast(point,Vector((0,0,-1)))
            if hit is None or normal.z<.2:raise RuntimeError(name+' is not above an upward road face. Packaging stopped; source scene preserved.')
            obj.location.z=hit.z+.15
        export_scene.render.engine='CYCLES';export_scene.cycles.device='CPU';export_scene.cycles.samples=1
        export_scene.render.bake.use_selected_to_active=False
        size=int(options.texture_size)
        atlas=bpy.data.images.new('TB_AC_GROUND_'+stamp,width=size,height=size,alpha=False)
        atlas.colorspace_settings.name='sRGB'
        ground_materials={m for obj in grounds for m in obj.data.materials if m is not None}
        for mat in ground_materials:
            if not mat.use_nodes:raise RuntimeError('Ground has no shader nodes to bake.')
            for node in mat.node_tree.nodes:node.select=False
            target=mat.node_tree.nodes.new('ShaderNodeTexImage');target.image=atlas;target.select=True;mat.node_tree.nodes.active=target
        for obj in objects:obj.select_set(False)
        for obj in grounds:obj.select_set(True)
        context.view_layer.objects.active=grounds[0]
        print(f'TownBuilder: baking ground color atlas {size}x{size} on CPU; please wait.',flush=True)
        result=bpy.ops.object.bake(type='DIFFUSE',pass_filter={'COLOR'},use_clear=False,margin=2)
        if 'FINISHED' not in result:raise RuntimeError('Ground color bake did not finish.')
        atlas.filepath_raw=str(textures/'tb_ground_albedo.png');atlas.file_format='PNG';atlas.save();atlas.pack()
        if not Path(atlas.filepath_raw).is_file():raise RuntimeError('Baked ground PNG was not saved.')
        def export_material(name,image,colour=(1,1,1)):
            mat=bpy.data.materials.new(name);mat.use_nodes=True;mat.diffuse_color=(*colour,1)
            bs=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED');bs.inputs['Base Color'].default_value=(*colour,1);bs.inputs['Roughness'].default_value=.9
            bs.inputs['Metallic'].default_value=0
            bs.inputs['Specular IOR Level'].default_value=0
            if hasattr(mat,'specular_intensity'):mat.specular_intensity=0
            node=mat.node_tree.nodes.new('ShaderNodeTexImage');node.image=image
            mat.node_tree.links.new(node.outputs['Color'],bs.inputs['Base Color']);return mat
        ground_mat=export_material('TB_AC_GROUND',atlas)
        for obj in grounds:
            for i in range(len(obj.data.materials)):obj.data.materials[i]=ground_mat
        # Non-ground generator materials are flat colors. Give every one a real diffuse PNG.
        # Preserve per-face roof/wall and foliage/trunk material assignments.
        flat_materials={};count=0
        for data in mesh_cache.values():
            for slot,mat in enumerate(list(data.materials)):
                if mat is None or mat==ground_mat:continue
                key=mat.as_pointer()
                if key not in flat_materials:
                    colour=tuple(mat.diffuse_color[:3])
                    if mat.use_nodes:
                        bs=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
                        if bs:colour=tuple(bs.inputs['Base Color'].default_value[:3])
                    path=textures/f'tb_colour_{count:03d}.png';flat_png(path,colour)
                    im=bpy.data.images.load(str(path),check_existing=False);im.pack()
                    flat_materials[key]=export_material('TB_AC_'+str(count),im);count+=1
                data.materials[slot]=flat_materials[key]
        # FBX duplicates vertices at UV/normal/material seams. Budget triangle corners
        # rather than raw Blender vertices, leaving headroom below ksEditor's 65536.
        objects,material_report=ac_single_material_exports(collection,objects)
        objects,split_report=ac_limit_export_meshes(collection,objects)
        unique_report=make_export_meshes_unique(objects)
        context.view_layer.update()
        for obj in collection.all_objects:obj.select_set(False)
        for obj in objects:obj.select_set(True)
        context.view_layer.objects.active=next(o for o in objects if o.type=='MESH')
        print('TownBuilder '+TB_VERSION+' PORTABLE TEST: '+str(unique_report['mesh_objects'])+' mesh objects / '+str(unique_report['unique_meshes_after'])+' unique meshes. Complete ksEditor conversion, then build the corrected ZIP.',flush=True)
        fbx=source/'town.fbx'
        status=bpy.ops.export_scene.fbx(filepath=str(fbx),use_selection=True,object_types={'MESH','EMPTY'},axis_forward='-Z',axis_up='Y',apply_unit_scale=True,use_mesh_modifiers=False,bake_anim=False,path_mode='RELATIVE',embed_textures=False)
        if 'FINISHED' not in status or not fbx.is_file():raise RuntimeError('FBX export failed.')
        material_entries={}
        for obj in objects:
            if obj.type!='MESH':continue
            mat=obj.data.materials[0]
            images=[n.image for n in mat.node_tree.nodes if n.type=='TEX_IMAGE' and n.image]
            if len(images)!=1:raise RuntimeError('Expected one diffuse image on '+mat.name)
            filename=Path(images[0].filepath_raw).name
            if not (textures/filename).is_file():raise RuntimeError('Missing exported texture '+filename)
            if mat.name in material_entries and material_entries[mat.name]!=filename:
                raise RuntimeError('Conflicting diffuse maps on '+mat.name)
            material_entries[mat.name]=filename
        settings=ac_material_ini(sorted(material_entries.items()))
        sidecar=source/'town.fbx.ini'
        sidecar.write_text(settings,encoding='utf-8')
        if sidecar.read_text(encoding='utf-8')!=settings:raise RuntimeError('Material-sidecar read-back failed.')
        # Write just the export scene and its dependencies, not all earlier town scenes.
        bpy.data.libraries.write(str(source/'export_scene.blend'),{export_scene},fake_user=True)
        if not (source/'export_scene.blend').is_file():raise RuntimeError('Export-scene library was not saved.')
        (track/'models.ini').write_text('[MODEL_0]\nFILE=town.kn5\nPOSITION=0,0,0\nROTATION=0,0,0\n',encoding='utf-8')
        (track/'data'/'surfaces.ini').write_text(ac_surface_ini(),encoding='utf-8')
        ui={'name':project['name']+' (development)','description':'Generated free-roam development track. Practice only; no AI, traffic or timed laps configured. Geometry/materials/physics require in-game checks.',
            'tags':['free roam','development'],'country':'Australia','city':project['name'],'author':'TownBuilder','version':TB_VERSION+'-uncorrected-source','pitboxes':'1','width':'varies'}
        (track/'ui'/'ui_track.json').write_text(json.dumps(ui,indent=2),encoding='utf-8')
        kn5=track/'town.kn5'
        instructions=f'''TOWNBUILDER {TB_VERSION} — PORTABLE FRESH-DOWNLOAD TEST
Project: {project['name']} | Centre: {project['latitude']}, {project['longitude']}

This is SOURCE plus a track-folder template. It is NOT installable until town.kn5 exists.
No files were installed into or overwritten in your Steam installation.

1. Start ksEditor (Blender has an Open ksEditor button).
2. In ksEditor choose File > Open and open:
   {fbx}
   This exporter partitions meshes to at most 48000 triangle corners per object,
   including room for FBX UV/normal/material vertex splitting. If any mesh-limit
   error still appears, STOP and report it; do not save an incomplete KN5.
   Each exported mesh now has exactly ONE material (trees split bark/leaves,
   buildings split walls/roofs) and its OWN mesh datablock (no geometry instancing).
   A material sidecar was created automatically: {sidecar}
   Do NOT run the old material-fix script; it targets an older package.
   BEFORE TRYING KN5 EXPORT: open Materials and inspect for FBX_MATERIAL / NULL.
   If fallback/null entries remain, STOP. Do not save KN5 or click through errors.
   The foundation was user-tested in AC; each new import still needs these checks.
3. Check the model is upright. This pipeline expects the recovered100x intermediate
   unit convention; the final packaging step corrects it. Do not manually rescale.
4. The sidecar requests ksPerPixel and ksSpecular=0 for each named material.
   Check the imported values and verify txDiffuse points to the PNGs in:
   {textures}
   A txDiffuse slot with no image or any fallback material means the import failed
   the trial. Do not substitute guessed textures to force a KN5 export.
5. Save/export the KN5 as EXACTLY:
   {kn5}
   Use track export if this ksEditor offers that choice. Menus differ by version.
6. Return to Blender and click Build Metres-Corrected Install ZIP.
   This applies the recovered TXT3 scale/spawn repair to a NEW COPY of this KN5:
   bake mesh world transforms, scale by .01, rebuild upright unit-scale spawn
   frames and add .85m clearance. It first checks against the generated map width.
   If the import is not the expected 100x scale, it STOPS instead of guessing.
   Open Last Package Folder; the CORRECTED_* subfolder contains
   TownBuilder_{project['slug']}_{TB_TAG}_metres_*.zip. Drag ONLY that corrected ZIP into Content
   Manager and review installation. Do NOT install INSTALL_AFTER_KN5 directly;
   that is the uncorrected intermediate model. Practice, ONE car, no AI.
   The corrected track has its own unique identifier; no old track is changed.

MINIMAP
The corrected ZIP also includes the optional TownBuilderMap046 Python app and
this track's map data if the generator's minimap checkbox was on.
In Content Manager Settings > Assetto Corsa > Apps, enable TownBuilderMap046.
In a driving session open TownBuilder Map from the right-hand apps bar.
Drag by its title bar; + and - zoom; Follow / Whole switches centring mode.
The app is north-up; the red arrow shows car0 and movement heading.
Native map.png/data/map.ini are also included, but native app behaviour without
an AI line depends on the installed AC/CSP setup. Use the supplied Python app.
If CM installs only the track, manually merge the ZIP's apps folder into the AC
root alongside content, then enable the app. No external Python packages needed.

{TB_VERSION} PORTABLE TEST CHECKLIST
- Check project folders, track display name and corrected ZIP use {project['name']}.
- If present: bridges1ROAD_BRIDGE_253924790 AND1ROAD_BRIDGE_253924791 use bank-supported profiles. Other bridges retain the old method and need inspection.
- Roads default6percent wider overall. Ground palette darker and more saturated.
- Bank-grade bridge correction is an estimate, NOT a survey or gully excavation.
- Working metres/spawn normalization algorithm is unchanged from0.4.5.

YOUR EDITOR PATH:
{options.editor}

FIRST DRIVE CHECKLIST
- Car spawns above the road, settles normally and faces along the road.
- If facing sideways/backward, change Spawn heading correction in Blender and
  prepare a NEW package. Foundation spawn was user-tested, each new map needs checking.
- Check a normal straight, an intersection, a bridge and a grass/dirt transition.
- Stop if there are holes, spikes, severe seams or scale errors; report where.
- Road and ground meshes are physics-named. Houses/trees are NOT given collision
  walls; do not assume they are solid. No AI, traffic, lap gates or racing support.
- Surface friction values are conservative starter values, NOT measured properties.
- No preview picture, cameras or AI line is included. Minimap app is optional.

BAKE / MATERIAL NOTES
- Ground is a diffuse COLOR-only bake, without baked lighting/shadows.
- Fine bump/roughness shader nodes are NOT transferred into AC normal/detail maps.
- Other current generator materials were flattened to explicit diffuse-color PNGs.
- No claim is made of matching Blender lighting or ksEditor material defaults.
- Export material specular is zero in Blender/FBX AND in the generated sidecar.
  Verify ksEditor actually loaded ksSpecular=0; settings do not certify the import.
- For comparable preview, start with clear weather, neutral PPfx and Exposure=1.
  Page Up/Page Down move the preview camera vertically.

DATA ATTRIBUTION
OpenStreetMap contributors, ODbL; Microsoft Global ML Building Footprints,
CDLA-Permissive-2.0. Queensland Government elevation and imagery-derived masks:
check relevant data licences/attributions before redistribution. No commercial or
redistribution permission is implied by this development package.

VALIDATION STATUS
Foundation0.4.7 was reported working in AC by its user. Portable0.4.9 generated
Toowoomba in the user\'s Blender. Version{TB_VERSION} adds a generic terrain router;
mock/regression tests do NOT establish a working live fallback during an outage.
Full new-version Blender/export/AC flow still needs your PC test.
'''
        terrain_json=source_scene.get('tb050_terrain_report')
        if terrain_json:
            (root/'TERRAIN_SOURCE.json').write_text(terrain_json,encoding='utf-8')
            terrain_info=json.loads(terrain_json)
            instructions+='\nTERRAIN SOURCE: '+terrain_info['source_label']+'\n'+'\n'.join('TERRAIN WARNING: '+warning for warning in terrain_info.get('warnings',[]))+'\nSee TERRAIN_SOURCE.json for source/native-detail/validation evidence.\n'
        instructions+=tb056_package_imagery(source_scene,root,track)
        (root/'READ_ME_FIRST.txt').write_text(instructions,encoding='utf-8')
        (track/'DEVELOPMENT_NOTES.txt').write_text(instructions,encoding='utf-8')
        report={'version':'0.4.8-portable-test','project':project,'include_minimap':bool(source_scene.get('tb046_minimap',False)),'bridge_report':json.loads(source_scene.get('tb046_bridge_report','[]')),'expected_width_m':source_scene.get('tb045_expected_width_m'),'source_fbx':str(fbx),'track_folder':str(track),'required_kn5':str(kn5),'kn5_present':False,'texture_size':size,'textures':count+1,'objects':len(objects),'markers':list(markers),'mesh_corner_budget':48000,'mesh_partition_report':split_report,'single_material_report':material_report,'unique_mesh_report':unique_report,'material_sidecar':str(sidecar),'sidecar_materials':len(material_entries),'blender_bake_operator':'FINISHED','kseditor_import_verified':False,'game_tested':False}
        report['version']=TB_VERSION+'-portable-test'
        with (root/'MATERIAL_ASSIGNMENTS.csv').open('w',newline='',encoding='utf-8') as stream:
            writer=csv.writer(stream);writer.writerow(['object','material','diffuse_texture','faces','vertices'])
            for obj in objects:
                if obj.type!='MESH':continue
                mat=obj.data.materials[0]
                images=[n.image for n in mat.node_tree.nodes if n.type=='TEX_IMAGE' and n.image]
                if len(images)!=1:raise RuntimeError('Expected one diffuse image on '+mat.name)
                writer.writerow([obj.name,mat.name,Path(images[0].filepath_raw).name,len(obj.data.polygons),len(obj.data.vertices)])
        (root/'PACKAGE_REPORT.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        source_scene['tb04_last_package']=str(root)
        text=bpy.data.texts.new('AC_PACKAGE_INSTRUCTIONS_'+stamp);text.write(instructions)
        for area in context.screen.areas:
            if area.type=='TEXT_EDITOR':area.spaces.active.text=text
        print('TownBuilder AC source package prepared: '+str(root),flush=True)
        return str(root)
    except Exception as exc:
        (root/'FAILED.txt').write_text('Packaging did not finish. Do not install this folder.\n'+str(exc)+'\nThe original source scene is restored.\n',encoding='utf-8')
        raise RuntimeError(str(exc)+' | Partial package: '+str(root)) from exc
    finally:
        # Give canonical marker names back to original scenes, even after a failed bake.
        for name,obj in markers.items():
            obj['ac_name']=name;obj.name='TB_EXPORTED_'+name+'_'+uuid4().hex[:6]
        for obj,name in renamed:obj.name=name
        context.window.scene=source_scene
        if previous_active and previous_active.name in context.view_layer.objects:context.view_layer.objects.active=previous_active

class TB04_Settings(bpy.types.PropertyGroup):
    editor:StringProperty(name='ksEditor.exe',subtype='FILE_PATH',default='',description='Select this PC\'s ksEditor.exe under the Assetto Corsa sdk/editor folder')
    identifier:StringProperty(name='Track ID (automatic)',default='')
    display_name:StringProperty(name='Track name (automatic)',default='')
    texture_size:EnumProperty(name='Ground bake size',items=[('2048','2048 — first test',''),('4096','4096 — more detail','')],default='2048')
    heading:FloatProperty(name='Spawn heading correction',subtype='NONE',default=0,min=-180,max=180,description='Degrees around Blender Z; adjust after testing AC spawn orientation')

class TB04_OT_package(bpy.types.Operator):
    bl_idname='tb04.package';bl_label='Prepare AC Source Package'
    def execute(self,context):
        try:
            folder=bpy.app.driver_namespace['townbuilder_ac_package'](context)
            self.report({'INFO'},'AC source package ready. KN5 conversion still required. '+folder);return {'FINISHED'}
        except Exception as exc:
            import traceback;traceback.print_exc();self.report({'ERROR'},str(exc));return {'CANCELLED'}

class TB04_OT_editor(bpy.types.Operator):
    bl_idname='tb04.editor';bl_label='Open ksEditor'
    def execute(self,context):
        import subprocess
        path=Path(bpy.path.abspath(context.scene.tb04.editor.strip().strip('"')))
        if not path.is_file() or path.name.lower()!='kseditor.exe':self.report({'ERROR'},'Set the path to the existing ksEditor.exe.');return {'CANCELLED'}
        try:subprocess.Popen([str(path)],cwd=str(path.parent));return {'FINISHED'}
        except OSError as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}

class TB04_OT_folder(bpy.types.Operator):
    bl_idname='tb04.folder';bl_label='Open Last Package Folder'
    def execute(self,context):
        folder=context.scene.get('tb04_last_package','')
        if not folder or not Path(folder).is_dir():self.report({'ERROR'},'Prepare a package first.');return {'CANCELLED'}
        bpy.ops.wm.path_open(filepath=folder);return {'FINISHED'}

def baseline_parse_kn5(data):
    """Recovered TXT3 KN5 v5/v6 static-node parser; refuses unknown/trailing data."""
    cursor=0;bases=[];meshes=[]
    def take(n):
        nonlocal cursor
        if n<0 or cursor+n>len(data):raise RuntimeError('Truncated/unsupported KN5; stopped.')
        start=cursor;cursor+=n;return start
    def uint():return struct.unpack_from('<I',data,take(4))[0]
    def text():
        n=uint()
        if n>1000000:raise RuntimeError('Unsupported KN5 string length.')
        start=take(n);return bytes(data[start:start+n]).decode('utf-8',errors='replace')
    if bytes(data[take(6):cursor])!=b'sc6969':raise RuntimeError('Not a KN5.')
    version=uint()
    if version not in (5,6):raise RuntimeError('Only KN5 versions 5 and 6 are supported.')
    if version==6:uint()
    for _ in range(uint()):uint();text();take(uint())
    for _ in range(uint()):
        text();text();take(6)
        for _ in range(uint()):text();take(40)
        for _ in range(uint()):text();uint();text()
    def node(parent,active=True,depth=0):
        if depth>150:raise RuntimeError('Unexpected hierarchy depth.')
        kind,name,children=uint(),text(),uint();enabled=bool(data[take(1)]) and active
        if children>100000:raise RuntimeError('Unexpected child count.')
        world=parent
        if kind==1:
            offset=take(64);local=np.frombuffer(data,'<f4',16,offset).reshape(4,4).astype(float)
            if not np.isfinite(local).all() or not np.allclose(local[:,3],[0,0,0,1],atol=.001):
                raise RuntimeError('Unsupported matrix on '+name)
            world=local@parent;bases.append((name,offset,world.copy(),enabled,children))
        elif kind==2:
            take(3);count=uint();offset=take(count*44)
            index_count=uint();index_offset=take(index_count*2)
            if index_count%3:raise RuntimeError('Invalid triangle count on '+name)
            indices=np.frombuffer(data,'<u2',index_count,index_offset)
            if len(indices) and indices.max()>=count:raise RuntimeError('Invalid indices on '+name)
            tail=take(33);meshes.append((name,offset,count,parent.copy(),enabled,tail))
        else:raise RuntimeError('Unsupported/skinned KN5 node: '+name)
        for _ in range(children):node(world,enabled,depth+1)
    node(np.eye(4))
    if cursor!=len(data):raise RuntimeError('Unparsed trailing KN5 bytes; stopped.')
    return bases,meshes

def baseline_kn5_bounds(data,meshes):
    bounds=[]
    for name,offset,count,world,active,tail in meshes:
        if active and count and name.startswith(('1ROAD','1GRASS','1DIRT','1CONCRETE')):
            v=np.frombuffer(data,'<f4',count*11,offset).reshape(-1,11)
            positions=v[:,:3].astype(float)@world[:3,:3]+world[3,:3]
            if not np.isfinite(positions).all():raise RuntimeError('Non-finite physical geometry.')
            bounds.append((positions.min(0),positions.max(0)))
    if not bounds:raise RuntimeError('No active physical-named geometry.')
    low=np.min([p[0] for p in bounds],axis=0);high=np.max([p[1] for p in bounds],axis=0)
    return low,high,float(max((high-low)[0],(high-low)[2]))

def baseline_normalize_kn5(data,expected_width_m):
    """Same geometry/spawn correction as user-tested TXT3; width guard uses THIS build."""
    if not isinstance(expected_width_m,(int,float)) or not math.isfinite(expected_width_m) or expected_width_m<2:
        raise RuntimeError('Missing generated width. Generate a fresh map with 0.4.5 first.')
    bases,meshes=baseline_parse_kn5(data)
    selected=[b for b in bases if b[0] in ('AC_PIT_0','AC_START_0')]
    if sorted(b[0] for b in selected)!=['AC_PIT_0','AC_START_0']:
        raise RuntimeError('Expected exactly one pit and one start marker.')
    low,high,width=baseline_kn5_bounds(data,meshes)
    if not np.isclose(width,expected_width_m*100,rtol=.01,atol=.01):
        raise RuntimeError(f'STOP: KN5 width {width:g}, expected {expected_width_m*100:g} before repair. '
                           'This is not the recovered 100x-scale pipeline; no corrected track written.')
    for name,offset,world,active,children in selected:
        if not active or children:raise RuntimeError('Unexpected inactive/non-leaf marker: '+name)
        if not np.allclose(np.linalg.norm(world[:3,:3],axis=1),100,rtol=.01):
            raise RuntimeError('Unexpected marker scale; stopped: '+name)
    for name,offset,count,world,active,tail in meshes:
        v=np.frombuffer(data,'<f4',count*11,offset).reshape(-1,11);a=world[:3,:3]
        if abs(np.linalg.det(a))<1e-12:raise RuntimeError('Singular mesh transform: '+name)
        v[:,:3]=(v[:,:3].astype(float)@a+world[3,:3])*.01
        for columns,transform in ((slice(3,6),np.linalg.inv(a).T),(slice(8,11),a)):
            directions=v[:,columns].astype(float)@transform;lengths=np.linalg.norm(directions,axis=1)
            valid=lengths>1e-12;directions[valid]/=lengths[valid,None];v[:,columns]=directions
        if not np.isfinite(v).all():raise RuntimeError('Non-finite vertex data: '+name)
        if count:
            positions=v[:,:3].astype(float);centre=(positions.min(0)+positions.max(0))*.5
            radius=float(np.linalg.norm(positions-centre,axis=1).max())
            struct.pack_into('<4f',data,tail+16,*centre,radius)
    for name,offset,world,active,children in bases:
        matrix=np.eye(4)
        if name in ('AC_PIT_0','AC_START_0'):
            forward=world[1,:3].copy();forward[1]=0;length=np.linalg.norm(forward)
            if length<1e-8:raise RuntimeError('Could not recover road heading: '+name)
            forward/=length;up=np.array([0.,1.,0.])
            matrix[0,:3]=np.cross(up,forward);matrix[1,:3]=up;matrix[2,:3]=forward
            matrix[3,:3]=world[3,:3]*.01;matrix[3,1]+=.85
        struct.pack_into('<16f',data,offset,*matrix.ravel())
    new_bases,new_meshes=baseline_parse_kn5(data)
    if len(new_bases)!=len(bases) or len(new_meshes)!=len(meshes):
        raise RuntimeError('Post-repair hierarchy verification failed.')
    new_low,new_high,new_width=baseline_kn5_bounds(data,new_meshes)
    if not np.isclose(new_width,expected_width_m,rtol=.01,atol=.01):
        raise RuntimeError('Post-repair map width check failed.')
    markers={}
    for name,offset,world,active,children in new_bases:
        if name in ('AC_PIT_0','AC_START_0'):
            rotation=world[:3,:3]
            if not np.allclose(world[1,:3],[0,1,0],atol=1e-5) or not np.allclose(rotation@rotation.T,np.eye(3),atol=1e-5):
                raise RuntimeError('Marker-up/unit-frame verification failed.')
            markers[name]=world[3,:3].tolist()
    return {'method':'Recovered TXT3 whole-map .01 scale / upright spawn frames / +.85m clearance',
            'width_before':width,'width_after_m':new_width,'mesh_count':len(meshes),
            'markers':markers,'game_tested_this_build':False}

def tb151_extended_path(value, windows=None):
    """Use Windows extended-length filesystem paths only at the ZIP boundary.

    No registry edits or global pathlib/shutil monkeypatches. ZIP member names
    remain relative and portable. UNC shares and already-prefixed paths work.
    """
    import os, ntpath
    value = os.fspath(value)
    if windows is None:
        windows = os.name == 'nt'
    if not windows:
        return value
    if value.startswith('\\\\?\\'):
        return value
    value = ntpath.normpath(ntpath.abspath(value))
    if value.startswith('\\\\'):
        return '\\\\?\\UNC\\' + value[2:]
    return '\\\\?\\' + value


def zip_ac_package(root):
    import shutil,zipfile
    root=Path(tb151_extended_path(root));report=json.loads((root/'PACKAGE_REPORT.json').read_text(encoding='utf-8'))
    project=tb048_project(report)
    install=(root/'INSTALL_AFTER_KN5').resolve();model=Path(tb151_extended_path(report['required_kn5'])).resolve()
    if not model.is_relative_to(install):raise RuntimeError('KN5 path is outside this generated package.')
    if not model.is_file():raise RuntimeError('Save town.kn5 from ksEditor into the instructed track folder first.')
    # All binary changes are in memory, then written to a NEW corrected track only.
    original=model.read_bytes();data=bytearray(original)
    repair=baseline_normalize_kn5(data,report.get('expected_width_m'))
    token=datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid4().hex[:6]
    output=root/('CORRECTED_'+token);tree=output/'content'/'tracks'
    track=tree/(project['slug']+'_'+TB_TAG+'_metres_'+token.lower());track.mkdir(parents=True,exist_ok=False)
    for folder in ('data','ui'):
        source=model.parent/folder
        if not source.is_dir():raise RuntimeError('Missing track configuration: '+str(source))
        if any(p.is_symlink() for p in source.rglob('*')):raise RuntimeError('Unexpected symbolic link in track inputs.')
        shutil.copytree(source,track/folder)
    with (track/'town.kn5').open('xb') as stream:stream.write(data)
    if hashlib.sha256((track/'town.kn5').read_bytes()).digest()!=hashlib.sha256(data).digest():
        raise RuntimeError('Corrected KN5 read-back failed.')
    if hashlib.sha256(model.read_bytes()).digest()!=hashlib.sha256(original).digest():
        raise RuntimeError('Source KN5 changed during packaging; stopped.')
    (track/'models.ini').write_text('[MODEL_0]\nFILE=town.kn5\nPOSITION=0,0,0\nROTATION=0,0,0\n',encoding='utf-8')
    ui_path=track/'ui'/'ui_track.json';ui=json.loads(ui_path.read_text(encoding='utf-8-sig'))
    ui['name']=project['name']+' — TownBuilder '+TB_VERSION+' '+token[-6:];ui['city']=project['name'];ui['version']=TB_VERSION+'-portable-metres'
    ui_path.write_text(json.dumps(ui,indent=2),encoding='utf-8')
    if report.get('include_minimap'):
        for filename in ('map.png','MINIMAP.json'):
            source=model.parent/filename
            if not source.is_file():raise RuntimeError('Missing minimap asset: '+str(source))
            shutil.copyfile(source,track/filename)
        appfolder=output/'apps'/'python'/'TownBuilderMap046';(appfolder/'maps').mkdir(parents=True)
        (appfolder/'TownBuilderMap046.py').write_text(tb046_app_source(),encoding='utf-8')
        shutil.copyfile(track/'MINIMAP.json',appfolder/'maps'/(track.name+'.json'))
        (output/'MINIMAP_SETUP.txt').write_text('Enable TownBuilderMap046 in Content Manager Settings > Assetto Corsa > Apps. Open it from the in-game right-hand apps bar. Drag title to move; +/- zoom; Follow / Whole toggles centring. If CM installs only content, merge this folder apps into the AC root alongside content. App runtime not assistant-tested.',encoding='utf-8')
    path=output/('TownBuilder_'+project['slug']+'_'+TB_TAG+'_metres_'+token+'.zip')
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        for base in (output/'content',output/'apps'):
            if base.is_dir():
                for file in sorted(base.rglob('*')):
                    if file.is_file():archive.write(file,file.relative_to(output).as_posix())
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:raise RuntimeError('Install ZIP failed its CRC check.')
    repair.update({'source_kn5':str(model),'source_sha256':hashlib.sha256(original).hexdigest(),
                   'corrected_kn5':str(track/'town.kn5'),'install_zip':str(path),
                   'warning':'Use corrected ZIP only. Original KN5/installed tracks untouched. New game test required.'})
    (output/'BASELINE_REPAIR_REPORT.json').write_text(json.dumps(repair,indent=2),encoding='utf-8')
    print(json.dumps(repair,indent=2),flush=True)
    return str(path)

class TB04_OT_zip(bpy.types.Operator):
    bl_idname='tb04.zip';bl_label='Build Metres-Corrected Install ZIP'
    def execute(self,context):
        root=context.scene.get('tb04_last_package','')
        if not root:self.report({'ERROR'},'Prepare an AC source package first.');return {'CANCELLED'}
        try:
            path=bpy.app.driver_namespace['townbuilder_ac_zip'](root)
            self.report({'INFO'},'Install ZIP created. Drag it into Content Manager: '+path);return {'FINISHED'}
        except Exception as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}

class TB048_OT_pc_settings(bpy.types.Operator):
    bl_idname='tb048.pc_settings';bl_label='PC Settings'
    action:EnumProperty(items=[('SAVE','Save PC settings',''),('LOAD','Load PC settings','')],default='SAVE')
    def execute(self,context):
        try:
            if self.action=='SAVE':
                bpy.app.driver_namespace['tb048_save_pc'](context.scene)
                self.report({'INFO'},'PC paths saved in this Blender user profile, not in the shareable tool folder.')
            else:
                found=bpy.app.driver_namespace['tb048_load_pc'](context.scene)
                self.report({'INFO'},'PC paths loaded.' if found else 'No saved PC paths yet. Choose your paths, then Save.')
            return {'FINISHED'}
        except Exception as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}

class TB048_PT_setup(bpy.types.Panel):
    bl_label='TownBuilder '+TB_VERSION+' — This PC Setup';bl_idname='TB048_PT_setup';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='TownBuilder';bl_order=0
    def draw(self,context):
        layout=self.layout
        layout.prop(context.scene.tb048,'cache',text='Output / source cache root')
        layout.prop(context.scene.tb04,'editor')
        row=layout.row()
        row.operator('tb048.pc_settings',text='Save PC Settings').action='SAVE'
        row.operator('tb048.pc_settings',text='Load PC Settings').action='LOAD'
        layout.label(text='Paths stay in this Blender user profile, not the tool ZIP.')
        layout.label(text='Windows AC + ksEditor required for final conversion.')

class TB04_PT_export(bpy.types.Panel):
    bl_label='TownBuilder '+TB_VERSION+' — AC Export + Metres Fix';bl_idname='TB04_PT_export';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='TownBuilder';bl_order=2
    def draw(self,context):
        layout=self.layout;settings=context.scene.tb04
        project=json.loads(context.scene.get('tb048_project','null'))
        layout.label(text='Project: '+(project['name'] if project else 'Generate a location first'))
        for key in ('texture_size','heading'):layout.prop(settings,key)
        layout.label(text='Prepare bakes on CPU; may take several minutes.')
        layout.operator('tb04.package');layout.operator('tb04.folder');layout.operator('tb04.editor')
        layout.operator('tb04.zip',text='Build Metres-Corrected Install ZIP')
        layout.label(text='Manual ksEditor material check + KN5 save required.')

bpy.app.driver_namespace['townbuilder_ac_package']=prepare_ac_package
bpy.app.driver_namespace['townbuilder_ac_zip']=zip_ac_package
if not hasattr(bpy.types.Scene,'tb04'):
    for cls in (TB04_Settings,TB04_OT_package,TB04_OT_editor,TB04_OT_folder,TB04_OT_zip):bpy.utils.register_class(cls)
    bpy.types.Scene.tb04=PointerProperty(type=TB04_Settings)
bpy.utils.register_class(TB04_PT_export)
bpy.app.driver_namespace['tb048_save_pc']=tb048_save_pc
bpy.app.driver_namespace['tb048_load_pc']=tb048_load_pc
if not hasattr(bpy.types,'TB048_OT_pc_settings'):bpy.utils.register_class(TB048_OT_pc_settings)
bpy.utils.register_class(TB048_PT_setup)
if getattr(bpy.context, 'scene', None) is not None and not bpy.context.scene.get('tb2_output'):
    try:tb048_load_pc(bpy.context.scene)
    except Exception as exc:print('TownBuilder: saved PC paths not loaded; set them in This PC Setup: '+str(exc))
print('TownBuilder '+TB_VERSION+' portable TEST ready. Automatic terrain catalog/identify/provider fallback; strict height/area validation; optional mixed-detail fallback OFF. No location-specific source IDs or earlier files required. Foundation appearance and normalization unchanged.')