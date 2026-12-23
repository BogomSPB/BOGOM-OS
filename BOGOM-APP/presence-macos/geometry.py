"""Геометрия BOGOM. Только формулы, детерминированная выборка и стандартная библиотека."""
from math import sin,cos,pi,tau,sqrt
from random import Random
from pathlib import Path
import struct,sys,bisect

def start():
    global bones,surfaces
    bones=[(-1,0,0,.017,0.,0.,0.,1.8,0.,0.,0.,0.)]
    surfaces=[]

def link(parent,role,end,phase,amp,freq,radius=.0,tip=None):
    k=len(bones)
    bones.append((parent,role,phase,amp,*bones[parent][8:11],freq,*end,0.))
    if radius:surfaces.append((k,bones[parent][8:11],end,radius,radius if tip is None else tip))
    return k

def oval(k,center,radii):
    surfaces.append((k,center,None,radii,0))

def wolf():
    start()
    oval(0,(0,0,0),(.86,.265,.215))
    oval(0,(.42,.02,0),(.39,.34,.245))
    neck=link(0,2,(.65,.23,0),0,.05,2,.25,.19)
    head=link(neck,3,(.92,.45,0),1,.045,2.4,.225,.175)
    oval(head,(.92,.45,0),(.24,.205,.168))
    link(head,3,(1.31,.375,0),1,.009,2,.14,.065)
    for sign in (-1,1):
        ear=link(head,13,(.80,.81,.132*sign),sign,.067,3.8,.103,.005)
        oval(head,(1.037,.492,.14*sign),(.018,.021,.022))
    base=link(0,0,(-.63,.045,0),0,.014,2)
    for i in range(5):
        base=link(base,9,(-.81-.165*i,.04-.158*i,0),-.76*i,.12,3,.134 if i<4 else .099,.013 if i==4 else .126)
    for i in range(4):
        x=.485 if i>=2 else -.54
        z=.143 if i%2 else -.143
        ph=(0,pi,pi*1.5,pi*.5)[i]
        hip=link(0,0,(x,-.01,z),ph,.014,3)
        oval(hip,(x,-.06,z),(.20,.24,.125))
        knee=link(hip,4,(x+(.133 if x<0 else -.092),-.396,z),ph,.32,tau,.132,.068)
        ankle=link(knee,5,(x-.03,-.798,z),ph,.45,tau,.075,.037)
        toe=link(ankle,6,(x+.103,-.833,z),ph,.24,tau,.055,.048)
        oval(toe,(x+.06,-.828,z),(.109,.055,.062))

def bird():
    start()
    oval(0,(0,0,0),(.174,.33,.32))
    head=link(0,3,(0,.18,.27),0,.06,2)
    oval(head,(0,.18,.27),(.144,.144,.153))
    link(head,3,(0,.155,.58),0,.012,3,.084,.004)
    tail=link(0,9,(0,-.43,-.21),1,.11,4,.105,.044)
    for i in range(-4,5):link(tail,9,(i*.064,-.81-.036*abs(i),-.38),i*.25,.074,3.5,.065,.016)
    for side in (-1,1):
        elbow=link(0,7,(side*.55,.18,0),0,.98*side,8.6,.128,.09)
        wrist=link(elbow,8,(side*.98,.31,-.015),-.43,.23*side,8.6,.1,.047)
        for i in range(23):
            f=i/22
            x=.24+f*1.30
            y=.13-.32*sin(f*pi)+.54*f*f
            link(elbow if f<.36 else wrist,8,(side*x,y-.1,-.092),-.49-.46*f,.087*side,8.6,.079,.014)

def octopus():
    start()
    head=link(0,3,(0,.45,0),0,.078,2)
    oval(head,(0,.398,0),(.389,.48,.353))
    oval(0,(0,.052,0),(.402,.208,.36))
    for j in range(8):
        parent=0
        angle=tau*(j+.16)/8
        for i in range(1,10):
            t=i/9
            r=.14+.994*t
            a=angle+.41*sin(4*t+angle)
            parent=link(parent,11,(r*cos(a),-.92*t+.22*sin(t*6+angle)*t,.69*r*sin(a)),angle-.66*i,.069+.058*t,2.7+.05*j,.111-.089*t,.104-.10*t)

def spider():
    start()
    oval(0,(0,.114,-.216),(.353,.31,.43))
    head=link(0,3,(0,.027,.29),0,.04,3)
    oval(head,(0,.027,.29),(.26,.205,.255))
    for side in (-1,1):
        for j in range(4):
            ph=pi*((j+(side>0))%2)
            z=(j-1.5)*.331
            x=.74-.107*j
            knee=link(0,4,(side*x,.24-.073*j,z),ph,.4,tau,.057,.044)
            ankle=link(knee,5,(side*(x+.48),-.09-.104*j,z*1.32),ph,.49,tau,.046,.03)
            link(ankle,6,(side*(x+.59-.076*j),-.647,z*1.69),ph,.24,tau,.034,.007)

def save(path):
    rng=Random(1701)
    n=65536
    payload=bytearray(n*40)
    def weight(s):
        _,a,b,r,t=s
        if b is None:return 4*(r[0]*r[1]+r[0]*r[2]+r[1]*r[2])/3
        return sqrt(sum((x-y)**2 for x,y in zip(a,b)))*(r+t)
    import itertools
    area=list(itertools.accumulate(map(weight,surfaces)))
    for i in range(n):
        k,a,b,r,t=surfaces[bisect.bisect(area,rng.random()*area[-1])]
        u=rng.random()
        nx,ny,nz=rng.gauss(0,1),rng.gauss(0,1),rng.gauss(0,1)
        l=sqrt(nx*nx+ny*ny+nz*nz)
        normal=(nx/l,ny/l,nz/l)
        d=.86+.14*rng.random()
        if b is None:
            pos=[v+d*q*f for v,q,f in zip(a,r,normal)]
            blend=0
        else:
            pos=[v+(w-v)*u+d*(r+(t-r)*u)*f for v,w,f in zip(a,b,normal)]
            blend=round(29500*max(0,1-3*u))
        struct.pack_into('<8f',payload,32*i,*pos,4 if i%7==0 else 2,*normal,rng.random())
        struct.pack_into('<4H',payload,32*n+8*i,k,max(0,bones[k][0]),blend,0)
    for bone in bones:payload.extend(struct.pack('<12f',*bone))
    path.write_bytes(payload)

if __name__=='__main__':
    for body in (wolf,bird,octopus,spider):
        body()
        save(Path(sys.argv[1])/(body.__name__+'.rig'))
