"""Scene-tree geometry math. No Blender API or file operations."""
import numpy as np
from collections import defaultdict

def reduce_tree(points,triangles,materials,vertex_uv):
    points=np.asarray(points,dtype=float)
    triangles=np.asarray(triangles,dtype=np.int32)
    materials=np.asarray(materials,dtype=np.int32)
    vertex_uv=np.asarray(vertex_uv,dtype=float)
    if points.shape!=(432,3) or triangles.shape!=(848,3):
        raise ValueError('Unsupported tree geometry: expected the current 432-vertex / 848-triangle TownBuilder tree.')
    if not np.isfinite(points).all() or not np.isfinite(vertex_uv).all():raise ValueError('Non-finite tree coordinates/UVs.')
    if triangles.min()<0 or triangles.max()>=len(points):raise ValueError('Invalid source tree indices.')
    if set(materials.tolist())!={0,1}:raise ValueError('Expected separate bark and foliage materials.')
    parent=np.arange(len(points))
    def find(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=int(parent[i])
        return i
    for face in triangles:
        for j in (1,2):parent[find(int(face[j]))]=find(int(face[0]))
    components=defaultdict(list)
    for i in range(len(points)):components[find(i)].append(i)
    if sorted(map(len,components.values()))!=[108]*4:raise ValueError('Expected one trunk and three separate foliage lobes.')
    parts=defaultdict(lambda:{'vertices':[],'faces':[],'uv':[]})
    component_materials=[]
    for ids in components.values():
        ids=np.asarray(ids,dtype=np.int32)
        member=np.zeros(len(points),dtype=bool);member[ids]=True
        mask=member[triangles].all(axis=1)
        mids=np.unique(materials[mask])
        if len(mids)!=1:raise ValueError('Mixed materials inside a tree component.')
        mid=int(mids[0]);component_materials.append(mid)
        levels=np.unique(points[ids,2])
        if len(levels)!=9:raise ValueError('Unsupported tree rings; tree may have been edited.')
        chosen=[]
        for level in levels[[8,4,0]]:
            ring=ids[points[ids,2]==level]
            if len(ring)!=12:raise ValueError('Unsupported ring size.')
            center=points[ring,:2].mean(axis=0)
            angles=np.arctan2(points[ring,1]-center[1],points[ring,0]-center[0])
            selected=[]
            for target in np.arange(6)*2*np.pi/6:
                difference=np.arctan2(np.sin(angles-target),np.cos(angles-target))
                selected.append(int(ring[np.argmin(np.abs(difference))]))
            if len(set(selected))!=6:raise ValueError('Could not sample a tree ring reliably.')
            chosen.extend(selected)
        chosen=np.asarray(chosen,dtype=np.int32);vertices=points[chosen]
        faces=[]
        for ring in range(2):
            for side in range(6):
                a=ring*6+side;b=ring*6+(side+1)%6;c=b+6;d=a+6
                faces.extend([[a,b,c],[a,c,d]])
        for base in (0,12):
            for j in range(1,5):faces.append([base,base+j,base+j+1])
        faces=np.asarray(faces,dtype=np.int32)
        p=vertices[faces];normal=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
        outward=np.sum(normal*(p.mean(axis=1)-vertices.mean(axis=0)),axis=1)
        if np.any(np.abs(outward)<=1e-16):raise ValueError('Degenerate reduced tree surface.')
        flip=outward<0;faces[flip]=faces[flip][:,[0,2,1]]
        target=parts[mid];offset=len(target['vertices'])
        target['vertices'].extend(vertices.tolist());target['faces'].extend((faces+offset).tolist());target['uv'].extend(vertex_uv[chosen].tolist())
    if sorted(component_materials)!=[0,1,1,1]:raise ValueError('Expected one bark and three foliage components.')
    result={mid:{k:np.asarray(v,dtype=np.int32 if k=='faces' else float) for k,v in part.items()} for mid,part in parts.items()}
    if sum(len(p['faces']) for p in result.values())!=128:raise ValueError('Reduced tree count mismatch.')
    return result

def world_vertices(vertices,matrix):
    matrix=np.asarray(matrix,dtype=float)
    if matrix.shape!=(4,4) or not np.isfinite(matrix).all() or not np.allclose(matrix[3],[0,0,0,1]):raise ValueError('Invalid tree transform.')
    if np.linalg.det(matrix[:3,:3])<=1e-12:raise ValueError('Mirrored or singular tree transform is not supported.')
    return np.asarray(vertices)@matrix[:3,:3].T+matrix[:3,3]

def chunks(entries,budget=48000):
    batch=[];corners=0
    for entry in entries:
        n=len(entry[1]['faces'])*3
        if n>budget:raise ValueError('One reduced tree part exceeds the batch budget.')
        if batch and corners+n>budget:yield batch;batch=[];corners=0
        batch.append(entry);corners+=n
    if batch:yield batch