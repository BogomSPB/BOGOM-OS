# SPDX-License-Identifier: AGPL-3.0-only
"""Геометрия из компактного плана. Одна и та же сетка для частиц и OBJ."""
from math import sin,cos,pi,sqrt,radians
import bisect,json,random,struct,sys
from pathlib import Path
from functools import lru_cache

@lru_cache(maxsize=32)
def solid(kind):
    pts=[];faces=[]
    def ring(row):
        start=len(pts)
        pts.extend(row)
        n=len(row)
        if start:
            for j in range(n):
                a=start+j;b=start+(j+1)%n
                faces.extend(((a-n,a,b),(a-n,b,b-n)))
    def caps(n):
        low=len(pts);top=low-n
        pts.extend([(0,pts[0][1],0),(0,pts[-1][1],0)])
        for i in range(n):
            j=(i+1)%n
            faces.extend(((low,i,j),(low+1,top+j,top+i)))
    def circle(n,h,r):
        ring([(cos(2*pi*i/n)*r,h,sin(2*pi*i/n)*r) for i in range(n)])
    if kind.startswith('profile/'):
        values=list(map(int,kind.split('/')[1:]))
        if not 2<=len(values)<=32 or not all(1<=x<=100 for x in values):
            raise ValueError('Неверный профиль')
        for j,r in enumerate(values):circle(32,2*j/(len(values)-1)-1,r/max(values))
        caps(32)
    elif kind=='box':
        for y in (-1,1):ring([(-1,y,-1),(1,y,-1),(1,y,1),(-1,y,1)])
        caps(4)
    elif kind=='ball':
        n=20
        for j in range(1,12):
            a=pi*j/12-pi/2
            circle(n,sin(a),cos(a))
        caps(n)
        pts[-2:]=[(0,-1,0),(0,1,0)]
    elif kind=='ring':
        n=32
        for i in range(10):
            a=2*pi*i/10
            circle(n,sin(a),.8+.2*cos(a))
        for j in range(n):
            k=(j+1)%n
            faces.extend(((9*n+j,j,k),(9*n+j,k,9*n+k)))
    elif kind in ('star','heart'):
        n=10 if kind=='star' else 48
        xy=[]
        for i in range(n):
            t=2*pi*i/n
            if kind=='star':
                r=.45 if i%2 else 1
                xy.append((r*sin(t),r*cos(t)))
            else:xy.append((sin(t)**3,(13*cos(t)-5*cos(2*t)-2*cos(3*t)-cos(4*t))/17))
        for y in (-1,1):ring([(x,y,-z) for x,z in xy])
        caps(n)
    elif kind in ('cone','pyramid','tube','diamond','trunk'):
        n={'pyramid':4,'diamond':6}.get(kind,24)
        circle(n,-1,.012 if kind=='diamond' else 1)
        if kind=='diamond':circle(n,0,1)
        circle(n,1,1 if kind=='tube' else .68 if kind=='trunk' else .012)
        caps(n)
    else:
        w=json.loads(Path(__file__).with_name('profiles.json').read_bytes())[kind]
        n=36
        for j in range(34):
            h=j/33;u=h*11;i=min(10,int(u))
            def cell(b):
                a=b*12+i
                return w[a]+(w[a+1]-w[a])*(u-i)
            row=[]
            for k in range(n):
                t=2*pi*k/n
                r=max(.025,cell(0)+cell(3)*cos(6*t)+cell(5)*sin(2*t))
                row.append((r*cos(t),2*h-1,r*sin(t)))
            ring(row)
        caps(n)
    return pts,faces

def build(parts):
    if not 1<=len(parts)<=96:raise ValueError('Число частей')
    pts=[];faces=[]
    for kind,x,y,z,w,h,d,ax,ay,az in parts:
        source,tris=solid(kind)
        start=len(pts)
        a,b,c=map(radians,(ax,ay,az))
        for u,v,t in source:
            u*=w;v*=h;t*=d
            v,t=v*cos(a)-t*sin(a),v*sin(a)+t*cos(a)
            u,t=u*cos(b)+t*sin(b),t*cos(b)-u*sin(b)
            u,v=u*cos(c)-v*sin(c),v*cos(c)+u*sin(c)
            pts.append((u+x,v+y,t+z))
        faces.extend((i+start,j+start,k+start) for i,j,k in tris)
    return pts,faces

def mesh(parts):
    pts,faces=build(parts)
    bounds=[(min(q),max(q)) for q in zip(*pts)]
    mid=[(a+b)/2 for a,b in bounds]
    scale=min(2.06/max(.001,b-a) for a,b in bounds)
    return [tuple((a-b)*scale for a,b in zip(pt,mid)) for pt in pts],faces

def write_obj(parts,folder):
    import tempfile,os
    pts,faces=mesh(parts)
    folder=Path(folder)
    folder.mkdir(exist_ok=True,parents=True,mode=0o700)
    with tempfile.NamedTemporaryFile('w',dir=folder,prefix='BOGOM-',suffix='.obj',delete=False) as f:
        f.write('# BOGOM Text3D\no Form\n')
        for p in pts:f.write('v %.7f %.7f %.7f\n'%p)
        for i,j,k in faces:f.write(f'f {i+1} {j+1} {k+1}\n')
        return Path(f.name)

def dust(parts,seed):
    pts,faces=mesh(parts)
    rng=random.Random(seed)
    triangles=[];dist=[];total=0
    for i,j,k in faces:
        x,y,z=pts[i];a,b,c=pts[j];u,v,w=pts[k]
        a-=x;b-=y;c-=z;u-=x;v-=y;w-=z
        l,m,n=b*w-c*v,c*u-a*w,a*v-b*u
        area=sqrt(l*l+m*m+n*n)
        if area<1e-12:continue
        total+=area
        dist.append(total)
        triangles.append((x,y,z,a,b,c,u,v,w,l/area,m/area,n/area))
    pack=struct.Struct('<8f').pack_into
    out=bytearray(65536*32)
    for i in range(65536):
        x,y,z,a,b,c,u,v,w,l,m,n=triangles[bisect.bisect(dist,rng.random()*total)]
        r=sqrt(rng.random());s=r*rng.random();r-=s
        pack(out,32*i,x+a*r+u*s,y+b*r+v*s,z+c*r+w*s,2,l,m,n,rng.random())
    return out

if __name__=='__main__':
    data=json.loads(sys.stdin.buffer.readline(65536))
    sys.stdout.buffer.write(dust(data['parts'],data['seed']))
