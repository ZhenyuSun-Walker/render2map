"""Tests for measurement and artifact integrity, without image generation calls."""
import argparse
import copy
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image
import render2map as r


class Render2MapTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root/'source.png'
        self.style = self.root/'style.png'
        Image.new('RGB', (100, 100), 'white').save(self.source)
        Image.new('RGB', (20, 20), 'white').save(self.style)
        self.evidence = {'schema_version': 1, 'rooms': [
            {'id': 'r1', 'name': 'Bedroom', 'label_xy': [50, 50],
             'basis': 'visual_verified', 'sources': [str(self.source)],
             'evidence': 'Bed visible.'}],
            'metrics': {'status': 'absent', 'reason': 'No calibration'},
            'dimensions': [], 'unresolved': []}
        self.ep = self.root/'evidence.json'
        r.write(self.ep, self.evidence)

    def prepare(self):
        r.prepare(argparse.Namespace(input=str(self.source), evidence=str(self.ep),
            work_dir=str(self.root/'work'), output_dir=str(self.root/'out'),
            style=str(self.style), backend='imagegen'))

    def finalize_args(self, size=(200, 200), draft=False):
        self.prepare()
        candidate = self.root/'candidate.png'
        Image.new('RGB', size, 'white').save(candidate)
        review = self.root/'review.json'
        r.write(review, {'reviewer': 'test fixture', 'notes': ['Synthetic fixture'],
                         'checks': {k: True for k in r.CHECKS}})
        return argparse.Namespace(job=str(self.root/'work/job.json'),
            candidate=str(candidate), review=str(review), draft=draft)

    def test_projection_and_height_correction(self):
        d = {'scene_mapping': {'resolution': 100, 'cam_height_mm': 8000,
            'scale_pixels_per_mm': 0.1, 'mm_per_pixel': 10, 'center_mm': [0, 0]},
            'cameras': [{'original_world_coords': {'x_mm': 100, 'y_mm': 200, 'z_mm': 4000},
                         'position_plan': {'u': 30, 'v': 90}}]}
        self.assertEqual(r.projection_check(d), 0)
        meta = self.root/'meta.json'
        r.write(meta, d)
        dim = {'method': 'fpstru3d_plane', 'metadata_path': str(meta),
            'plane_z_mm': 4000, 'plane_evidence': 'Synthetic known plane',
            'endpoints_px': [[10, 20], [90, 20]], 'approximate': True}
        self.assertAlmostEqual(r.dimension_value(dim, (100, 100)), 0.4)
        d['cameras'][0]['position_plan']['u'] += 2
        with self.assertRaises(ValueError):
            r.projection_check(d)

    def test_missing_metrics_cannot_have_dimension(self):
        e = copy.deepcopy(self.evidence)
        e['dimensions'] = [{'label': '5 m'}]
        with self.assertRaises(ValueError):
            r.validate_evidence(e, (100, 100))

    def test_realsee_scale_requires_matching_raster(self):
        p = self.root/'render.log'
        p.write_text('Saved preview.pending.png: 4096 x 4096 pixels, 0.005 m/pixel, points retained\n')
        self.assertEqual(r.orthographic_scale(p, 'realsee', (4096, 4096)), 0.005)
        with self.assertRaises(ValueError):
            r.orthographic_scale(p, 'realsee', (896, 896))
        p.write_text('floor height 2.8 m; no raster scale')
        with self.assertRaises(ValueError):
            r.orthographic_scale(p, 'realsee', (4096, 4096))

    def test_tdhm3d_orthographic_scale_and_pixel_length(self):
        p = self.root/'camera.json'
        data = {'floor_mapping': {'resolution': 100, 'ortho_mapping': {
            'scale': 10, 'meters_per_pixel': .1, 'pixel_u_min': 5, 'pixel_v_min': 5,
            'obj_x_min': 0, 'obj_y_max': 10}}, 'cameras': [{
                'obj_coords': {'obj_x': 2, 'obj_y': 7},
                'position_plan': {'u': 25, 'v': 35}}]}
        r.write(p, data)
        dim = {'method': 'orthographic', 'calibration_kind': 'tdhm3d',
               'metadata_path': str(p), 'approximate': True,
               'registration_evidence': 'Synthetic known registration',
               'endpoints_px': [[0, 0], [30, 40]]}
        self.assertEqual(r.dimension_value(dim, (100, 100)), 5)
        data['cameras'][0]['position_plan']['v'] = 36
        r.write(p, data)
        with self.assertRaises(ValueError):
            r.dimension_value(dim, (100, 100))

    def test_prompt_does_not_embed_provenance_or_review_commentary(self):
        evidence = copy.deepcopy(self.evidence)
        evidence['rooms'][0]['evidence'] = 'PRIVATE_REVIEW_MARKER'
        r.write(self.ep, evidence)
        self.prepare()
        prompt = (self.root/'work/prompt.txt').read_text()
        self.assertNotIn('PRIVATE_REVIEW_MARKER', prompt)
        self.assertNotIn(str(self.source), prompt)
        self.assertIn('Bedroom', prompt)

    def test_finalize_resizes_and_preserves_input_and_existing_output(self):
        args = self.finalize_args()
        before = r.digest(self.source)
        r.finalize(args)
        png = self.root/'out/floorplan_symbolic.png'
        with Image.open(png) as im:
            self.assertEqual(im.size, (100, 100))
        self.assertEqual(before, r.digest(self.source))
        self.assertFalse(r.read(self.root/'out/floorplan_symbolic.json')['semantic_ground_truth'])
        with self.assertRaises(FileExistsError):
            r.finalize(args)

    def test_aspect_ratio_rejected(self):
        args = self.finalize_args(size=(200, 100))
        with self.assertRaises(ValueError):
            r.finalize(args)
        self.assertFalse((self.root/'out/floorplan_symbolic.png').exists())

    def test_changed_source_rejected(self):
        args = self.finalize_args()
        Image.new('RGB', (100, 100), 'black').save(self.source)
        with self.assertRaises(ValueError):
            r.finalize(args)

    def test_failed_review_only_exports_as_candidate(self):
        args = self.finalize_args()
        review = r.read(args.review)
        review['checks']['geometry'] = False
        r.write(args.review, review)
        with self.assertRaises(ValueError):
            r.finalize(args)
        args.draft = True
        r.finalize(args)
        self.assertEqual(r.read(self.root/'out/floorplan_symbolic.candidate.json')['status'],
                         'candidate_needs_review')
        self.assertFalse((self.root/'out/floorplan_symbolic.png').exists())


if __name__ == '__main__':
    unittest.main()
