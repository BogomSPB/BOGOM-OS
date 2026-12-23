#include <metal_stdlib>
using namespace metal;
struct Uniforms {
    float4 screen; // ширина, высота, время, фаза дыхания
    float4 forms;  // предыдущая форма, новая форма, переход, энергия
    float4 view;   // число пылинок, резерв, приближение, теплота
    float4 grain;  // минимальный и максимальный диаметры, выбранные CORE
    float4 shape;  // просвет, завихрение, складки, вытянутость
    float4 detail; // изгиб, волокна, палитра, наклон
    uint4 rig;
    float4 contact;
    float4 routeA,routeB,programs,look;
    float4x4 viewFromWorld;
    float4x4 clipFromView;
};
struct Vertex { float4 position [[position]]; };
vertex Vertex fullScreen(uint i [[vertex_id]]) {
    float2 xy=float2((i<<1)&2,i&2);
    return {float4(xy*2.-1.,0.,1.)};
}
float2 rotate2(float2 p,float a) {
    float s=sin(a), c=cos(a);
    return float2(c*p.x-s*p.y,s*p.x+c*p.y);
}
float oval(float3 p,float3 r) {
    float k=length(p/r);
    return k*(k-1.)/max(length(p/(r*r)),.001f);
}
float capsule(float3 p,float3 a,float3 b,float radius) {
    float3 d=b-a;
    return length(p-a-d*clamp(dot(p-a,d)/dot(d,d),0.f,1.f))-radius;
}
float cylinder(float3 p,float r,float h) {
    float2 d=abs(float2(length(p.xz),p.y))-float2(r,h);
    return min(max(d.x,d.y),0.f)+length(max(d,0.f));
}
float2 nearer(float2 a,float d,float material) { return d<a.x ? float2(d,material):a; }
float roundedMax(float a,float b,float k) {
    float h=max(k-abs(a-b),0.f)/k;
    return max(a,b)+h*h*k*.25;
}
float2 shape(int id,float3 p,constant Uniforms& u) {
    float t=u.screen.z;
    float e=u.forms.w;
    if(id==0) {
        p.xy=rotate2(p.xy,.21);
        float3 w=p;
        w.x-=.10*w.y;
        float radius=max(.50f, .84f-.17f*w.y);
        float d=oval(w,float3(radius,1.22,.58));
        float split=(p.y-.50*p.x)*.895;
        float2 s=float2(roundedMax(d,.125-abs(split),.06),1);
        return nearer(s,length(p-float3(.02,0,.03))-.105,4);
    }
    if(id==1) {
        // Ласточка: крылья гнутся от основания, хвост раздвоен.
        p.xz=rotate2(p.xz,-.26); p.yz=rotate2(p.yz,-.34);
        float3 q=p;
        float2 s=float2(oval(p,float3(.26,.26,.65)),2);
        s=nearer(s,oval(p-float3(0,.15,.46),float3(.24,.23,.27)),2);
        s=nearer(s,oval(p-float3(0,-.065,.27),float3(.218,.18,.38)),3);
        s=nearer(s,oval(p-float3(0,.132,.739),float3(.107,.060,.16)),5);
        q.x=abs(q.x);
        s=nearer(s,length(q-float3(.165,.205,.62))-.041,1);
        float span=clamp((q.x-.08)/1.31,0.f,1.f);
        q.y-=.03+(.24+.20*sin(t*(2.+e)))*span+.14*span*span;
        q.z-=.18-.88*span*span;
        float taper=max(.25f,1.13f-.78f*span);
        s=nearer(s,oval(q-float3(.72,0,0),float3(.76,.106*taper,.40*taper)),2);
        q=float3(abs(p.x),p.y,p.z);
        q.x-=max(-q.z-.32,0.f)*.40;
        q.y+=.045+.08*q.z;
        s=nearer(s,oval(q-float3(.045,0,-.75),float3(.116,.055,.56)),2);
        return s;
    }
    if(id==2) {
        // Два венчика с разной кривизной. Лепестки раскрываются по мере подъёма.
        p.yz=rotate2(p.yz,-.22);
        float2 s=float2(capsule(p,float3(-.14,-1.13,.02),float3(.015,.17,0),.049),6);
        float3 leaf=p-float3(-.33,-.55,0);
        leaf.xy=rotate2(leaf.xy,.47);
        s=nearer(s,oval(leaf,float3(.36,.091,.14)),6);
        leaf=p-float3(.19,-.68,0);
        leaf.xy=rotate2(leaf.xy,-.6);
        s=nearer(s,oval(leaf,float3(.28,.071,.12)),6);
        for(int ring=0;ring<2;ring++) {
            float n=ring==0?7.:5.;
            float sector=6.2831853/n;
            float a=atan2(p.z,p.x)+float(ring)*.49;
            a-=sector*floor(a/sector+.5);
            float r=length(p.xz);
            float radial=r*cos(a), side=r*sin(a);
            float offset=ring==0?.58:.34;
            float dx=radial-offset;
            float y=p.y-(ring==0?.37:.44)-.32*dx*dx;
            float2 uv=rotate2(float2(dx,y),-(ring==0?.43:.87)-.045*sin(t*1.1));
            float d=oval(float3(uv.x,side,uv.y),ring==0 ? float3(.62,.27,.078):float3(.43,.20,.075));
            s=nearer(s,d,ring==0?7.:8.);
        }
        return nearer(s,oval(p-float3(0,.43,0),float3(.18,.16,.18)),5);
    }
    if(id==3) {
        // Фонарь с настоящими просветами, четырьмя стойками и ручкой.
        p.xz=rotate2(p.xz,.28);
        float2 s=float2(cylinder(p-float3(0,-.74,0),.49,.082)-.025,9);
        s=nearer(s,cylinder(p-float3(0,-.61,0),.408,.08),9);
        float3 q=float3(abs(p.x),p.y,abs(p.z));
        s=nearer(s,capsule(q,float3(.30,-.60,.26),float3(.33,.37,.29),.037),9);
        s=nearer(s,cylinder(p-float3(0,.36,0),.49,.039)-.02,9);
        float roof=max(abs(p.y-.52)-.13,length(p.xz)-(.49-1.10*(p.y-.38)));
        s=nearer(s,roof*.74,9);
        s=nearer(s,cylinder(p-float3(0,.66,0),.21,.06),9);
        float3 handle=p-float3(0,.79,0);
        s=nearer(s,length(float2(length(handle.xy)-.32,handle.z))-.042,9);
        float3 flame=p-float3(.023*sin(t*2.7),-.06,0);
        float flameRadius=clamp(.142-.10*flame.y,.05f,.18f);
        return nearer(s,oval(flame,float3(flameRadius,.33+.028*sin(t*3.),flameRadius)),4);
    }
    // Раковина с объёмными рёбрами и полой кромкой.
    p.xy=rotate2(p.xy,-.19);
    float a=atan2(p.y,p.x), r=length(p.xy);
    float spiral=.31+.076*(a+3.14159);
    float inner=.10+.02*(a+3.14159);
    float tube=length(float2(r-spiral,p.z*.95))-(.12+.033*(a+3.14159));
    float inside=length(float2(r-inner,p.z))-.13;
    float ridge=.019*cos(a*26.+p.z*2.);
    float shell=min(tube,inside)+ridge;
    float3 lip=p-float3(-.68,-.10,.01);
    lip.xy=rotate2(lip.xy,-.43);
    float lipOuter=oval(lip,float3(.39,.36,.33));
    float hole=oval(lip-float3(-.20,-.11,.22),float3(.24,.24,.29));
    return float2(min(shell,max(lipOuter,-hole)),10);
}

// У каждой пылинки есть своё место в каждой форме. При переходе перемещается то же зерно.
struct Grain { float4 position; float4 normal; };
uint scramble(uint x) {
    x^=x>>16; x*=0x7feb352du; x^=x>>15; x*=0x846ca68bu; return x^(x>>16);
}
float random01(uint i,uint salt) { return float(scramble(i^salt)>>8)*(1./16777216.); }
float3 noiseVector(uint i) {return float3(random01(i,9),random01(i,133),random01(i,8523))*2.-1.;}
float3 surfaceNormal(int id,float3 p,constant Uniforms& u) {
    float2 k=float2(.0028,-.0028);
    float3 g=k.xyy*shape(id,p+k.xyy,u).x+k.yyx*shape(id,p+k.yyx,u).x
            +k.yxy*shape(id,p+k.yxy,u).x+k.xxx*shape(id,p+k.xxx,u).x;
    return g/max(length(g),.000001f);
}
kernel void seedDust(device Grain* points [[buffer(0)]],constant Uniforms& u [[buffer(1)]],
                     uint tid [[thread_position_in_grid]]) {
    uint grainCount=uint(u.view.x);
    if(tid>=grainCount*5) return;
    int id=int(tid/grainCount); uint i=tid%grainCount;
    float3 p=noiseVector(i)*float3(1.47,1.31,1.23);
    if(id==0) {
        points[tid].position=float4(random01(i,15911),random01(i,9044),random01(i,618),1);
        points[tid].normal=float4(p,random01(i,72123u));
        return;
    }
    // Вкладываем часть пылинок и во внутренние детали полых объектов.
    bool interior=random01(i,9991)<.115;
    if(interior && id==3) {
        float3 n=normalize(p);float y=n.y;
        p=float3(n.x*(.12-.046*y),y*.33-.06,n.z*(.12-.046*y));
        points[tid].position=float4(p,4);points[tid].normal=float4(n,random01(i,72123u));
        return;
    }
    if(interior && id==2) {
        p*=float3(.23,.3,.23);
        p.y+=.36;
    }
    for(int j=0;j<20;j++) {
        float distance=shape(id,p,u).x;
        if(abs(distance)<.0025) break;
        p-=surfaceNormal(id,p,u)*clamp(distance,-.20f,.30f);
    }
    float3 n=surfaceNormal(id,p,u);
    points[tid].position=float4(p,shape(id,p,u).y);
    points[tid].normal=float4(n,random01(i,72123u));
}

fragment float4 backdrop(Vertex in [[stage_in]],constant Uniforms& u [[buffer(0)]]) {
    float2 uv=(in.position.xy-.5*u.screen.xy)/u.screen.y*2.;
    float glow=exp(-2.2*dot(uv,uv));
    float blue=exp(-3.8*dot(uv-float2(-.43,.04),uv-float2(-.43,.04)));
    float violet=exp(-4.3*dot(uv-float2(.38,-.16),uv-float2(.38,-.16)));
    float3 bg=float3(.009,.012,.023)+glow*float3(.013,.014,.032)
             +blue*float3(.002,.016,.024)+violet*float3(.024,.005,.021);
    return float4(bg,1);
}

// Слоистая поверхность в собственных координатах сущности. Одна и та же пылинка
// сохраняет положение на ткани, когда меняются её изгиб, просвет и число складок.
Grain sculpt(Grain grain, constant Uniforms& u) {
    float4 s=u.shape,d=u.detail;
    float theta=6.2831853*grain.position.x, v=grain.position.y, family=grain.position.z;
    float rnd=grain.normal.w, st=sin(theta), ct=cos(theta);
    float ridge=(floor(9.*v)+.42+.18*fract(9.*v))/9.;
    float strand=ridge+.002*grain.normal.x;
    float layer=mix(v,strand,(1.-smoothstep(.46f,.79f,family))*(.79+.20*d.y));
    float a=6.2831853*layer;
    // По четырём разреженным внешним дугам пыль покидает плотные складки.
    float trail=smoothstep(.938f,.992f,family);
    a=mix(a,float(int(4.*v))*1.5707963+.11*grain.normal.x,trail);
    a+=s.y*(1.60*sin(theta+.50)+.83*sin(2.*theta-.3))+.61*sin(3.*theta+layer);
    float wave=mix(sin(2.*theta+.7),cos(4.*theta-.55),s.z);
    float radius=.50+.24*s.x+.12*wave+.07*st;
    float width=(.15+.26*(1.-s.x))*(1.+.42*ct)+.055*cos(3.*theta);
    float pleat=.036*(.4+s.z)*sin(8.*a+2.*theta)*(.74+.26*ct);
    float r=radius+(width+pleat)*cos(a)+trail*(.15+.24*v)*(.80+.20*st);
    float z=(.18+.36*s.y)*sin(2.*theta+.54)+.15*d.x*ct+width*1.52*sin(a);
    float3 p=float3(r*ct,r*st,z+.09*wave);
    p.x*=1.24-.31*s.w; p.y*=.95+.46*s.w;
    p.x+=.23*(d.x-.44)*sin(theta*2.+.45)+.11*p.y;
    p.xy=rotate2(p.xy,-.30+.77*(d.w-.50));
    p.yz=rotate2(p.yz,.27+.85*(d.w-.50));
    p.xz=rotate2(p.xz,.39+.96*(d.x-.5));
    float veil=smoothstep(.71f,.79f,family)*(1.-smoothstep(.89f,.93f,family));
    p.xy=rotate2(p.xy,veil*(.48+.38*s.y));
    p*=1.-veil*(.23+.14*s.x);p.z+=veil*(.14+.09*st);
    float3 n=normalize(float3(ct*cos(a),st*cos(a),sin(a)));
    n.xy=rotate2(n.xy,-.30+.77*(d.w-.50));
    n.yz=rotate2(n.yz,.27+.85*(d.w-.50)); n.xz=rotate2(n.xz,.39+.96*(d.x-.5));
    grain.position.xyz=p;grain.normal.xyz=n;
    return grain;
}

float3 animateGrain(float3 p,int form,float t,float e) {
    if(form==2) {
        float r=length(p.xz), bloom=smoothstep(.10f,.85f,r)*smoothstep(-.05f,.37f,p.y);
        p.y+=.10*bloom*sin(1.12*t);p.xz*=1.+.055*bloom*cos(1.12*t);
    } else if(form==3) {
        p.xy=rotate2(p.xy,.055*sin(t*.97));p.y+=.028*sin(2.2*t);
    } else if(form==4) {
        p.xy=rotate2(p.xy,.060*sin(t*.78));p*=.97+.026*sin(t*1.4);
    }
    return p;
}

// Положение зерна привязано к текущему сегменту скелета.
Grain wolfGrain(uint i,device const float4* bones) {
    uint bone=2u*((i*313u)%512u);
    float4 a=bones[bone],b=bones[bone+1];
    float3 axis=normalize(b.xyz-a.xyz);
    float3 side=normalize(cross(axis,float3(0,0,1))),across=cross(side,axis);
    float q=random01(i,9432u), phi=6.2831853*random01(i,293u);
    float3 n=side*cos(phi)+across*sin(phi);
    float3 p=mix(a.xyz,b.xyz,q);
    if(a.w<0) {
        float s=sqrt(max(0.f,4*q*(1-q)));
        p+=s*((-a.w)*cos(phi)*side+b.w*sin(phi)*across);
        n=normalize(n*s+axis*(2*q-1));
    } else {
        p+=n*mix(a.w,b.w,q);
    }
    bool eye=(a.w<0 && a.w>-.02);
    float hair=eye?0.f:.042*pow(random01(i,469u),3.f);
    p+=hair*(n+float3(-.69,-.55,0));
    p.y-=.83;
    Grain g;
    g.position=float4(p,eye?4.f:2.f);
    g.normal=float4(n,random01(i,7623u));
    return g;
}

float3 articulate(float3 p,int form,int mode,float t) {
    if(form==1) {
        // Мах от плеча, запаздывающий сгиб кисти, короткая фаза планирования.
        p.xz=rotate2(p.xz,-.26); p.yz=rotate2(p.yz,-.34);
        float span=abs(p.x), q=smoothstep(.15f,.46f,span);
        float side=sign(p.x);
        float beat=8.9*t;
        float amplitude=.18+.82*smoothstep(-.68f,.18f,sin(1.95*t));
        float bend=.66*amplitude*sin(beat-.88*span)-.18;
        float2 wing=rotate2(float2(span-.17,p.y-.06),bend);
        p.xy=mix(p.xy,float2(side*(wing.x+.17),wing.y+.06),q);
        p.z+=.089*q*cos(beat-.87*span)*amplitude;
        p.y-=.060*amplitude*sin(beat-.6);
        p.yz=rotate2(p.yz,-.20+.13*cos(t*1.64));
        p.xy=rotate2(p.xy,.35*sin(.82*t));
        return p;
    }
    if(form==6) return p;
    if(form==5) {
        if(mode==2) {
            float span=abs(p.x);
            float a=.83*sin(10.3*t-.85*span)*smoothstep(.06f,.47f,span);
            p.xz=rotate2(p.xz,a*sign(p.x)); p.y+=.043*cos(t*10.3);
        } else if(mode==1) {
            float leg=smoothstep(.14f,.93f,-p.y);
            float u=6.2831853*t+(p.x<0 ? 1.57:0.)+(p.z<0 ? 3.14159:0.);
            p.x+=.277*leg*cos(u); p.y+=.17*leg*max(0.f,sin(u));
        } else if(mode==4 || mode==10) {
            float wave=sin(5.5*t+4.0*p.x);
            p.z+=.232*wave; p.y+=(mode==4?.075:.03)*wave;
        } else if(mode==5) {
            p.xy=rotate2(p.xy,.083*sin(3*t));
        } else if(mode==8) {
            p.x+=.082*(p.y+1.)*sin(t*1.9-p.y*.6);
        } else if(mode==9) {
            p.y=(1.+p.y)*(1.-.145*max(0.f,-sin(6.28*t)))-1.;
        }
    }
    return animateGrain(p,form,t,.44);
}

float2 projectMoving(float3 p,int form,int mode,float4 pose,float4 look,float t) {
    if(form==1) {
        p.xz=rotate2(p.xz,-pose.w);
    } else if(form==6) {
        p.xz=rotate2(p.xz,pose.w);
        p.y-=.123*p.z;
    } else if(mode==2 || mode==3) {
        p.xy=rotate2(p.xy,.22*sin(.82*t));
        p.xz=rotate2(p.xz,-.30*cos(.82*t));
    } else if(mode!=7) {
        p.xz=rotate2(p.xz,pose.w);
    }
    p.xz=rotate2(p.xz,-look.x);
    p.yz=rotate2(p.yz,-look.y);
    return (pose.xy+p.xy*pose.z)*float2(1./look.z,1.);
}

struct LightGrain {
    float4 position [[position]];
    float size [[point_size]];
    float4 color;
    float glow;
    float sparkle;
};
struct BonePose {float4x4 transform;float4 start;float4 end;};
Grain skinned(Grain g,uint i,device const BonePose* poses,device const ushort4* skin,uint count,bool drawBones) {
    ushort4 link=skin[i%65536u];
    if(drawBones) {
        uint j=(i/3u)%count;
        float q=random01(i,9843u);
        if(random01(i,277u)<.24) q=0.;
        g.position.xyz=mix(poses[j].start.xyz,poses[j].end.xyz,q)+noiseVector(i)*.005;
        g.normal.xyz=float3(0,0,1);
        return g;
    }
    float4x4 m=poses[link.x].transform,n=poses[link.y].transform;
    float blend=float(link.z)/65535.;
    float4 point=float4(g.position.xyz,1.), normal=float4(g.normal.xyz,0.);
    g.position.xyz=mix((m*point).xyz,(n*point).xyz,blend);
    g.normal.xyz=mix((m*normal).xyz,(n*normal).xyz,blend);
    return g;
}

vertex LightGrain dust(uint vertexID [[vertex_id]],device const Grain* cloud [[buffer(0)]],
                       constant Uniforms& u [[buffer(1)]],constant uint& layer [[buffer(2)]],
                       device const Grain* oldDust [[buffer(3)]],device const Grain* liveDust [[buffer(4)]],
                       device const float4* bones [[buffer(5)]],device atomic_uint* mask [[buffer(6)]],
                       device const BonePose* poses [[buffer(7)]],
                       device const ushort4* skinA [[buffer(8)]],device const ushort4* skinB [[buffer(9)]]) {
    uint i=layer==1 ? vertexID*23u : vertexID;
    uint grainCount=uint(u.view.x);
    int first=int(u.forms.x),next=int(u.forms.y);float h=u.forms.z,t=u.screen.z;
    Grain a=first==6 ? wolfGrain(i,bones) : first==5 ? oldDust[i%65536u] : cloud[uint(first)*grainCount+i];
    Grain b=next==6 ? (first==6?a:wolfGrain(i,bones)) : next==5 ? liveDust[i%65536u] : cloud[uint(next)*grainCount+i];
    bool guide=u.rig.z>0 && u.rig.y>1 && h>.96;
    bool mark=guide && (i%3u==1u);
    if(u.rig.x>0) a=skinned(a,i,poses,skinA,u.rig.x,mark);
    if(u.rig.y>0) b=skinned(b,i,poses+u.rig.w,skinB,u.rig.y,mark);
    float relief=mix(float(first==5),float(next==5),h);
    if(first==0) a=sculpt(a,u);
    if(next==0) b=first==0 ? a : sculpt(b,u);
    float rnd=a.normal.w,r2=random01(i,839u),r3=random01(i,33119u);
    int ma=int(u.programs.x),mb=int(u.programs.y);
    float3 pa=u.rig.x>0 ? a.position.xyz : articulate(a.position.xyz,first,ma,u.programs.z);
    float3 pb=u.rig.y>0 ? b.position.xyz : articulate(b.position.xyz,next,mb,u.programs.w);
    float3 p=mix(pa,pb,h), n=mix(a.normal.xyz,b.normal.xyz,h);
    float3 grainNoise=noiseVector(i+193721u);
    float transitionArc=sin(h*3.14159265);
    float curlGroup=sin(pa.y*3.+pa.z*1.7);
    p.xz=rotate2(p.xz,transitionArc*(.36+.56*curlGroup));
    p+=transitionArc*(.16*grainNoise+float3(.18*sin(2.9*pa.y),.24*r2,.13*cos(pa.x*3.)));
    // У ядра формы высокая плотность, на периферии частицы свободно дрейфуют.
    float free=smoothstep(.90f,1.f,r2);
    float depth=(r3-.48)*.021+free*(.06+.34*rnd);
    p+=n*depth*mix(1.f,.43f,relief);
    if(i>=65536u) p+=.011*relief*grainNoise;
    float flow=t*.43+5.0*r3;
    p+=(.005+.082*free)*mix(1.f,.43f,relief)*float3(sin(flow+3.1*p.y),cos(flow*.87+2.7*p.x),sin(flow*.73+p.z));
    float breath=sin(u.screen.w);
    p*=float3(1.+.019*breath,1.+.047*breath,1.+.026*breath);
    p.y+=.043*breath;
    // Материал следует за каждой пылинкой. Силуэт, внутренние облака и редкие огоньки имеют разную яркость.
    float3 local=p;
    // Нижнюю часть экрана оставляем для диалога.
    float bird=mix(float(first==1),float(next==1),h);
    float4 eye=u.viewFromWorld*float4(mix(.270,.355,bird)*p,1.);
    float4 clip=u.clipFromView*eye;
    clip.y+=.173*clip.w;
    float2 fixedPoint=clip.xy/clip.w;
    float3 jitter=(.002+.052*free)*grainNoise;
    float2 posa=u.routeA.z>0?projectMoving(pa+jitter,first,ma,u.routeA,u.look,u.programs.z):fixedPoint;
    float2 posb=u.routeB.z>0?projectMoving(pb+jitter,next,mb,u.routeB,u.look,u.programs.w):fixedPoint;
    float moving=mix(float(u.routeA.z>0),float(u.routeB.z>0),h);
    clip.xy=clip.w*(mix(posa,posb,h)+moving*transitionArc*.16*grainNoise.xy);
    clip.xy+=u.grain.zw*clip.w;
    if(u.look.w>0 && layer==0) {
        int2 cell=int2((clip.xy/clip.w*.5+.5)*float2(128,80));
        if(all(cell>=int2(0)) && all(cell<int2(128,80)))
            atomic_fetch_add_explicit(mask+cell.y*128+cell.x,1u,memory_order_relaxed);
    }
    n=normalize((u.viewFromWorld*float4(n,0.)).xyz+float3(0,0,.0001));
    float dist=max(.10f,-eye.z);
    // Холодная бирюза переходит в кобальт и ирис. На гребнях складок появляется медовый свет.
    float field=.50+.30*sin(2.4*local.y+2.55*local.x+.60*local.z+2.1*(u.detail.z-.5))
                   +.15*sin(5.1*local.z-2.0*local.x)+.09*(rnd-.5);
    float3 deep=float3(.10,.30,.95), lagoon=float3(.04,.77,.83);
    float3 ice=float3(.36,.99,.78), iris=float3(.63,.34,.99);
    float3 rose=float3(.99,.37,.52), honey=float3(1.,.70,.31);
    float3 rgb=mix(ice,lagoon,smoothstep(.08f,.31f,field));
    rgb=mix(rgb,deep,smoothstep(.26f,.49f,field));
    rgb=mix(rgb,iris,smoothstep(.46f,.68f,field));
    rgb=mix(rgb,rose,smoothstep(.68f,.84f,field));
    rgb=mix(rgb,honey,smoothstep(.78f,.94f,field));
    float coreGlint=mix(float(a.position.w==4),float(b.position.w==4),h);
    rgb=mix(rgb,float3(.60,.95,1.),coreGlint*mix(.86f,.47f,relief));
    float facing=clamp(.5+.5*n.z,0.f,1.f);
    float rim=pow(1.-abs(n.z),2.);
    float filament=.51+.49*pow(.5+.5*sin(local.y*30.+sin(local.x*6.+local.z*5.)*2.3+t*.21),3.);
    float rare=pow(rnd,22.);
    float intensity=(.37+.49*facing+.39*rim+.74*rare)*(.44+.56*filament)*(1.-.48*free);
    intensity*=clamp(1.0+(1.6-dist)*1.6,.39f,1.38f);
    intensity*=mix(1.f,1.05f+.48f*coreGlint,relief);
    float wolf=mix(float(first==6),float(next==6),h);
    if(wolf>0) {
        float3 fur=mix(float3(.11,.50,.84),float3(.63,.89,1.),smoothstep(-.08f,.55f,local.y+.09*sin(local.x*6.)));
        fur=mix(fur,float3(.90,.64,.34),smoothstep(.74f,.99f,field)*.62);
        rgb=mix(rgb,mix(fur,float3(1.,.79,.26),coreGlint),wolf);
        intensity*=1.+wolf*(.23+coreGlint*1.28);
    }
    float display=u.screen.y/600.;
    float scale=1.6/dist;
    float diameter=mix(u.grain.x,u.grain.y,rnd*rnd)*scale*display;
    diameter*=mix(1.f,1.42f,relief);
    if(guide) {
        if(mark) {
            rgb=float3(1.,.51,.068);intensity=.92;diameter=max(1.55f,diameter*1.35);
        } else {
            rgb=float3(.12,.58,.98); intensity*=.27;
        }
    }
    if(u.contact.w>0) {
        float2 delta=clip.xy/clip.w-u.contact.xy;
        delta.x*=u.look.z;
        float radius=length(delta);
        float ring=1.-smoothstep(.0f,.065f,abs(radius-u.contact.z*.52));
        float touch=(1.-u.contact.z)*(.8*ring+.4*exp(-radius*9.));
        rgb=mix(rgb,float3(.82,.97,1.),min(1.f,touch));
        intensity*=1.+touch*1.6;
    }
    float size=max(1.20f,diameter);
    intensity*=min(1.f,diameter*diameter/(size*size));
    if(layer==1) {size=diameter*(5.+3.*rare);intensity=.025+.071*rare;}
    return {clip,size,float4(rgb,intensity),float(layer),rare};
}
fragment float4 lightGrain(LightGrain g [[stage_in]],float2 uv [[point_coord]]) {
    float2 p=uv*2.-1.;float r2=dot(p,p);
    if(r2>1.) discard_fragment();
    float falloff=g.glow>.5 ? exp(-4.3*r2)*(1.-r2):exp(-1.75*r2)*(1.-smoothstep(.59f,1.f,r2));
    float3 light=g.color.rgb*g.color.a*falloff;
    light+=g.sparkle*g.color.a*exp(-9.*r2)*float3(.15,.16,.19);
    return float4(light,0);
}
