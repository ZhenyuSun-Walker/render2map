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

    def test_fp_camera_dimensions_rejected_without_reading_metadata(self):
        dim = {'method': 'fpstru3d_plane', 'metadata_path': '/nonexistent/camera.json',
               'plane_z_mm': 2800, 'plane_evidence': 'Claimed wall height',
               'endpoints_px': [[10, 20], [90, 20]], 'approximate': True}
        with self.assertRaisesRegex(ValueError, 'camera_plan is untrusted'):
            r.dimension_value(dim, (100, 100))

    def test_fp_audit_ignores_unreadable_camera_metadata(self):
        scene = self.root/'dataset/stru3d_test'
        (scene/'rgb_td').mkdir(parents=True)
        Image.new('RGB', (100, 100), 'white').save(scene/'rgb_td/rgb_td_mirror.png')
        (scene/'camera_plan').mkdir()
        (scene/'camera_plan/camera_params_plan.json').write_text('invalid JSON must never be parsed')
        out = self.root/'audit.json'
        r.audit(argparse.Namespace(root=str(scene.parent), dataset='fpstru3d', pattern=None, out=str(out)))
        row = r.read(out)['scenes'][0]
        self.assertEqual(row['metric_status'], 'unusable')
        self.assertNotIn('error', row)
        self.assertNotIn('mm_per_pixel', row)
        self.assertIsNone(row['metadata'])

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
