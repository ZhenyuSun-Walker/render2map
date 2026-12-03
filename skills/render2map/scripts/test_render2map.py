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

    def test_unlabeled_scene_prepares_and_finalizes(self):
        self.evidence['rooms'] = []
        self.evidence['label_omission_reason'] = 'No room function is visually supported.'
        r.write(self.ep, self.evidence)
        args = self.finalize_args()
        prompt = (self.root/'work/prompt.txt').read_text()
        self.assertIn('draw no text or', prompt)
        self.assertIn('still convert all visible geometry', prompt)
        r.finalize(args)
        record = r.read(self.root/'out/floorplan_symbolic.json')
        self.assertEqual(record['evidence']['rooms'], [])
        self.assertFalse(record['semantic_ground_truth'])
        self.assertEqual(record['status'], 'reviewed')

    def test_empty_labels_need_an_explicit_reason(self):
        self.evidence['rooms'] = []
        with self.assertRaisesRegex(ValueError, 'label_omission_reason'):
            r.validate_evidence(self.evidence, (100, 100))

    def test_missing_room_list_is_not_an_unlabeled_scene(self):
        del self.evidence['rooms']
        with self.assertRaisesRegex(ValueError, 'rooms list'):
            r.validate_evidence(self.evidence, (100, 100))

    def test_dimensions_rejected_for_every_method(self):
        for method in ('fpstru3d_plane', 'orthographic', 'source_geometry'):
            with self.subTest(method=method):
                e = copy.deepcopy(self.evidence)
                e['metrics'] = {'status': 'available'}
                e['dimensions'] = [{'method': method, 'metadata_path': '/not/read', 'label': '5 m'}]
                with self.assertRaisesRegex(ValueError, 'disabled for all datasets'):
                    r.validate_evidence(e, (100, 100))

    def test_audit_does_not_read_calibration_for_any_dataset(self):
        for dataset in ('fpstru3d', 'tdhm3d', 'realsee', 'generic'):
            with self.subTest(dataset=dataset):
                scene = self.root/dataset/'scene'
                (scene/'rgb_td').mkdir(parents=True)
                name = 'rgb_td_mirror.png' if dataset == 'fpstru3d' else 'rgb_td.png'
                Image.new('RGB', (100, 100), 'white').save(scene/'rgb_td'/name)
                (scene/'camera_plan').mkdir()
                (scene/'camera_plan/camera_params_plan.json').write_text('invalid JSON must not be parsed')
                (scene/'rgb_td/render.log').write_text('invalid scale must not be parsed')
                out = self.root/(dataset+'.json')
                r.audit(argparse.Namespace(root=str(scene.parent), dataset=dataset, pattern=None, out=str(out)))
                row = r.read(out)['scenes'][0]
                self.assertEqual(row['metric_status'], 'disabled')
                self.assertNotIn('error', row)

    def test_old_reviewed_metric_output_is_not_accepted(self):
        scene = self.root/'dataset/scene'
        (scene/'rgb_td').mkdir(parents=True)
        src = scene/'rgb_td/rgb_td.png'
        Image.new('RGB', (100, 100), 'white').save(src)
        out = scene/'floorplan_symbolic'
        out.mkdir()
        dst = out/'floorplan_symbolic.png'
        Image.new('RGB', (100, 100), 'white').save(dst)
        e = copy.deepcopy(self.evidence)
        e['metrics'] = {'status': 'available'}
        e['dimensions'] = [{'method': 'source_geometry', 'label': '5 m'}]
        r.write(out/'floorplan_symbolic.json', {'status': 'reviewed',
            'input_sha256': r.digest(src), 'output_sha256': r.digest(dst), 'evidence': e})
        report = self.root/'audit.json'
        r.audit(argparse.Namespace(root=str(scene.parent), dataset='generic', pattern=None, out=str(report)))
        self.assertEqual(r.read(report)['scenes'][0]['output_status'], 'unverified_output')

    def test_disabled_metrics_prepare_without_dimensions(self):
        e = copy.deepcopy(self.evidence)
        e['metrics'] = {'status': 'disabled', 'reason': 'Room labels only'}
        r.write(self.ep, e)
        self.prepare()
        self.assertEqual(r.read(self.root/'work/job.json')['evidence']['dimensions'], [])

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
