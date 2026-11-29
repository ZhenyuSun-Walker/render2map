#!/usr/bin/env python3
"""Source-bound floorplan entities, geometric checks, queries and rendering.

The graph is an inspected interpretation, not an automatic image vectorizer.
All geometry is in source pixels. Rendering never fits content to the canvas.
"""
import argparse
from collections import deque
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

EPS = 1e-6
BASES = {'visual_verified', 'dataset_annotation', 'user_confirmed', 'unresolved'}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def on_segment(p, a, b, tol=EPS):
    length = math.dist(a, b)
    return abs(cross(a, b, p)) <= tol*max(length, 1) and all(
        min(a[i], b[i])-tol <= p[i] <= max(a[i], b[i])+tol for i in (0, 1))


def intersects(a, b, c, d):
    ca, cb, cc, cd = cross(a,b,c), cross(a,b,d), cross(c,d,a), cross(c,d,b)
    return ((ca*cb < -EPS and cc*cd < -EPS) or
            any(on_segment(p, q, r) for p,q,r in [(a,c,d),(b,c,d),(c,a,b),(d,a,b)]))


def edges(poly):
    return list(zip(poly, poly[1:]+poly[:1]))


def contains(p, poly):
    if any(on_segment(p, a, b) for a,b in edges(poly)):
        return True
    inside = False
    for a,b in edges(poly):
        if (a[1] > p[1]) != (b[1] > p[1]):
            x = (b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]
            if p[0] < x:
                inside = not inside
    return inside


def segment_inside(a, b, poly):
    """Check entire segment, including excursions through concave boundaries."""
    if not contains(a,poly) or not contains(b,poly): return False
    dx,dy=b[0]-a[0],b[1]-a[1];ts=[0.,1.]
    for c,d in edges(poly):
        ex,ey=d[0]-c[0],d[1]-c[1];den=dx*ey-dy*ex
        if abs(den)>EPS:
            t=((c[0]-a[0])*ey-(c[1]-a[1])*ex)/den
            u=((c[0]-a[0])*dy-(c[1]-a[1])*dx)/den
            if 0<=t<=1 and 0<=u<=1:ts.append(t)
        elif dx*dx+dy*dy>EPS:
            for p in (c,d):
                if on_segment(p,a,b):ts.append(((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy))
    ts=sorted(set(ts))
    return all(contains([a[0]+(lo+hi)/2*dx,a[1]+(lo+hi)/2*dy],poly) for lo,hi in zip(ts,ts[1:]))


def polygon_ok(poly):
    if len(poly) < 3 or len(set(map(tuple, poly))) != len(poly):
        return False
    if abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in edges(poly))) < EPS:
        return False
    es = edges(poly)
    for i,(a,b) in enumerate(es):
        for j,(c,d) in enumerate(es):
            if j <= i or j == i+1 or (i == 0 and j == len(es)-1):
                continue
            if intersects(a,b,c,d):
                return False
    return True


def point(p, size):
    return (isinstance(p, list) and len(p) == 2 and
            all(isinstance(v, (int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in p)
            and 0 <= p[0] < size[0] and 0 <= p[1] < size[1])


def evidence(entity):
    return (entity.get('basis') in BASES and isinstance(entity.get('evidence'),str) and bool(entity['evidence'].strip())
            and isinstance(entity.get('sources'), list) and bool(entity['sources'])
            and all(isinstance(s,str) and s.strip() for s in entity['sources']))


def index(items):
    if not isinstance(items,list) or any(not isinstance(x,dict) or not isinstance(x.get('id'),str) or not x['id'] for x in items):
        raise ValueError('Every entity needs a nonempty string id')
    result = {x['id']:x for x in items}
    if len(result) != len(items):
        raise ValueError('Duplicate entity ids')
    return result


def wall_points(wall, vertices):
    return [vertices[v]['xy'] for v in wall['vertices']]


def span_points(opening, wall, vertices):
    a,b = wall_points(wall, vertices)
    return [[a[i]+t*(b[i]-a[i]) for i in (0,1)] for t in opening['span']]


def boundary_covers(a, b, poly):
    # Whole opening, not only its midpoint, must belong to the declared boundary.
    return any(on_segment(a,p,q) and on_segment(b,p,q) for p,q in edges(poly))


def blocks_connection(a,b,c,d):
    if not intersects(a,b,c,d): return False
    if abs(cross(a,b,c))<EPS and abs(cross(a,b,d))<EPS:
        length=(b[0]-a[0])**2+(b[1]-a[1])**2
        ts=[sum((p[i]-a[i])*(b[i]-a[i]) for i in (0,1))/length for p in (c,d)]
        return min(1,max(ts))-max(0,min(ts))>EPS
    return not any(math.dist(p,q)<EPS for p in (a,b) for q in (c,d))


def validate(graph, verify_source=True):
    errors, warnings = [], []
    def fail(message): errors.append(message)
    try:
        if graph.get('schema_version') != 2 or graph.get('coordinate_system') != 'source_pixels':
            raise ValueError('Expected schema_version 2 and source_pixels')
        source = graph['source']; size = source['size']
        if len(size) != 2 or any(type(v) is not int or v <= 0 for v in size):
            raise ValueError('Invalid source dimensions')
        if graph.get('metrics',{}).get('status') != 'disabled' or graph.get('dimensions') != []:
            raise ValueError('Metrics must be disabled and dimensions empty')
        if verify_source:
            if digest(source['path']) != source['sha256']:
                fail('Source hash changed')
            with Image.open(source['path']) as im:
                if list(im.size) != size: fail('Source size changed')
        groups = {k:index(graph[k]) for k in ('vertices','walls','spaces','openings','objects')}
        ids = [k for group in groups.values() for k in group]
        if len(ids) != len(set(ids)): fail('Ids must be globally unique')
        vs, ws, ss, os, objects = [groups[k] for k in ('vertices','walls','spaces','openings','objects')]
        if not vs or not ws or not ss: fail('Vertices, walls and spaces must be nonempty')
        for v in vs.values():
            if not point(v.get('xy'),size): fail(f"{v['id']}: invalid source coordinate")
        for entity in list(ws.values())+list(ss.values())+list(os.values())+list(objects.values()):
            if not evidence(entity): fail(f"{entity['id']}: missing evidence")
            elif entity['basis'] == 'unresolved': warnings.append(f"{entity['id']}: unresolved interpretation")
        polygons = {}
        for space in ss.values():
            sid = space['id']
            poly = [vs[k]['xy'] for k in space['boundary']]
            polygons[sid] = poly
            if not polygon_ok(poly): fail(f'{sid}: invalid/self-intersecting boundary')
            if space.get('kind') not in ('room','zone'): fail(f'{sid}: expected room or zone')
            if 'name' not in space:
                fail(f'{sid}: name must be explicit; use null with label_omission_reason for an unnamed area')
            elif space['name'] is None:
                reason=space.get('label_omission_reason')
                if not isinstance(reason,str) or not reason.strip():fail(f'{sid}: unnamed area needs label_omission_reason')
                if 'label_xy' in space and (not point(space['label_xy'],size) or not contains(space['label_xy'],poly)):
                    fail(f'{sid}: optional label anchor outside space')
            elif not isinstance(space['name'],str) or not space['name'].strip():
                fail(f'{sid}: invalid room name; use explicit null to omit it')
            elif not point(space.get('label_xy'),size) or not contains(space['label_xy'],poly):
                fail(f'{sid}: label outside space')
        for w in ws.values():
            a,b = wall_points(w,vs)
            if len(w['vertices']) != 2 or math.dist(a,b) < EPS: fail(f"{w['id']}: zero-length wall")
            t = w.get('thickness')
            if not isinstance(t,(int,float)) or isinstance(t,bool) or not math.isfinite(t) or t <= 0: fail(f"{w['id']}: invalid thickness")
            internal=w.get('internal_to',[])
            if not isinstance(internal,list) or any(s not in ss for s in internal):fail(f"{w['id']}: unknown internal-wall space")
            if internal and not w.get('internal_evidence'):fail(f"{w['id']}: internal partition needs source evidence")
            for sid,poly in polygons.items():
                points=[[a[i]+u*(b[i]-a[i]) for i in (0,1)] for u in (.25,.5,.75)]
                inside=any(contains(p,poly) and not any(on_segment(p,c,d) for c,d in edges(poly)) for p in points)
                if inside and sid not in internal:warnings.append(f"{w['id']}: wall inside {sid}; inspect space envelope or declare observed partial partition")
        walls = list(ws.values())
        for i,w in enumerate(walls):
            a,b = wall_points(w,vs)
            for other in walls[i+1:]:
                c,d = wall_points(other,vs)
                if not intersects(a,b,c,d): continue
                shared = set(w['vertices']) & set(other['vertices'])
                if not shared:
                    fail(f"{w['id']}/{other['id']}: wall junction must share an explicit vertex")
                elif abs(cross(a,b,c)) < EPS and abs(cross(a,b,d)) < EPS:
                    # Collinear walls may meet at one endpoint but may not overlap.
                    if any(on_segment(p,a,b) and math.dist(p,a)>EPS and math.dist(p,b)>EPS for p in (c,d)) or len(shared)==2:
                        fail(f"{w['id']}/{other['id']}: overlapping walls")
        for i,s in enumerate(ss.values()):
            poly = polygons[s['id']]
            # Structural rooms must use observed walls for their boundaries. Zones may have open edges.
            if s['kind'] == 'room':
                for a,b in edges(poly):
                    if not any(on_segment(a,*wall_points(w,vs)) and on_segment(b,*wall_points(w,vs)) for w in walls):
                        fail(f"{s['id']}: room boundary has no supporting wall; split walls or use a zone")
            for other in list(ss.values())[i+1:]:
                op = polygons[other['id']]
                if any(contains(p,op) and not any(on_segment(p,a,b) for a,b in edges(op)) for p in poly) or any(contains(p,poly) and not any(on_segment(p,a,b) for a,b in edges(poly)) for p in op):
                    fail(f"{s['id']}/{other['id']}: overlapping spaces")
                if any(cross(a,b,c)*cross(a,b,d)<-EPS and cross(c,d,a)*cross(c,d,b)<-EPS for a,b in edges(poly) for c,d in edges(op)):
                    fail(f"{s['id']}/{other['id']}: crossing space boundaries")
                if set(map(tuple,poly)) == set(map(tuple,op)): fail(f"{s['id']}/{other['id']}: duplicate spaces")
        for o in os.values():
            oid = o['id']; span = o['span']
            if o.get('kind') not in ('door','passage','window'): fail(f'{oid}: invalid opening kind')
            if len(span)!=2 or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in span) or not 0<=span[0]<span[1]<=1:
                fail(f'{oid}: invalid wall interval'); continue
            w = ws[o['wall_id']]; a,b = span_points(o,w,vs)
            sides = o['connects']
            if len(sides)!=2 or sides[0]==sides[1]: fail(f'{oid}: expected two different spaces/exterior')
            for sid in sides:
                if sid != 'exterior' and not boundary_covers(a,b,polygons[sid]): fail(f'{oid}: opening not on {sid} boundary')
            for other in os.values():
                if other['id'] > oid and other['wall_id']==o['wall_id'] and min(span[1],other['span'][1])-max(span[0],other['span'][0])>EPS:
                    fail(f"{oid}/{other['id']}: overlapping openings")
        for obj in objects.values():
            poly = obj['outline']; sid = obj['space_id']
            if not all(point(p,size) for p in poly) or not polygon_ok(poly): fail(f"{obj['id']}: invalid footprint")
            elif not all(segment_inside(a,b,polygons[sid]) for a,b in edges(poly)): fail(f"{obj['id']}: footprint outside owning space")
            if not isinstance(obj.get('kind'),str) or not obj['kind']: fail(f"{obj['id']}: missing object category")
            for line in obj.get('detail_lines',[]):
                if len(line)<2 or not all(point(p,size) for p in line) or not all(segment_inside(a,b,poly) for a,b in zip(line,line[1:])):
                    fail(f"{obj['id']}: fixture detail leaves observed footprint")
            from symbols import lines_for
            strokes=lines_for(obj)
            if obj.get('glyph'):
                frame=obj['glyph'].get('frame',[])
                if not all(point(p,size) for p in frame) or not all(segment_inside(a,b,poly) for a,b in edges(frame)):
                    fail(f"{obj['id']}: glyph frame leaves observed footprint")
            for line in strokes:
                if not all(segment_inside(a,b,poly) for a,b in zip(line,line[1:])):fail(f"{obj['id']}: glyph strokes leave observed footprint")
            if obj.get('parent_id') is not None:
                parent=objects[obj['parent_id']]
                if parent['id']==obj['id'] or parent['space_id']!=sid or not all(segment_inside(a,b,parent['outline']) for a,b in edges(poly)):
                    fail(f"{obj['id']}: invalid part-of relationship")
                seen={obj['id']};current=parent
                while current:
                    if current['id'] in seen:fail(f"{obj['id']}: cyclic part-of relationship");break
                    seen.add(current['id']);current=objects.get(current.get('parent_id'))
        for s in ss.values():
            allowed=s.get('label_inside_objects',[])
            if not isinstance(allowed,list) or any(k not in objects or objects[k]['space_id']!=s['id'] for k in allowed):
                fail(f"{s['id']}: label interior exception must refer to its own objects")
            elif allowed and not s.get('label_placement_reason'):
                fail(f"{s['id']}: label interior exception needs a placement reason")
        for relation in graph.get('open_connections',[]):
            a,b = relation['segment']; sides = relation['spaces']
            if len(sides)!=2 or sides[0]==sides[1] or not all(point(p,size) for p in (a,b)) or math.dist(a,b)<EPS:
                fail('Invalid open connection'); continue
            for sid in sides:
                if not boundary_covers(a,b,polygons[sid]): fail('Open connection is not on both space boundaries')
            if any(blocks_connection(a,b,*wall_points(w,vs)) for w in walls):
                fail('Open connection is blocked by a wall; declare a wall opening')
            if not evidence(relation): fail('Open connection lacks evidence')
        if graph.get('unresolved'): warnings.append('Scene has unresolved evidence')
    except (KeyError,TypeError,ValueError,IndexError,OSError) as exc:
        fail(f'Invalid graph: {exc}')
    return {'valid':not errors,'errors':errors,'warnings':warnings,
            'scope':'Graph consistency and source identity only; image correspondence requires separate inspection'}


def require_valid(graph):
    report = validate(graph)
    if not report['valid']: raise ValueError('; '.join(report['errors']))
    return report


def reachable(graph, start, end):
    require_valid(graph)
    names = set(index(graph['spaces'])) | {'exterior'}
    if start not in names or end not in names: raise ValueError('Unknown space')
    adjacency = {s:set() for s in names}
    for o in graph['openings']:
        if o['kind'] in ('door','passage'):
            a,b=o['connects'];adjacency[a].add(b);adjacency[b].add(a)
    for r in graph.get('open_connections',[]):
        a,b=r['spaces'];adjacency[a].add(b);adjacency[b].add(a)
    todo=deque([[start]]);seen={start}
    while todo:
        path=todo.popleft()
        if path[-1]==end:return path
        for s in sorted(adjacency[path[-1]]-seen): seen.add(s);todo.append(path+[s])
    return None


def compare(reference, proposal):
    """Exact comparison in a shared pixel frame; no alignment can conceal drift."""
    result = {'unchanged':True,'changes':[]}
    for field in ('source','coordinate_system','metrics','dimensions'):
        if reference.get(field)!=proposal.get(field): result['changes'].append({'field':field})
    for field in ('vertices','walls','spaces','openings','objects'):
        left,right=index(reference[field]),index(proposal[field])
        for key in sorted(set(left)|set(right)):
            if key not in left or key not in right:
                result['changes'].append({'entity':key,'change':'added' if key not in left else 'removed'});continue
            for attr in sorted(set(left[key])|set(right[key])):
                if left[key].get(attr)!=right[key].get(attr):
                    row={'entity':key,'field':attr,'before':left[key].get(attr),'after':right[key].get(attr)}
                    if attr=='xy': row['displacement_px']=math.dist(left[key][attr],right[key][attr])
                    result['changes'].append(row)
    for field in ('open_connections','unresolved'):
        if reference.get(field,[])!=proposal.get(field,[]): result['changes'].append({'field':field})
    result['unchanged']=not result['changes']
    return result


def _paint(graph):
    vs=index(graph['vertices']);ws=index(graph['walls'])
    detail_width=max(1,round(min(graph['source']['size'])/896))
    for s in graph['spaces']:
        yield 'polygon',[vs[k]['xy'] for k in s['boundary']], '#efebe5',None,0
    objects=index(graph['objects'])
    def depth(o):
        n=0
        while o.get('parent_id'):
            o=objects[o['parent_id']];n+=1
        return n
    # Containers first, parts next; architectural walls stay visible above both.
    for o in sorted(graph['objects'],key=depth):
        yield 'polygon',o['outline'],'#faf9f6','#777777',detail_width
        for line in o.get('detail_lines',[]):yield 'line',line,None,'#888888',detail_width
        from symbols import lines_for
        for line in lines_for(o):yield 'line',line,None,'#777777',detail_width
    # Subtract each opening along its supporting wall; preserve every remaining segment.
    for w in graph['walls']:
        intervals=sorted(o['span'] for o in graph['openings'] if o['wall_id']==w['id'])
        a,b=wall_points(w,vs);cursor=0
        for lo,hi in intervals+[[1,1]]:
            if lo>cursor:
                yield 'line',[[a[i]+t*(b[i]-a[i]) for i in (0,1)] for t in (cursor,lo)],None,'#111111',w['thickness']
            cursor=hi
    for o in graph['openings']:
        if o['kind']=='window': yield 'line',span_points(o,ws[o['wall_id']],vs),None,'#888888',detail_width


def overlay(graph, output):
    require_valid(graph)
    if Path(output).exists(): raise FileExistsError(output)
    im=Image.open(graph['source']['path']).convert('RGB');draw=ImageDraw.Draw(im);vs=index(graph['vertices'])
    for w in graph['walls']:draw.line([tuple(p) for p in wall_points(w,vs)],fill='#ff3030',width=2)
    for v in vs.values():
        x,y=v['xy'];draw.ellipse((x-2,y-2,x+2,y+2),fill='#ff3030')
    for o in graph['objects']:
        pts=[tuple(p) for p in o['outline']];draw.line(pts+[pts[0]],fill='#008cff',width=2)
    ws=index(graph['walls'])
    for o in graph['openings']:
        coords=span_points(o,ws[o['wall_id']],vs)
        draw.line([tuple(p) for p in coords],fill='#00ffff' if o['kind']=='window' else '#00dd55',width=4)
    for r in graph.get('open_connections',[]):draw.line([tuple(p) for p in r['segment']],fill='#ffd000',width=3)
    Path(output).parent.mkdir(parents=True,exist_ok=True);im.save(output)
    return {'output':str(output),'purpose':'source correspondence review overlay; not a floorplan deliverable'}


def label_issue(graph, s, face):
    if s['name'] is None:return None
    x,y=s['label_xy'];name=s['name'];box=face.getbbox(name)
    poly=[index(graph['vertices'])[k]['xy'] for k in s['boundary']]
    tw,th=box[2]-box[0],box[3]-box[1]
    text_rect=[[x-tw/2,y-th/2],[x+tw/2,y-th/2],[x+tw/2,y+th/2],[x-tw/2,y+th/2]]
    if not all(segment_inside(a,b,poly) for a,b in edges(text_rect)):
        return (f"{s['id']}: label does not fit its space; edit label position or canvas-relative typography")
    for obj in graph['objects']:
        op=obj['outline']
        from symbols import lines_for
        lines=edges(op)+[(a,b) for line in obj.get('detail_lines',[])+lines_for(obj) for a,b in zip(line,line[1:])]
        overlap=(any(contains(p,op) for p in text_rect) or any(contains(p,text_rect) for p in op)
                 or any(intersects(a,b,c,d) for a,b in edges(text_rect) for c,d in edges(op)))
        if overlap and obj['id'] not in s.get('label_inside_objects',[]):
            return (f"{s['id']}: label overlaps {obj['id']} footprint; move the label, never the object")
        if any(contains(a,text_rect) or contains(b,text_rect) or any(intersects(a,b,c,d) for c,d in edges(text_rect)) for a,b in lines):
            return (f"{s['id']}: label obscures {obj['id']} outline/detail; edit label position, never move the object")
    for kind,coords,fill,stroke,width in _paint(graph):
        if kind=='line' and stroke=='#111111':
            a,b=coords
            if contains(a,text_rect) or contains(b,text_rect) or any(intersects(a,b,c,d) for c,d in edges(text_rect)):
                return (f"{s['id']}: label obscures a wall")
    return None


def layout_labels(graph, font=None, label_font_px=None):
    """Find free label positions within owning spaces; never edit geometry."""
    require_valid(graph)
    result=deepcopy(graph);w,h=graph['source']['size']
    size=label_font_px or max(10,round(min(w,h)*.018))
    if type(size) is not int or not 1<=size<=min(w,h):raise ValueError('Invalid label font size')
    face=ImageFont.truetype(font or 'DejaVuSans.ttf',size);vs=index(result['vertices'])
    for s in result['spaces']:
        if s['name'] is None:continue
        if label_issue(result,s,face) is None:continue
        preferred=s['label_xy'];poly=[vs[k]['xy'] for k in s['boundary']];step=max(1,size//2)
        candidates=[[x,y] for x in range(math.ceil(min(p[0] for p in poly)),math.floor(max(p[0] for p in poly))+1,step)
                    for y in range(math.ceil(min(p[1] for p in poly)),math.floor(max(p[1] for p in poly))+1,step)
                    if contains([x,y],poly)]
        candidates.sort(key=lambda p:(math.dist(p,preferred),p[1],p[0]))
        for xy in candidates:
            s['label_xy']=xy
            if label_issue(result,s,face) is None:break
        else:raise ValueError(f"{s['id']}: no free label position at font {size}; inspect typography/uncertain footprints")
    require_valid(result)
    return result


def render(graph, output_dir, font=None, label_font_px=None):
    report=require_valid(graph)
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    targets=[out/('floorplan_symbolic'+ext) for ext in ('.png','.graph.json','.json')]
    if any(p.exists() for p in targets): raise FileExistsError('Choose a new output directory; never overwrite a reviewed version')
    w,h=graph['source']['size'];im=Image.new('RGB',(w,h),'white');draw=ImageDraw.Draw(im)
    for kind,coords,fill,stroke,width in _paint(graph):
        pts=[tuple(p) for p in coords]
        if kind=='line':
            draw.line(pts,fill=stroke,width=max(1,round(width)))
        else:
            draw.polygon(pts,fill=fill)
            if stroke: draw.line(pts+[pts[0]],fill=stroke,width=max(1,round(width)))
    if label_font_px is not None and (type(label_font_px) is not int or not 1<=label_font_px<=min(w,h)):
        raise ValueError('Label font size must be a positive source-pixel integer within the canvas')
    text_size=label_font_px or max(10,round(min(w,h)*0.018))
    try: face=ImageFont.truetype(font or 'DejaVuSans.ttf',text_size)
    except OSError:
        raise ValueError('A TrueType font is required; pass --font for your label language')
    for s in graph['spaces']:
        if s['name'] is None:continue
        x,y=s['label_xy'];name=s['name']
        issue=label_issue(graph,s,face)
        if issue: raise ValueError(issue)
        draw.text((x,y),name,fill='black',font=face,anchor='mm')
    im.save(targets[0]);save(targets[1],graph)
    record={'schema_version':2,'status':'rendered_needs_source_review','backend':'entity_graph_compiler',
            'input':graph['source']['path'],'input_sha256':graph['source']['sha256'],'size':[w,h],
            'graph_sha256':digest(targets[1]),'output_sha256':digest(targets[0]),
            'graph_validation':report,'geometry_transform':'identity','semantic_ground_truth':False,
            'render_style':{'label_font_px':text_size,'font':font or 'DejaVuSans.ttf','detail_stroke_px':max(1,round(min(w,h)/896))},
            'labels':{'named':sum(s['name'] is not None for s in graph['spaces']),
                      'intentionally_omitted':[s['id'] for s in graph['spaces'] if s['name'] is None]},
            'user_review':{'status':'pending'},'review':{'checks':{},'notes':['Deterministic rendering preserves graph coordinates; source correspondence not certified.']}}
    save(targets[2],record)
    return record


def apply_review(output_dir, review_path):
    out=Path(output_dir);record=load(out/'floorplan_symbolic.json');gpath=out/'floorplan_symbolic.graph.json'
    graph=load(gpath);report=require_valid(graph);review=load(review_path)
    expected={'input_sha256':digest(graph['source']['path']),'graph_sha256':digest(gpath),'output_sha256':digest(out/'floorplan_symbolic.png')}
    if any(record.get(k)!=v or review.get(k)!=v for k,v in expected.items()):raise ValueError('Review/artifact hashes differ; inspect the current version')
    if not review.get('reviewer') or not isinstance(review.get('notes'),list) or not review['notes']:raise ValueError('Reviewer and actual source-comparison notes required')
    checks=('geometry','openings_connectivity','fixtures_furniture','room_labels','dimensions','style')
    accepted=all(review.get('checks',{}).get(k) is True for k in checks) and not report['warnings']
    record.update(status='reviewed' if accepted else 'rendered_needs_source_review',review=review)
    history=out/'review-history';history.mkdir(exist_ok=True)
    save(history/(digest(review_path)+'.json'),review)
    save(out/'floorplan_symbolic.json',record)
    return {'status':record['status'],'graph_consistent':True,'source_review_passed':accepted,'warnings':report['warnings']}


def edit(graph, patch):
    result=deepcopy(graph)
    allowed={'vertices':{'xy'},'walls':{'thickness','internal_to','internal_evidence','basis','sources','evidence'},'spaces':{'name','label_xy','label_omission_reason','label_inside_objects','label_placement_reason','basis','evidence','sources'},'objects':{'outline','space_id','kind','detail_lines','glyph','parent_id','basis','evidence','sources'},'openings':{'span','connects','basis','evidence','sources'}}
    for change in patch:
        group,ident,field=change['group'],change['id'],change['field']
        if group not in allowed or field not in allowed[group]: raise ValueError('Unsupported edit')
        index(result[group])[ident][field]=change['value']
    require_valid(result)  # A shared vertex changes every wall and room referencing it.
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    for cmd in ('validate','render','overlay','query','compare','edit','layout-labels'):
        q=sub.add_parser(cmd);q.add_argument('--graph',required=True)
        if cmd=='render':q.add_argument('--output-dir',required=True);q.add_argument('--font');q.add_argument('--label-font-px',type=int)
        if cmd=='overlay':q.add_argument('--out',required=True)
        if cmd=='query':q.add_argument('--start',required=True);q.add_argument('--end',required=True)
        if cmd=='compare':q.add_argument('--proposal',required=True)
        if cmd=='edit':q.add_argument('--patch',required=True);q.add_argument('--out',required=True)
        if cmd=='layout-labels':q.add_argument('--out',required=True);q.add_argument('--font');q.add_argument('--label-font-px',type=int)
    q=sub.add_parser('review');q.add_argument('--output-dir',required=True);q.add_argument('--review',required=True)
    args=p.parse_args()
    try:
        if args.command=='review':
            print(json.dumps(apply_review(args.output_dir,args.review),ensure_ascii=False));return 0
        graph=load(args.graph)
        if args.command=='validate':
            result=validate(graph);print(json.dumps(result,ensure_ascii=False));return 0 if result['valid'] else 2
        if args.command=='render':result=render(graph,args.output_dir,args.font,args.label_font_px)
        elif args.command=='overlay':result=overlay(graph,args.out)
        elif args.command=='query':
            report=require_valid(graph)
            result={'path':reachable(graph,args.start,args.end),'provisional':bool(report['warnings']),
                    'warnings':report['warnings'],'scope':'Graph-derived reachability; not independent source verification'}
        elif args.command=='compare':
            require_valid(graph);proposal=load(args.proposal);require_valid(proposal);result=compare(graph,proposal)
        elif args.command=='layout-labels':
            if Path(args.out).exists():raise FileExistsError(args.out)
            result=layout_labels(graph,args.font,args.label_font_px);save(args.out,result)
        else:
            if Path(args.out).exists():raise FileExistsError(args.out)
            result=edit(graph,load(args.patch));save(args.out,result)
        print(json.dumps(result,ensure_ascii=False));return 0
    except (ValueError,KeyError,TypeError,OSError) as exc:
        p.exit(2,f'{type(exc).__name__}: {exc}\n')


if __name__=='__main__':
    raise SystemExit(main())
