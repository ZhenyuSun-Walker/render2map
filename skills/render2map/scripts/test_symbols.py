from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from PIL import Image
import scene_graph as sg
from symbols import lines_for
from test_scene_graph import example


class SymbolTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.g=example(self.root)
        o=self.g['objects'][0]
        o['glyph']={'name':'sink','basis':'visual_verified','sources':[self.g['source']['path']],
                    'evidence':'One basin visible','frame':deepcopy(o['outline']),'basin_count':1}
    def tearDown(self):self.temp.cleanup()
    def test_glyph_changes_internal_pixels_not_entity_footprint(self):
        original=deepcopy(self.g);original['objects'][0].pop('glyph')
        a=sg.render(original,self.root/'a');b=sg.render(self.g,self.root/'b')
        self.assertNotEqual(a['output_sha256'],b['output_sha256'])
        self.assertEqual(original['objects'][0]['outline'],self.g['objects'][0]['outline'])
        for line in lines_for(self.g['objects'][0]):
            self.assertTrue(all(sg.segment_inside(a,b,self.g['objects'][0]['outline']) for a,b in zip(line,line[1:])))
    def test_wrong_category_and_unknown_category_cannot_get_glyph(self):
        self.g['objects'][0]['glyph']['name']='bathtub'
        self.assertFalse(sg.validate(self.g)['valid'])
        self.g['objects'][0]['glyph']['name']='sink';self.g['objects'][0]['glyph']['basis']='unresolved'
        self.assertFalse(sg.validate(self.g)['valid'])
    def test_frame_cannot_escape_outline(self):
        self.g['objects'][0]['glyph']['frame'][0]=[20,20]
        self.assertFalse(sg.validate(self.g)['valid'])
    def test_sink_count_must_be_observed(self):
        self.g['objects'][0]['glyph'].pop('basin_count')
        self.assertFalse(sg.validate(self.g)['valid'])
    def test_bed_head_direction_is_required_and_controls_internal_strokes(self):
        o=self.g['objects'][0];o['kind']='bed';o['glyph'].update(name='bed')
        self.assertFalse(sg.validate(self.g)['valid'])
        o['glyph'].update(head_edge=1,orientation_evidence='Pillow at right source edge',pillow_count=1)
        self.assertTrue(sg.validate(self.g)['valid'])
        lines=lines_for(o);self.assertGreater(lines[0][0][0],40)
    def test_bad_glyph_type_fails_validation_without_crashing(self):
        self.g['objects'][0]['glyph']=[]
        self.assertFalse(sg.validate(self.g)['valid'])
    def test_supported_glyphs_stay_inside_a_skewed_observed_frame(self):
        for kind in ['bed','sink','toilet','bathtub','shower','sofa','chair','cooktop']:
            with self.subTest(kind=kind):
                g=deepcopy(self.g);o=g['objects'][0];o['kind']=kind
                o['glyph'].update(name=kind,frame=[[31,31],[44,32],[43,44],[32,43]],
                                  head_edge=1,orientation_evidence='Observed right edge',basin_count=1)
                self.assertTrue(sg.validate(g)['valid'])
                sg.render(g,self.root/kind)
                self.assertEqual(len(g['objects']),1)
                self.assertTrue(all(sg.segment_inside(a,b,o['outline']) for line in lines_for(o) for a,b in zip(line,line[1:])))
    def test_part_must_belong_to_container_in_same_space(self):
        child=self.g['objects'][0];parent=deepcopy(child);parent.pop('glyph');parent.update(id='counter',kind='counter',outline=[[25,25],[50,25],[50,50],[25,50]])
        child['parent_id']='counter';self.g['objects'].append(parent)
        self.assertTrue(sg.validate(self.g)['valid'])
        sg.render(self.g,self.root/'out') # Parent is deliberately after the child in JSON.
        with Image.open(self.root/'out/floorplan_symbolic.png') as im:
            self.assertEqual(im.getpixel((30,40)),(119,119,119))
        parent['space_id']='right';self.assertFalse(sg.validate(self.g)['valid'])
    def test_part_cycles_are_rejected(self):
        child=self.g['objects'][0];parent=deepcopy(child);parent['id']='counter';parent.pop('glyph')
        child['parent_id']='counter';parent['parent_id']=child['id'];self.g['objects'].append(parent)
        self.assertFalse(sg.validate(self.g)['valid'])
    def test_large_canvas_detail_strokes_remain_visible_without_moving_outline(self):
        g=deepcopy(self.g);g['objects'][0].pop('glyph')
        for v in g['vertices']:v['xy']=[v['xy'][0]*20.48,v['xy'][1]*25.6]
        for s in g['spaces']:s['label_xy']=[s['label_xy'][0]*20.48,s['label_xy'][1]*25.6]
        for o in g['objects']:o['outline']=[[p[0]*20.48,p[1]*25.6] for p in o['outline']]
        source=self.root/'large.png';Image.new('RGB',(4096,4096),'white').save(source)
        g['source']={'path':str(source),'size':[4096,4096],'sha256':sg.digest(source)}
        before=deepcopy(g['objects'][0]['outline']);r=sg.render(g,self.root/'large')
        self.assertEqual(r['render_style']['detail_stroke_px'],5)
        self.assertEqual(g['objects'][0]['outline'],before)
        with Image.open(self.root/'large/floorplan_symbolic.png') as im:
            self.assertEqual(im.size,(4096,4096));self.assertEqual(im.getpixel((616,1024)),(119,119,119))


if __name__=='__main__':unittest.main()
