# SPDX-License-Identifier: AGPL-3.0-only
"""Начальные конструкции. Полуразмеры указаны вдоль X, Y, Z."""
def recipe(key, *, default_fins=True, default_towers=True, default_wheels=True):
    parts=[]
    def add(t,x,y,z,w,h,d,ax=0,ay=0,az=0):
        parts.append([t,x,y,z,w,h,d,ax,ay,az])
    def box(x,y,z,w,h,d,**kw):add('box',x,y,z,w,h,d,**kw)
    def ball(x,y,z,w,h,d,**kw):add('ball',x,y,z,w,h,d,**kw)
    def tube(x,y,z,w,h,d,**kw):add('tube',x,y,z,w,h,d,**kw)
    def cone(x,y,z,w,h,d,**kw):add('cone',x,y,z,w,h,d,**kw)
    def wheel(x,y,z,r):add('ring',x,y,z,r,r*.27,r,90)
    def pair(t,x,y,z,w,h,d,az=0):
        for s in (-1,1):add(t,x*s,y,z,w,h,d,az=s*az)
    def feet(x,y,z,w,h):
        for s in (-1,1):pair('tube',x,y,z*s,w,h,w)
    if key in ('vase','bottle','lamp','top','mushroom','tower'):add(key,0,0,0,1.3,1,1.3)
    elif key in ('sphere','head','body','egg','eye','ear'):
        ball(0,0,0,.7 if key=='egg' else 1,1,.6 if key=='ear' else .95)
        if key=='eye':ball(0,0,.85,.44,.44,.22)
    elif key in ('box','door','window'):
        box(0,0,0,.56 if key=='door' else 1,1,1 if key=='box' else .1)
        if key=='window':
            box(0,0,.12,.07,1,.05);box(0,0,.12,1,.07,.05)
    elif key in ('plate','cylinder','leg'):
        r=.23 if key=='leg' else 1
        tube(0,0,0,r,.12 if key=='plate' else 1,r)
    elif key in ('star','heart'):add(key,0,0,0,1,.18,1,90)
    elif key in ('pyramid','roof'):add('pyramid',0,0,0,1.414,.55 if key=='roof' else 1,1.414,ay=45)
    elif key in ('cone','diamond','horn'):add('cone' if key=='horn' else key,0,0,0,.25 if key=='horn' else .8,1,.25 if key=='horn' else .8)
    elif key in ('ring','wheel','handle'):
        wheel(0,0,0,1)
        if key=='wheel':tube(0,0,0,.5,.18,.5,ax=90)
    elif key=='wing':
        for i in range(5):ball(.08*i,.44-.2*i,0,1-.085*i,.19,.15,az=22)
    elif key in ('tail','fin'):cone(0,0,0,.28,1,.2,az=66)
    elif key in ('flag','antenna'):
        tube(0,0,0,.05,1,.05)
        if key=='flag':box(.53,.69,0,.53,.31,.045)
        else:ball(0,1,0,.16,.16,.16)
    elif key=='rocket':
        tube(0,0,0,.37,.75,.37);cone(0,1.06,0,.37,.38,.37)
        add('trunk',0,-.88,0,.29,.15,.29)
        wheel(0,.37,.36,.19);ball(0,.37,.34,.15,.15,.045)
        if default_fins:pair('cone',.43,-.54,0,.22,.48,.12,12)
        for i in range(3):box(0,.02-.09*i,.378,.15,.019,.018)
    elif key=='plane':
        ball(0,0,0,.26,.23,1.35);ball(0,0,.14,1.6,.074,.39)
        ball(0,.08,-1.02,.67,.06,.22);ball(0,.26,-1.07,.06,.34,.18)
        pair('tube',.68,-.13,.14,.12,.4,.12)
        for p in parts[-2:]:p[7]=90
        ball(0,.19,.65,.16,.135,.34)
    elif key in ('saucer','saturn'):
        if key=='saucer':
            ball(0,0,0,1,.17,1);ball(0,.1,0,.53,.35,.53)
            add('ring',0,-.06,0,.95,.1,.95)
        else:ball(0,0,0,.59,.59,.59);add('ring',0,0,0,1.17,.042,1.17,18,0,22)
    elif key=='ship':
        ball(0,-.34,0,1.16,.33,.39);tube(0,.41,0,.038,.99,.038)
        pair('cone',.36,.45,0,.37,.63,.08)
        box(.17,1.29,0,.17,.1,.02)
    elif key in ('car','truck'):
        box(0,-.12,0,1.18,.24,.52)
        if key=='car':ball(-.13,.12,0,.84,.42,.49)
        else:box(.76,.27,0,.38,.42,.5);box(-.45,.37,0,.68,.51,.51)
        for s in (-1,1):
            if default_wheels:
                for x in (-.81,.81):wheel(x,-.34,s*.53,.29)
            ball(1.17,-.05,.32*s,.05,.085,.085)
    elif key=='robot':
        box(0,0,0,.47,.47,.28);box(0,.81,0,.44,.29,.28)
        pair('ball',.19,.84,.29,.075,.075,.07);box(0,.67,.29,.18,.026,.02)
        pair('tube',.63,-.04,0,.115,.41,.13,9)
        pair('ball',.71,-.49,0,.15,.15,.15)
        pair('tube',.25,-.77,0,.14,.32,.14);pair('box',.25,-1.1,.07,.18,.1,.24)
    elif key in ('house','castle'):
        box(0,-.14,0,.92,.62,.65)
        if key=='house':add('pyramid',0,.85,0,1.55,.45,1.17,ay=45)
        elif default_towers:
            for z in (-.58,.58):
                pair('tube',.91,.03,z,.26,.84,.26)
                pair('cone',.91,1.13,z,.34,.32,.34)
        box(0,-.42,.68,.17,.33,.05)
        for x in (-.53,.53):box(x,.05,.68,.125,.17,.055)
    elif key=='bridge':
        box(0,-.1,0,1.7,.08,.45)
        for z in (-.4,.4):
            pair('tube',.92,-.13,z,.07,.71,.07)
            for x in (-1.32,-.45,.45,1.32):box(x,.22,z,.51,.021,.022,az=34 if x in (-1.32,.45) else -34)
    elif key in ('tree','pine'):
        add('trunk',0,-.44,0,.17,.68,.17)
        if key=='pine':
            for j in range(3):cone(0,.05+.39*j,0,.85-.155*j,.66,.85-.155*j)
        else:ball(0,.64,0,.69,.74,.62);pair('ball',.48,.3,0,.47,.49,.48)
    elif key in ('table','chair'):
        box(0,.12,0,.96,.095,.64);feet(.81,-.4,.5,.068,.5)
        if key=='chair':box(0,.74,-.55,.96,.66,.08)
    elif key=='cup':
        tube(0,0,0,.67,.71,.67);wheel(.73,.03,0,.38);add('ring',0,.72,0,.72,.045,.72)
    elif key=='snowman':
        for y,r in ((-.62,.65),(.35,.5),(1.05,.37)):ball(0,y,0,r,r,r)
        pair('ball',.12,1.13,.32,.044,.044,.044);cone(0,1,.51,.06,.2,.06,ax=90)
        tube(0,1.44,0,.3,.19,.3);tube(0,1.31,0,.46,.035,.46)
    elif key in ('cat','dog','rabbit','bear','fox','dragon'):
        ball(-.12,0,0,.83,.44,.33);ball(.68,.42,0,.41,.39,.39)
        feet(.55,-.47,.22,.115,.36)
        ball(1.01,.36,0,.19,.14,.18)
        for s in (-1,1):
            ball(.91,.53,.29*s,.055,.055,.05)
            if key=='rabbit':ball(.6,1.07,s*.16,.135,.53,.12,az=12)
            elif key in ('cat','fox','dragon'):cone(.6,.81,s*.2,.14,.23,.12)
            else:ball(.53,.6,s*.33,.145,.29 if key=='dog' else .15,.11)
            if key=='dragon':ball(-.21,.55,.49*s,.49,.73,.11,ax=31*s,az=32)
        ball(-1.07,.24,0,.49 if key!='rabbit' else .21,.19 if key=='fox' else .105,.12,az=-32)
    elif key=='fish':
        ball(0,0,0,1,.45,.32)
        for s in (-1,1):
            cone(-1,.16*s,0,.23,.33,.14,az=-90+27*s)
            ball(.65,.12,.23*s,.07,.07,.06)
        ball(-.17,.37,0,.34,.22,.04)
    elif key=='butterfly':
        ball(0,0,0,.09,.67,.1);pair('ball',.54,.34,0,.39,.68,.08,-38)
        pair('ball',.41,-.41,0,.37,.37,.08);pair('tube',.13,.74,0,.02,.28,.02,-28)
    elif key=='crown':
        add('ring',0,-.26,0,1,.26,1);pair('cone',.69,.2,0,.23,.52,.25)
        cone(0,.22,.61,.31,.55,.2)
    elif key=='arch':pair('box',.69,-.39,0,.17,.61,.27);box(0,.36,0,.87,.15,.27)
    elif key=='flower':
        tube(0,-.47,0,.04,.68,.04);ball(0,.5,.1,.22,.22,.12)
        for z in range(0,360,45):
            from math import radians,sin,cos
            ball(.44*sin(radians(z)),.5+.44*cos(radians(z)),0,.17,.34,.07,az=-z)
    elif key=='propeller':
        for z in (0,60,120):ball(0,0,0,1,.09,.08,az=z)
    else:raise ValueError('Неизвестная деталь')
    return parts
