"""Connected-junction placement and actual road-mesh width fitting (no bpy)."""
import copy
import math
import re
from . import planner

VERSION='0.2.2'


def normalize_candidate(feature,network):
    """Validate this scan's dictionary; never read stored previews or scene output.

    Older producer code lacked source_node. Its stable OSM feature identifier
    still names the node. Use that ONLY after verifying membership in the fresh
    network/way. Never guess a nearby geographic node.
    """
    if not isinstance(feature,dict):
        raise ValueError('Candidate is not a dictionary')
    f=copy.deepcopy(feature)
    for key in ('id','kind','way','center','travel','width','width_basis'):
        if key not in f:
            raise ValueError('Candidate schema missing '+key)
    if f['kind'] not in ('stop','give_way','zebra'):
        raise ValueError('Unsupported candidate kind')
    if type(f['way']) is not int or f['way'] not in network.ways:
        raise ValueError('Candidate way is absent from this scan road context')
    wid=f['way']
    if not isinstance(f['id'],str):
        raise ValueError('Candidate identifier must be text')
    match=re.fullmatch(r'osm_node_(\d+)|zebra_(\d+)|roundabout_(\d+)_(\d+)',f['id'])
    identifier_node=None
    if match:
        identifier_node=int(match[1] or match[2] or match[4])
        if match[3] and int(match[3])!=wid:
            raise ValueError('Candidate identifier and way disagree')
    if 'source_node' not in f:
        if identifier_node is None:
            raise ValueError('Candidate missing source_node and no unambiguous OSM identifier')
        f['source_node']=identifier_node
        f['schema_note']='source_node supplied from verified OSM candidate ID in this scan'
    nid=f['source_node']
    if type(nid) is not int or nid not in network.points or nid not in network.ways[wid]['nodes']:
        raise ValueError('Candidate source_node is not a node of its current mapped road')
    if identifier_node is not None and nid!=identifier_node:
        raise ValueError('Candidate source_node conflicts with its OSM identifier')
    if f['id'].startswith('roundabout_') and nid not in (network.ways[wid]['nodes'][0],network.ways[wid]['nodes'][-1]):
        raise ValueError('Roundabout candidate is not at an approach endpoint')
    for key in ('center','travel'):
        values=f[key]
        if not isinstance(values,(list,tuple)) or len(values)!=2 or any(
                isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in values):
            raise ValueError('Invalid candidate '+key)
    if abs(math.hypot(*f['travel'])-1)>1e-5:
        raise ValueError('Candidate travel vector is not unit length')
    tags=network.ways[wid].get('tags',{})
    f['road_tags']=tags
    f['left_half']=f['kind']!='zebra' and tags.get('oneway') not in ('yes','1','true','-1')
    if f['kind']!='zebra':
        forward=planner.tangent(network.ways[wid]['nodes'],nid,network.points)
        direction='forward' if dot(forward,f['travel'])>0 else 'backward'
        if tags.get('oneway') in ('yes','1','true') and direction=='backward' or tags.get('oneway')=='-1' and direction=='forward':
            raise ValueError('Candidate travel conflicts with mapped one-way direction')
        f['lane_direction']=direction
    f['candidate_schema']=2
    return f


def unit(a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    length=math.hypot(dx,dy)
    if length<.05:
        raise ValueError('Degenerate road segment')
    return dx/length,dy/length


def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]


class Network:
    def __init__(self,data,project):
        self.points={n['id']:planner.source.xy(n,project) for n in data['roads'] if n['type']=='node'}
        self.ways={w['id']:w for w in data['roads'] if w['type']=='way' and planner.eligible(w.get('tags',{}))}
        self.graph={}
        self.edgeways={}
        self.ring=set()
        for wid,w in self.ways.items():
            if w.get('tags',{}).get('junction')=='roundabout':
                self.ring.update(w['nodes'])
            for a,b in zip(w['nodes'],w['nodes'][1:]):
                if math.dist(self.points[a],self.points[b])<.05:
                    continue
                self.graph.setdefault(a,set()).add(b)
                self.graph.setdefault(b,set()).add(a)
                self.edgeways.setdefault(frozenset((a,b)),set()).add(wid)

    def target(self,feature):
        """Follow the explicitly chosen approach; never jump to a nearby street."""
        nid=feature['source_node']
        if feature['id'].startswith('roundabout_'):
            w=self.ways[feature['way']]
            ids=w['nodes']
            return nid,ids[1] if ids[0]==nid else ids[-2],0.
        current=nid
        travel=feature['travel']
        choices=[]
        for other in self.graph.get(current,()):
            score=dot(unit(self.points[current],self.points[other]),travel)
            if score>.45:
                choices.append((score,other))
        choices.sort(reverse=True)
        if not choices or len(choices)>1 and choices[0][0]-choices[1][0]<.2:
            raise ValueError('Control travel has no unique connected forward approach')
        previous,current=current,choices[0][1]
        distance=math.dist(self.points[previous],self.points[current])
        visited={nid}
        while distance<=100:
            if current in visited:
                raise ValueError('Approach loops before a junction')
            visited.add(current)
            if current in self.ring or len(self.graph.get(current,()))>=3:
                return current,previous,distance
            options=self.graph.get(current,set())-{previous}
            if len(options)!=1:
                break
            nxt=next(iter(options))
            distance+=math.dist(self.points[current],self.points[nxt])
            previous,current=current,nxt
        raise ValueError('No connected junction within 100 m in mapped travel direction; no guessed line')

    def backpath(self,junction,previous):
        ids=[junction,previous]
        distance=math.dist(self.points[junction],self.points[previous])
        while distance<100:
            last,current=ids[-2:]
            options=self.graph.get(current,set())-{last}
            # Stop at any other junction: do not fit across it.
            if len(options)!=1:
                break
            nxt=next(iter(options))
            if nxt in ids:
                break
            ids.append(nxt)
            distance+=math.dist(self.points[current],self.points[nxt])
        return [self.points[n] for n in ids]

    def road_tags(self,a,b):
        ids=self.edgeways.get(frozenset((a,b)),set())
        return [self.ways[wid].get('tags',{}) for wid in ids]


def along(path,distance):
    """Walk backwards from the junction along bends; return forward travel tangent."""
    walked=0.
    for a,b in zip(path,path[1:]):
        size=math.dist(a,b)
        if distance<=walked+size:
            f=(distance-walked)/size
            return (a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f),unit(b,a)
        walked+=size
    raise ValueError('Not enough connected approach length for road-mouth placement')


def cross_section(center,travel,height,max_reach=14):
    """First road-to-nonroad boundary each side; never jump a median/grass gap."""
    x,y=center
    lx,ly=-travel[1],travel[0]
    z=height(x,y)
    if z is None:
        raise ValueError('Mapped centreline not over road; no sideways snapping onto another carriageway')
    distances=[]
    for sign in (-1,1):
        last=0.
        found=False
        for i in range(1,math.ceil(max_reach/.1)+1):
            d=min(max_reach,i*.1)
            hit=height(x+sign*d*lx,y+sign*d*ly)
            if hit is None or abs(hit-z)>.7:
                low,high=last,d
                for _ in range(7):
                    mid=(low+high)/2
                    zz=height(x+sign*mid*lx,y+sign*mid*ly)
                    if zz is None or abs(zz-z)>.7:
                        high=mid
                    else:
                        low=mid
                distances.append(low)
                found=True
                break
            last=d
        if not found:
            raise ValueError('No unambiguous road edge within 14 m; junction/parking merge needs review')
    if not 2<=sum(distances)<=24 or min(distances)<.4:
        raise ValueError('Road cross-section is implausible or centreline hugs edge')
    return -distances[0],distances[1]


def incoming_span(low,high,feature):
    """OSM lane split when present; otherwise midpoint of ACTUAL road edges."""
    margin=.20
    if not feature['left_half']:
        span=(low+margin,high-margin)
        basis='full one-way carriageway (not half a two-way road)'
    else:
        proportion=.5
        tags=feature.get('road_tags',{})
        travel_key=feature.get('lane_direction')
        if travel_key:
            try:
                incoming=int(tags.get('lanes:'+travel_key,0))
                other=int(tags.get('lanes:'+('backward' if travel_key=='forward' else 'forward'),0))
                if incoming>0 and other>0:
                    proportion=incoming/(incoming+other)
            except (ValueError,TypeError):
                pass
        divider=high-(high-low)*proportion
        span=(divider+.10,high-margin)
        basis='incoming AU-left side; lane split estimated unless directional lane counts exist'
    if span[1]-span[0]<.8:
        raise ValueError('Fitted incoming road too narrow for line')
    return span,basis


def fit(feature,network,height,radius,setback=1.0):
    f=copy.deepcopy(feature)
    if f['kind']=='zebra':
        low,high=cross_section(f['center'],f['travel'],height)
        f['source_width_hint']={'width':f['width'],'basis':f['width_basis']}
        f['paint_span']=[low+.2,high-.2]
        f['width']=high-low
        f['width_basis']='actual contiguous road-mesh cross-section'
        f['placement']={'method':'actual contiguous road edges at mapped zebra node',
            'width_measured_m':high-low,'island_tag':f.get('tags',{}).get('crossing:island'),
            'note':'Each mapped carriageway fits separately; no stripes across a gap/median.'}
        # No moving real crossings along road just to make them fit.
        planner.tessellate(f,height,radius)
        return f
    junction,previous,source_distance=network.target(f)
    path=network.backpath(junction,previous)
    forward=unit(network.points[previous],network.points[junction])
    # Estimate where the crossing carriageway's near edge meets this approach.
    clearance=0.
    branch_evidence=[]
    for other in sorted(network.graph.get(junction,set())-{previous}):
        branch=unit(network.points[junction],network.points[other])
        sine=abs(forward[0]*branch[1]-forward[1]*branch[0])
        if sine<.3:
            continue
        tags=network.road_tags(junction,other)
        half=max((planner.width_for(t)[0]/2 for t in tags),default=3.5)
        basis='mapped/default crossing-road width'
        # Probe away from the road merge; if not measurable retain explicit estimate.
        a,b=network.points[junction],network.points[other]
        distance=min(math.dist(a,b)*.75,12.)
        q=(a[0]+branch[0]*distance,a[1]+branch[1]*distance)
        try:
            low,high=cross_section(q,branch,height)
            half=max(-low,high)
            basis='actual crossing-road mesh cross-section'
        except ValueError:
            pass
        extent=half/sine
        clearance=max(clearance,extent)
        branch_evidence.append({'node':other,'half_width_m':half,'basis':basis})
    if not branch_evidence or clearance>25:
        raise ValueError('Junction mouth ambiguous or too skewed; not placing at mapped sign instead')
    minimum=clearance+setback
    # Find stable approach width away from the merge; first successful cross-section.
    sections=[]
    for distance in (minimum+6,minimum+10,minimum+15):
        try:
            q,t=along(path,distance)
            low,high=cross_section(q,t,height)
            sections.append((high-low,low,high,distance))
        except ValueError:
            continue
    if not sections:
        raise ValueError('Cannot measure approach edges upstream of junction')
    _,stable_low,stable_high,measurement_distance=min(sections)
    failure='No full road-only paint fit near the connected junction mouth'
    # Try only a small extra upstream adjustment, never return to sign position.
    for shift in (0,.5,1,1.5,2):
        try:
            center,t=along(path,minimum+shift)
            low,high=cross_section(center,t,height)
            # Limit spill into a crossroad flare to measured upstream carriageway.
            low=max(low,stable_low)
            high=min(high,stable_high)
            span,basis=incoming_span(low,high,f)
            candidate=copy.deepcopy(f)
            candidate.update(center=list(center),travel=list(t),width=high-low,paint_span=list(span))
            candidate['source_width_hint']={'width':f['width'],'basis':f['width_basis']}
            candidate['width_basis']='actual road mesh, limited to upstream approach cross-section'
            candidate['placement']={'method':'connected junction mouth + actual road-mesh edge fitting',
                'junction_node':junction,'junction_xy':list(network.points[junction]),
                'control_to_junction_m':source_distance,'junction_setback_along_road_m':minimum+shift,
                'crossing_road_branches':branch_evidence,'road_span_m':[low,high],
                'incoming_span_basis':basis,'upstream_width_station_m':measurement_distance,
                'source_to_paint_m':math.dist(network.points[feature['source_node']],center),
                'review_required':True}
            planner.tessellate(candidate,height,radius)
            return candidate
        except ValueError as exc:
            failure=str(exc)
    raise ValueError(failure)


def fit_all(plan,data,project,height,radius,setback=1.0):
    network=Network(data,project)
    fitted=[]
    skipped=list(plan['skipped'])
    # Mapped controls precede inferred entries; deduplicate per incoming connected branch.
    used=set()
    for raw in sorted(plan['features'],key=lambda f:isinstance(f,dict) and str(f.get('id','')).startswith('roundabout_')):
        try:
            feature=normalize_candidate(raw,network)
            result=fit(feature,network,height,radius,setback)
            if feature['kind']!='zebra':
                j=result['placement']['junction_node']
                # Spatial proximity + heading avoids suppressing another approach on the same OSM way.
                duplicate=any(j==oldj and math.dist(result['center'],p)<8 and dot(result['travel'],t)>.8
                              for oldj,p,t in used)
                if duplicate:
                    raise ValueError('Duplicate inferred/mapped control on same fitted approach; mapped candidate preferred')
                used.add((j,tuple(result['center']),tuple(result['travel'])))
            fitted.append(result)
        except ValueError as exc:
            skipped.append({'id':raw.get('id','unknown') if isinstance(raw,dict) else 'unknown',
                'kind':raw.get('kind','unknown') if isinstance(raw,dict) else 'unknown','reason':str(exc)})
    return fitted,skipped