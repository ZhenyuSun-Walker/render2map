"""Optional category glyphs strictly inside inspected object footprints.

The caller supplies an observed frame and category/orientation evidence. These
strokes are conventional notation, not additional physical entities or objects.
"""
import math

KINDS = {
    'bed': {'bed'}, 'sink': {'sink', 'basin', 'vanity'}, 'toilet': {'toilet'},
    'bathtub': {'bathtub'}, 'shower': {'shower', 'shower_enclosure'},
    'sofa': {'sofa'}, 'chair': {'chair','armchair','office_chair','dining_chair'},
    'cooktop': {'cooktop'},
}
DIRECTIONAL = {'bed','toilet','sofa','chair'}


def lines_for(obj):
    glyph=obj.get('glyph')
    if glyph is None:return []
    if not isinstance(glyph,dict):raise ValueError('Glyph must be an evidence-backed object')
    kind=glyph.get('name')
    if kind not in KINDS or obj.get('kind') not in KINDS[kind]:raise ValueError('Glyph disagrees with object category')
    if glyph.get('basis') not in ('visual_verified','dataset_annotation','user_confirmed'):
        raise ValueError('Unresolved categories must retain neutral outlines')
    if (not isinstance(glyph.get('evidence'),str) or not glyph['evidence'].strip()
            or not isinstance(glyph.get('sources'),list) or not glyph['sources']
            or not all(isinstance(s,str) and s.strip() for s in glyph['sources'])):
        raise ValueError('Glyph category and orientation need observation evidence and sources')
    frame=glyph.get('frame')
    if not isinstance(frame,list) or len(frame)!=4 or any(not isinstance(p,list) or len(p)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p) for p in frame):
        raise ValueError('Glyph needs a four-corner source-pixel frame')
    turns=[]
    for i in range(4):
        a,b,c=frame[i],frame[(i+1)%4],frame[(i+2)%4]
        turns.append((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))
    if not (all(v>1e-6 for v in turns) or all(v < -1e-6 for v in turns)):
        raise ValueError('Glyph frame must be convex, nonzero and cyclically ordered')
    if kind in DIRECTIONAL:
        head=glyph.get('head_edge')
        if type(head) is not int or head not in range(4):raise ValueError('Directional glyph needs an observed head/back edge')
        if not isinstance(glyph.get('orientation_evidence'),str) or not glyph['orientation_evidence'].strip():raise ValueError('Observed head/back direction evidence required')
        frame=frame[head:]+frame[:head]
    def map_uv(p):
        u,v=p
        return [(1-u)*(1-v)*frame[0][i]+u*(1-v)*frame[1][i]+u*v*frame[2][i]+(1-u)*v*frame[3][i] for i in (0,1)]
    def rect(x1,y1,x2,y2):return [[x1,y1],[x2,y1],[x2,y2],[x1,y2],[x1,y1]]
    def oval(cx,cy,rx,ry):return [[cx+rx*math.cos(i*math.pi/16),cy+ry*math.sin(i*math.pi/16)] for i in range(33)]
    lines=[]
    if kind=='bed':
        lines=[[[.06,.07],[.94,.07]],[[.04,.34],[.96,.34]]]
        count=glyph.get('pillow_count',0)
        if type(count) is not int or not 0<=count<=2:raise ValueError('Observed pillow count must be 0, 1 or 2')
        for i in range(count):lines.append(rect(.1+i*.8/count,.11,.1+(i+1)*.8/count-.04,.27))
    elif kind=='sink':
        count=glyph.get('basin_count')
        if type(count) is not int or not 1<=count<=2:raise ValueError('Sink glyph needs observed basin_count 1 or 2')
        for i in range(count):lines.append(oval((i+.5)/count,.5,.36/count,.34))
    elif kind=='toilet':lines=[rect(.12,.04,.88,.23),oval(.5,.61,.31,.32)]
    elif kind=='bathtub':lines=[oval(.5,.5,.4,.4)]
    elif kind=='shower':
        lines=[rect(.06,.06,.94,.94)]
        if 'drain_uv' in glyph:
            p=glyph['drain_uv']
            if not isinstance(p,list) or len(p)!=2 or any(type(v) not in (int,float) or not .1<=v<=.9 for v in p):raise ValueError('Drain location must be observed inside the frame')
            lines.append(oval(*p,.035,.035))
    elif kind=='sofa':lines=[rect(.04,.04,.96,.2),rect(.03,.2,.16,.94),rect(.84,.2,.97,.94),rect(.18,.23,.82,.94)]
    elif kind=='chair':lines=[rect(.08,.06,.92,.22),rect(.14,.28,.86,.94)]
    elif kind=='cooktop':
        lines=[rect(.04,.04,.96,.96)]
        centers=glyph.get('burner_centers_uv',[])
        if not isinstance(centers,list) or len(centers)>6:raise ValueError('Invalid observed burner inventory')
        for p in centers:
            if not isinstance(p,list) or len(p)!=2 or any(type(v) not in (int,float) or not .18<=v<=.82 for v in p):raise ValueError('Burners need observed normalized centers')
            lines.append(oval(*p,.11,.11))
    return [[map_uv(p) for p in line] for line in lines]
