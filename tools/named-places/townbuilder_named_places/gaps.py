"""Conservative missing-building proposals. Metres; no town-specific templates."""
import math
from . import core as g, matching as m, presentation

BUILT_AMENITIES={'restaurant','fast_food','cafe','pub','bar','bank','pharmacy','police',
    'fire_station','post_office','townhall','library','community_centre','clinic',
    'hospital','dentist','doctors','veterinary','cinema','theatre','place_of_worship','fuel'}
ROADS={'motorway','trunk','primary','secondary','tertiary','residential','unclassified',
       'service','living_street','primary_link','secondary_link','tertiary_link'}


def shell_needed(place):
    t=place.get('tags',{})
    if place.get('lifecycle','mapped_current_unverified')!='mapped_current_unverified': return False
    return bool(t.get('building') not in (None,'no') or
        (t.get('amenity') in ('school','college','university','kindergarten') and place.get('source_buildings')) or
        (t.get('shop') and t['shop'] not in ('vacant','no')) or
        t.get('office') or t.get('craft') or t.get('healthcare') or t.get('club') or
        t.get('amenity') in BUILT_AMENITIES or t.get('tourism') in ('hotel','motel','museum','hostel'))


def poly(ring): return {'polygons':[{'outer':ring,'holes':[]}]}


def rectangle(point,tangent,lo,hi,depth):
    nx,ny=-tangent[1],tangent[0]
    return [(point[0]+tangent[0]*u+nx*v,point[1]+tangent[1]*u+ny*v)
            for u,v in ((lo,-depth/2),(hi,-depth/2),(hi,depth/2),(lo,depth/2))]


def road_context(records,origin):
    segments=[]
    for record in records.values():
        t=record.get('tags',{})
        if record.get('type')!='way' or t.get('highway') not in ROADS: continue
        if t.get('bridge') not in (None,'no') or t.get('tunnel') not in (None,'no'): continue
        try: width=float(t.get('width','').split()[0])
        except (ValueError,IndexError): width=5. if t['highway']=='service' else 8.
        width=max(2.,min(30.,width))
        for ia,ib in zip(record.get('nodes',[]),record.get('nodes',[])[1:]):
            a,b=records.get(('node',ia)),records.get(('node',ib))
            if a is None or b is None: continue
            a=g.project_xy(a['lon'],a['lat'],origin);b=g.project_xy(b['lon'],b['lat'],origin)
            dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
            if length<.1: continue
            tangent=(dx/length,dy/length)
            if tangent[0]<-1e-8 or (abs(tangent[0])<1e-8 and tangent[1]<0):
                tangent=(-tangent[0],-tangent[1]);a,b=b,a
            segments.append({'a':a,'b':b,'tangent':tangent,'length':length,
                'id':g.source_id(record),'highway':t['highway'],
                'blocker':poly(rectangle(a,tangent,0,length,width+1.))})
    return segments


def closest_road(point,roads):
    choices=[]
    for road in roads:
        a=road['a'];tx,ty=road['tangent']
        along=max(0.,min(road['length'],(point[0]-a[0])*tx+(point[1]-a[1])*ty))
        q=(a[0]+along*tx,a[1]+along*ty)
        distance=math.dist(point,q)
        if distance<=45 and road['highway']!='service':
            side=(point[0]-a[0])*(-ty)+(point[1]-a[1])*tx
            choices.append((distance,road['id'],road,1 if side>=0 else -1))
    if not choices: return None
    return min(choices,key=lambda x:(x[0],x[1]))


def split_halfplane(ring,a,b):
    inside=[];outside=[]
    if not ring: return inside,outside
    previous=ring[-1];dp=g.cross(a,b,previous)
    for current in ring:
        dc=g.cross(a,b,current)
        if (dp>=-g.EPS)!=(dc>=-g.EPS):
            f=dp/(dp-dc)
            hit=(previous[0]+f*(current[0]-previous[0]),previous[1]+f*(current[1]-previous[1]))
            inside.append(hit);outside.append(hit)
        (inside if dc>=-g.EPS else outside).append(current)
        previous,dp=current,dc
    return inside,outside


def clean(ring):
    result=[]
    for p in ring:
        if not result or math.dist(p,result[-1])>1e-6: result.append(tuple(p))
    if len(result)>1 and math.dist(result[0],result[-1])<=1e-6: result.pop()
    if len(result)<3 or abs(g.signed_area(result))<.02: return []
    if g.signed_area(result)<0: result.reverse()
    return result


def subtract_convex(subject,clip):
    """Non-overlapping convex pieces of subject minus a convex CCW blocker."""
    clip=clean(clip);remainder=subject;result=[]
    if not clip: return [subject]
    for a,b in g.edges(clip):
        remainder,outside=split_halfplane(remainder,a,b)
        outside=clean(outside);remainder=clean(remainder)
        if outside: result.append(outside)
        if not remainder: break
    return result


def shape_parts(shape):
    parts=[]
    for polygon in shape['polygons']:
        pieces=[clean(t) for t in m.triangulate(polygon['outer'])]
        for hole in polygon['holes']:
            for tri in m.triangulate(hole):
                pieces=[p for piece in pieces for p in subtract_convex(piece,tri)]
        parts.extend(p for p in pieces if p)
    return parts


def bounds_ring(ring):
    return (min(p[0] for p in ring),min(p[1] for p in ring),max(p[0] for p in ring),max(p[1] for p in ring))


class Blockers:
    def __init__(self,shapes):
        self.cells={}
        self.items=[]
        for shape in shapes:
            for ring in shape_parts(shape):
                box=bounds_ring(ring);i=len(self.items);self.items.append((box,ring))
                for cell in self.keys(box): self.cells.setdefault(cell,[]).append(i)

    @staticmethod
    def keys(box):
        for x in range(math.floor(box[0]/32),math.floor(box[2]/32)+1):
            for y in range(math.floor(box[1]/32),math.floor(box[3]/32)+1): yield x,y

    def nearby(self,ring):
        box=bounds_ring(ring)
        indices={i for key in self.keys(box) for i in self.cells.get(key,[])}
        return [self.items[i][1] for i in sorted(indices) if m.bounds_overlap(box,self.items[i][0])]

    def trim(self,parts):
        result=[]
        for part in parts:
            pieces=[part]
            for blocker in self.nearby(part):
                pieces=[p for piece in pieces for p in subtract_convex(piece,blocker)]
                if len(pieces)>400: raise g.GeometryError('Too many clipped pieces; inspect manually')
                if not pieces: break
            result.extend(pieces)
            if len(result)>800: raise g.GeometryError('Infill exceeds bounded geometry complexity')
        return result


def total_area(parts): return sum(abs(g.signed_area(p)) for p in parts)


def plan(inventory,existing,roads,radius,*,depth=12.,width=9.,strip_gap=26.,extra_blockers=(),seen_ids=()):
    """Source footprints first; inferred contiguous street-aligned chunks second.

    Inferred chunks are a preview proposal, never asserted tenancy boundaries.
    Existing roofs, roads and already planned chunks are subtracted, not replaced.
    """
    if not all(math.isfinite(v) and v>0 for v in (radius,depth,width,strip_gap)):
        raise ValueError('Invalid infill dimensions')
    existing_shapes=[v['footprint'] for v in existing.values()]
    fixed=Blockers(existing_shapes+[r['blocker'] for r in roads]+list(extra_blockers))
    known=Blockers(existing_shapes)
    candidates=[];notes=[];by_building={};points=[];seen_ids=set(seen_ids)
    for place in inventory['places']:
        if not shell_needed(place): continue
        if place['id'] in seen_ids:
            notes.append({'name':place['name'],'status':'Existing owned infill retained'});continue
        point,_=presentation.anchor(place['geometry'])
        bids=[b for b in place.get('source_buildings',[]) if b in inventory['building_footprints']]
        if not bids and any(g.contains(point,s)!='outside' for s in existing_shapes):
            notes.append({'name':place['name'],'status':'Existing building retained'});continue
        if bids:
            for bid in bids:
                entry=by_building.setdefault(bid,{'source':bid,'places':[],'shape':inventory['building_footprints'][bid]})
                entry['places'].append(place)
        elif 'point' in place['geometry']:
            points.append({'place':place,'point':point,'road':closest_road(point,roads)})
        else:
            notes.append({'name':place['name'],'status':'Site/area without a building footprint; no entire-site extrusion'})
    for bid,entry in sorted(by_building.items()):
        shape=entry['shape'];parts=shape_parts(shape)
        original=total_area(parts);missing=known.trim(parts)
        if total_area(missing)<max(2.,original*.12):
            notes.append({'source':bid,'status':'Existing footprint coverage retained'});continue
        candidates.append({'key':bid,'names':[p['name'] for p in entry['places']],
            'source_ids':[p['id'] for p in entry['places']],'parts':parts,
            'basis':'Mapped footprint; simple inferred height/flat roof','inferred_outline':False})
    # Join only nearby, same-side pins sharing an aligned mapped frontage.
    # Midpoint cuts make touching chunks, not invented alleys. Different road
    # frontages can meet at corners; no whole-block hull or forced L is generated.
    for i,item in enumerate(points):
        point=item['point'];road=item['road'];tangent=road[2]['tangent'] if road else (1.,0.)
        lo,hi=-width/2,width/2;neighbours=[]
        if road:
            for j,other in enumerate(points):
                if i==j or not other['road']: continue
                other_road=other['road']
                if road[1]!=other_road[1] or road[3]!=other_road[3]: continue
                if sum(a*b for a,b in zip(tangent,other_road[2]['tangent']))<.97: continue
                dx,dy=other['point'][0]-point[0],other['point'][1]-point[1]
                along=dx*tangent[0]+dy*tangent[1]
                across=-dx*tangent[1]+dy*tangent[0]
                if abs(across)<=min(depth*.45,5.) and .5<abs(along)<=strip_gap:
                    neighbours.append(along)
            behind=[v for v in neighbours if v<0];ahead=[v for v in neighbours if v>0]
            if behind: lo=max(behind)/2
            if ahead: hi=min(ahead)/2
        candidates.append({'key':item['place']['id'],'names':[item['place']['name']],
            'source_ids':[item['place']['id']],'parts':[rectangle(point,tangent,lo,hi,depth)],
            'basis':('Inferred strip section from nearby same-frontage shop points; NOT a surveyed shell/tenancy' if neighbours else
                     'Inferred box from mapped point; dimensions/orientation NOT surveyed'),
            'inferred_outline':True})
    proposals=[];occupied=[]
    for candidate in candidates:
        try:
            original=total_area(candidate['parts'])
            parts=fixed.trim(candidate['parts'])
            if occupied: parts=Blockers([poly(r) for r in occupied]).trim(parts)
            # Clip to the actual map square; never extend placeholders off-map.
            square=[(-radius,-radius),(radius,-radius),(radius,radius),(-radius,radius)]
            parts=[clean(m.clip_convex(p,square)) for p in parts]
            parts=[p for p in parts if p and abs(g.signed_area(p))>=.5]
            remaining=total_area(parts)
            if remaining<max(3.,original*.15):
                notes.append({'names':candidate['names'],'status':'Too little safe space after road/building clearance'});continue
            candidate['parts']=parts
            candidate['area_m2']=remaining
            proposals.append(candidate);occupied.extend(parts)
        except g.GeometryError as exc:
            notes.append({'names':candidate['names'],'status':'Geometry needs review','reason':str(exc)})
    return {'proposals':proposals,'notes':notes,
            'inferred_count':sum(p['inferred_outline'] for p in proposals),
            'mapped_count':sum(not p['inferred_outline'] for p in proposals)}


def mesh(parts,ground,height=4.):
    """Flat-roof neutral prism chunks; coplanar cuts have zero walking gap."""
    if not math.isfinite(height) or not 2<=height<=30: raise ValueError('Invalid placeholder height')
    samples=[ground(p) for ring in parts for p in ring]
    if not samples or any(v is None or not math.isfinite(v) for v in samples):
        raise g.GeometryError('Missing actual ground hit; no floating placeholder built')
    if max(samples)-min(samples)>3.:
        raise g.GeometryError('Ground varies by over 3 m; slope requires review')
    low=min(samples)-.15;top=max(samples)+height
    vertices=[];faces=[]
    for ring in parts:
        n=len(ring);offset=len(vertices)
        vertices.extend((x,y,z) for z in (low,top) for x,y in ring)
        faces.append(tuple(offset+i for i in reversed(range(n))))
        faces.append(tuple(offset+n+i for i in range(n)))
        faces.extend((offset+i,offset+(i+1)%n,offset+n+(i+1)%n,offset+n+i) for i in range(n))
    if sum((len(f)-2)*3 for f in faces)>48000: raise g.GeometryError('Placeholder exceeds export corner budget')
    return vertices,faces