import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import subprocess
import sys

from PIL import Image

import scene_graph as sg


def example(root):
    source=Path(root)/'source.png';Image.new('RGB',(200,160),'white').save(source)
    ev={'basis':'visual_verified','sources':[str(source)],'evidence':'Inspected source boundary/fixture.'}
    vertices=[{'id':f'v{i}','xy':p} for i,p in enumerate([[20,20],[100,20],[180,20],[180,140],[100,140],[20,140]])]
    walls=[{'id':f'w{i}','vertices':[f'v{a}',f'v{b}'],'thickness':4,**ev} for i,(a,b) in enumerate([(0,1),(1,2),(2,3),(3,4),(4,5),(5,0),(1,4)])]
    return {'schema_version':2,'coordinate_system':'source_pixels',
            'source':{'path':str(source),'sha256':sg.digest(source),'size':[200,160]},
            'metrics':{'status':'disabled','reason':'User policy'},'dimensions':[],
            'vertices':vertices,'walls':walls,
            'spaces':[{'id':'left','name':'Bedroom','kind':'room','boundary':['v0','v1','v4','v5'],'label_xy':[60,100],**ev},
                      {'id':'right','name':'Hall','kind':'room','boundary':['v1','v2','v3','v4'],'label_xy':[140,100],**ev}],
            'openings':[{'id':'door','kind':'door','wall_id':'w6','span':[0.3,0.5],'connects':['left','right'],**ev}],
            'objects':[{'id':'sink','kind':'sink','space_id':'left','outline':[[30,30],[45,30],[45,45],[30,45]],**ev}],
            'open_connections':[],'unresolved':[]}


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.g=example(self.root)
    def tearDown(self):self.tmp.cleanup()
    def invalid(self,g,substring):
        r=sg.validate(g);self.assertFalse(r['valid'],r);self.assertIn(substring,';'.join(r['errors']))
    def test_valid_graph_and_connectivity(self):
        self.assertTrue(sg.validate(self.g)['valid']);self.assertEqual(sg.reachable(self.g,'left','right'),['left','right'])
    def test_window_does_not_create_access(self):
        self.g['openings'][0]['kind']='window';self.assertIsNone(sg.reachable(self.g,'left','right'))
    def test_source_identity_is_checked(self):
        Image.new('RGB',(200,160),'black').save(self.g['source']['path']);self.invalid(self.g,'Source hash changed')
    def test_out_of_canvas_rejected(self):
        self.g['vertices'][0]['xy']=[-1,20];self.invalid(self.g,'invalid source coordinate')
    def test_self_intersecting_room_rejected(self):
        self.g['spaces'][0]['boundary']=['v0','v4','v1','v5'];self.invalid(self.g,'self-intersecting')
    def test_label_must_belong_to_room(self):
        self.g['spaces'][0]['label_xy']=[140,100];self.invalid(self.g,'label outside space')
    def test_intentionally_unnamed_space_retains_geometry_objects_and_paths(self):
        before=copy.deepcopy(self.g)
        s=self.g['spaces'][0];s.update(name=None,label_omission_reason='Function is not established');s.pop('label_xy')
        self.assertTrue(sg.validate(self.g)['valid']);self.assertEqual(sg.reachable(self.g,'left','right'),['left','right'])
        fixed=sg.layout_labels(self.g);self.assertNotIn('label_xy',fixed['spaces'][0])
        rec=sg.render(fixed,self.root/'unnamed');sg.render(before,self.root/'named')
        self.assertEqual(rec['labels'],{'named':1,'intentionally_omitted':['left']})
        self.assertEqual(fixed['objects'],before['objects']);self.assertEqual(fixed['vertices'],before['vertices'])
        from PIL import ImageChops
        with Image.open(self.root/'unnamed/floorplan_symbolic.png') as a,Image.open(self.root/'named/floorplan_symbolic.png') as b:
            box=ImageChops.difference(a,b).getbbox();self.assertIsNotNone(box)
            self.assertTrue(20<box[0]<box[2]<100 and 80<box[1]<box[3]<120)
            self.assertEqual(a.getpixel((20,80)),b.getpixel((20,80)))
    def test_omission_requires_explicit_null_and_reason(self):
        self.g['spaces'][0]['name']=None;self.invalid(self.g,'label_omission_reason')
        self.g['spaces'][0].pop('name');self.invalid(self.g,'name must be explicit')
    def test_named_space_still_needs_label_anchor(self):
        self.g['spaces'][0].pop('label_xy');self.invalid(self.g,'label outside space')
    def test_valid_omission_alone_does_not_block_review(self):
        self.g['spaces'][0].update(name=None,label_omission_reason='Do not assert an unknown function')
        rec=sg.render(self.g,self.root/'out')
        review={k:rec[k] for k in ['input_sha256','graph_sha256','output_sha256']}
        review.update(reviewer='Fixture reviewer',notes=['Known names correct; unknown area intentionally unlabeled'],checks={k:True for k in ['geometry','openings_connectivity','fixtures_furniture','room_labels','dimensions','style']})
        p=self.root/'review.json';sg.save(p,review)
        self.assertTrue(sg.apply_review(self.root/'out',p)['source_review_passed'])
    def test_opening_must_really_touch_both_rooms(self):
        self.g['openings'][0]['wall_id']='w0';self.invalid(self.g,'opening not on right')
    def test_duplicate_fixture_id_rejected(self):
        self.g['objects'].append(copy.deepcopy(self.g['objects'][0]));self.invalid(self.g,'Duplicate entity ids')
    def test_fixture_outside_room_rejected(self):
        self.g['objects'][0]['outline']=[[120,30],[140,30],[140,50],[120,50]];self.invalid(self.g,'outside owning space')
    def test_unrecorded_wall_crossing_rejected(self):
        ev={k:self.g['walls'][0][k] for k in ['basis','sources','evidence']}
        self.g['vertices'] += [{'id':'x','xy':[70,50]},{'id':'y','xy':[130,50]}]
        self.g['walls'].append({'id':'cross','vertices':['x','y'],'thickness':4,**ev});self.invalid(self.g,'junction')
    def test_wall_inside_zone_triggers_source_envelope_review(self):
        self.g['vertices'] += [{'id':'x','xy':[40,60]},{'id':'y','xy':[75,60]}]
        w={'id':'partial','vertices':['x','y'],'thickness':4,**{k:self.g['walls'][0][k] for k in ['basis','sources','evidence']}}
        self.g['walls'].append(w)
        report=sg.validate(self.g);self.assertTrue(report['valid']);self.assertTrue(any('wall inside left' in s for s in report['warnings']))
        w.update(internal_to=['left'],internal_evidence='Source shows short partial partition within the room')
        self.assertFalse(any('wall inside left' in s for s in sg.validate(self.g)['warnings']))
    def test_overlapping_openings_rejected(self):
        extra=copy.deepcopy(self.g['openings'][0]);extra['id']='door2';self.g['openings'].append(extra);self.invalid(self.g,'overlapping openings')
    def test_dimension_annotations_disabled(self):
        self.g['dimensions']=[{'value':5}];self.invalid(self.g,'Metrics must be disabled')
    def test_drift_and_fixture_changes_reported(self):
        other=copy.deepcopy(self.g);other['vertices'][0]['xy'][0]+=3;other['objects'][0]['outline'][0][0]+=5
        r=sg.compare(self.g,other);self.assertFalse(r['unchanged']);self.assertEqual(len(r['changes']),2)
        self.assertEqual(r['changes'][0]['displacement_px'],3)
    def test_shared_vertex_edit_updates_references(self):
        changed=sg.edit(self.g,[{'group':'vertices','id':'v0','field':'xy','value':[25,20]}])
        self.assertEqual(sg.wall_points(changed['walls'][0],sg.index(changed['vertices']))[0],[25,20])
        self.assertEqual(self.g['vertices'][0]['xy'],[20,20])
    def test_invalid_edit_is_transactional(self):
        before=copy.deepcopy(self.g)
        with self.assertRaises(ValueError):sg.edit(self.g,[{'group':'vertices','id':'v0','field':'xy','value':[-1,20]}])
        self.assertEqual(self.g,before)
    def test_png_renders_at_identity_coordinates(self):
        record=sg.render(self.g,self.root/'out')
        with Image.open(self.root/'out/floorplan_symbolic.png') as im:
            self.assertEqual(im.size,(200,160));self.assertEqual(im.getpixel((20,80)),(17,17,17))
            self.assertEqual(im.getpixel((100,65)),(239,235,229)) # Actual wall gap.
            self.assertEqual(im.getpixel((5,5)),(255,255,255))
        self.assertEqual(record['status'],'rendered_needs_source_review')
        self.assertEqual(record['user_review']['status'],'pending')
        self.assertFalse(list((self.root/'out').glob('*.svg')))
        with self.assertRaises(FileExistsError):sg.render(self.g,self.root/'out')
    def test_repeat_render_has_identical_geometry_and_bytes(self):
        a=sg.render(self.g,self.root/'a');b=sg.render(self.g,self.root/'b');self.assertEqual(a['output_sha256'],b['output_sha256'])
    def test_object_edge_cannot_escape_concave_space(self):
        poly=[[0,0],[10,0],[10,10],[7,10],[7,3],[3,3],[3,10],[0,10]]
        self.assertTrue(sg.contains([1,8],poly));self.assertTrue(sg.contains([9,8],poly))
        self.assertFalse(sg.segment_inside([1,8],[9,8],poly))
    def test_partial_collinear_wall_blocks_open_connection(self):
        self.assertTrue(sg.blocks_connection([100,20],[100,140],[100,20],[100,60]))
        self.assertFalse(sg.blocks_connection([100,60],[100,140],[100,20],[100,60]))
        self.assertTrue(sg.blocks_connection([50,80],[150,80],[100,20],[100,140]))
    def test_detail_cannot_escape_fixture(self):
        self.g['objects'][0]['detail_lines']=[[[32,32],[70,70]]];self.invalid(self.g,'detail leaves')
    def test_label_cannot_obscure_object_line(self):
        self.g['spaces'][0]['label_xy']=[45,42]
        with self.assertRaisesRegex(ValueError,'overlaps|obscures'):sg.render(self.g,self.root/'out')
        self.assertFalse((self.root/'out/floorplan_symbolic.png').exists())
    def test_label_needs_explicit_permission_for_empty_object_interior(self):
        self.g['objects'][0]['outline']=[[22,22],[98,22],[98,138],[22,138]]
        with self.assertRaisesRegex(ValueError,'overlaps'):sg.render(self.g,self.root/'rejected')
        self.g['spaces'][0].update(label_inside_objects=['sink'],label_placement_reason='Test full-room outline leaves no other label area')
        sg.render(self.g,self.root/'out')
        self.assertTrue((self.root/'out/floorplan_symbolic.png').exists())
    def test_label_exception_does_not_allow_covering_object_strokes(self):
        self.g['spaces'][0].update(label_xy=[45,42],label_inside_objects=['sink'],label_placement_reason='Test exception')
        with self.assertRaisesRegex(ValueError,'obscures'):sg.render(self.g,self.root/'out')
    def test_label_exception_cannot_name_another_spaces_object(self):
        self.g['spaces'][1].update(label_inside_objects=['sink'],label_placement_reason='Wrong owner')
        self.invalid(self.g,'own objects')
    def test_label_layout_changes_only_label_positions(self):
        self.g['spaces'][0]['label_xy']=[45,42]
        fixed=sg.layout_labels(self.g)
        changes=sg.compare(self.g,fixed)['changes']
        self.assertTrue(changes);self.assertTrue(all(c.get('field')=='label_xy' for c in changes))
        sg.render(fixed,self.root/'out')
    def test_review_is_bound_to_actual_versions(self):
        rec=sg.render(self.g,self.root/'out')
        review={k:rec[k] for k in ['input_sha256','graph_sha256','output_sha256']}
        review.update(reviewer='Test reviewer',notes=['Fixture comparison against test source'],checks={k:True for k in ['geometry','openings_connectivity','fixtures_furniture','room_labels','dimensions','style']})
        p=self.root/'review.json';sg.save(p,review)
        self.assertTrue(sg.apply_review(self.root/'out',p)['source_review_passed'])
        Image.new('RGB',(200,160),'black').save(self.root/'out/floorplan_symbolic.png')
        with self.assertRaisesRegex(ValueError,'hashes differ'):sg.apply_review(self.root/'out',p)
    def test_unresolved_graph_cannot_be_promoted_by_all_true_checks(self):
        self.g['unresolved']=['Unknown door opening']
        rec=sg.render(self.g,self.root/'out')
        review={k:rec[k] for k in ['input_sha256','graph_sha256','output_sha256']}
        review.update(reviewer='Test reviewer',notes=['Cannot verify door'],checks={k:True for k in ['geometry','openings_connectivity','fixtures_furniture','room_labels','dimensions','style']})
        p=self.root/'review.json';sg.save(p,review)
        result=sg.apply_review(self.root/'out',p)
        self.assertFalse(result['source_review_passed']);self.assertEqual(result['status'],'rendered_needs_source_review')
    def test_overlay_does_not_change_source(self):
        before=sg.digest(self.g['source']['path']);sg.overlay(self.g,self.root/'overlay.png')
        self.assertEqual(sg.digest(self.g['source']['path']),before)
        with Image.open(self.root/'overlay.png') as im:
            self.assertEqual(im.size,(200,160));self.assertEqual(im.getpixel((100,65)),(0,221,85))
    def test_font_size_is_explicit_and_does_not_transform_geometry(self):
        rec=sg.render(self.g,self.root/'out',label_font_px=12)
        self.assertEqual(rec['render_style']['label_font_px'],12)
        with Image.open(self.root/'out/floorplan_symbolic.png') as im:self.assertEqual(im.getpixel((20,80)),(17,17,17))
    def test_cli_query_exposes_uncertain_reachability(self):
        self.g['unresolved']=['Door needs source cross-check'];p=self.root/'graph.json';sg.save(p,self.g)
        result=subprocess.run([sys.executable,str(Path(sg.__file__)),'query','--graph',str(p),'--start','left','--end','right'],capture_output=True,text=True,check=True)
        data=json.loads(result.stdout);self.assertTrue(data['provisional']);self.assertEqual(data['path'],['left','right'])
    def test_audit_rechecks_graph_and_review_version(self):
        import render2map as legacy
        from types import SimpleNamespace
        src=self.root/'scene/rgb_td/rgb_td_mirror.png';src.parent.mkdir(parents=True)
        Image.new('RGB',(200,160),'white').save(src)
        self.g['source']={'path':str(src),'sha256':sg.digest(src),'size':[200,160]}
        out=self.root/'scene/floorplan_symbolic';rec=sg.render(self.g,out)
        review={k:rec[k] for k in ['input_sha256','graph_sha256','output_sha256']}
        review.update(reviewer='Fixture reviewer',notes=['Test source inspected'],checks={k:True for k in legacy.CHECKS})
        rp=self.root/'review.json';sg.save(rp,review);sg.apply_review(out,rp)
        args=SimpleNamespace(root=str(self.root),dataset='fpstru3d',pattern=None,out=str(self.root/'audit.json'))
        legacy.audit(args);self.assertEqual(sg.load(args.out)['scenes'][0]['output_status'],'accepted')
        graph=sg.load(out/'floorplan_symbolic.graph.json');graph['vertices'][0]['xy'][0]+=1;sg.save(out/'floorplan_symbolic.graph.json',graph)
        legacy.audit(args);self.assertEqual(sg.load(args.out)['scenes'][0]['output_status'],'unverified_output')


if __name__=='__main__':unittest.main()
