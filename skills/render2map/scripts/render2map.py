#!/usr/bin/env python3
"""Evidence, prompt preparation and reviewed artifact handling; no image API calls."""
import argparse
from collections import Counter
import hashlib
import json
import math
import re
from pathlib import Path
import tempfile

from PIL import Image

CHECKS = ('geometry', 'openings_connectivity', 'fixtures_furniture',
          'room_labels', 'dimensions', 'style')
BASE = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def positive(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def projection_check(data):
    """Check internal camera metadata consistency, not RGB registration."""
    m = data['scene_mapping']
    h, s, r = m['cam_height_mm'], m['scale_pixels_per_mm'], m['resolution']
    if not all(positive(v) for v in [h, s, r, m['mm_per_pixel']]):
        raise ValueError('Invalid calibration values')
    if not math.isclose(s * m['mm_per_pixel'], 1, rel_tol=1e-5):
        raise ValueError('Inconsistent reciprocal pixel scales')
    cx, cy = m['center_mm']
    errors = []
    for cam in data['cameras']:
        w, p = cam['original_world_coords'], cam['position_plan']
        if not all(math.isfinite(w[k]) for k in ['x_mm', 'y_mm', 'z_mm']) or w['z_mm'] >= h:
            raise ValueError('Invalid camera world position')
        f = s * h / (h-w['z_mm'])
        u, v = r/2 - (w['x_mm']-cx)*f, r/2 + (w['y_mm']-cy)*f
        errors.append(math.hypot(u-p['u'], v-p['v']))
    if not errors or not math.isfinite(max(errors)) or max(errors) > 0.1:
        raise ValueError('Projection convention not verified against cameras')
    return max(errors)


def orthographic_scale(path, kind, size):
    """Read explicit dataset calibration; verify internal raster conventions."""
    if kind == 'tdhm3d':
        data = read(path)
        floor = data['floor_mapping']
        m = floor['ortho_mapping']
        if tuple(size) != (floor['resolution'], floor['resolution']):
            raise ValueError('TDHM3D calibration resolution differs from RGB')
        scale, mpp = m['scale'], m['meters_per_pixel']
        if not positive(scale) or not positive(mpp) or not math.isclose(scale*mpp, 1, rel_tol=1e-5):
            raise ValueError('Invalid TDHM3D reciprocal scales')
        errors = []
        for cam in data['cameras']:
            xyz, uv = cam['obj_coords'], cam['position_plan']
            u = m['pixel_u_min'] + (xyz['obj_x']-m['obj_x_min'])*scale
            v = m['pixel_v_min'] + (m['obj_y_max']-xyz['obj_y'])*scale
            errors.append(math.hypot(u-uv['u'], v-uv['v']))
        if not errors or not math.isfinite(max(errors)) or max(errors) > 0.1:
            raise ValueError('TDHM3D camera projection convention is inconsistent')
        return mpp
    if kind == 'realsee':
        log = Path(path).read_text(encoding='utf-8')
        matches = re.findall(r'(\d+)\s*x\s*(\d+)\s*pixels,\s*([\d.eE+-]+)\s*m/pixel', log)
        if not matches:
            raise ValueError('No explicit metric raster scale in RealSee render log')
        w, h, mpp = matches[-1]
        if tuple(size) != (int(w), int(h)) or not positive(float(mpp)):
            raise ValueError('RealSee render log does not match raster dimensions')
        return float(mpp)
    raise ValueError('Unsupported orthographic calibration kind')


def dimension_value(d, size):
    if d['method'] == 'orthographic':
        if d.get('approximate') is not True or not d.get('registration_evidence'):
            raise ValueError('Image tracing needs approximation and RGB registration evidence')
        mpp = orthographic_scale(d['metadata_path'], d['calibration_kind'], size)
        a, b = d['endpoints_px']
        return math.hypot(a[0]-b[0], a[1]-b[1])*mpp
    if d['method'] == 'source_geometry':
        if not d.get('evidence'):
            raise ValueError('Dimension needs source geometry, units and calculation')
        return d['value_m']
    if d['method'] != 'fpstru3d_plane':
        raise ValueError('Unsupported measurement method')
    data = read(d['metadata_path'])
    projection_check(data)
    m = data['scene_mapping']
    if size != (m['resolution'], m['resolution']):
        raise ValueError('Calibration resolution differs from input')
    z, h = d['plane_z_mm'], m['cam_height_mm']
    if not math.isfinite(z) or z >= h or not d.get('plane_evidence'):
        raise ValueError('A verified measurement plane below the camera is required')
    if d.get('approximate') is not True:
        raise ValueError('Image-traced dimensions must be approximate')
    a, b = d['endpoints_px']
    return math.hypot(a[0]-b[0], a[1]-b[1]) * m['mm_per_pixel'] * (h-z)/h / 1000


def validate_evidence(e, size):
    if e.get('schema_version') != 1 or not e.get('rooms'):
        raise ValueError('Expected schema_version 1 and a nonempty room inventory')

    def point(p):
        if len(p) != 2 or not all(isinstance(v, (float, int)) and math.isfinite(v) for v in p):
            raise ValueError('Invalid image coordinate')
        if not 0 <= p[0] < size[0] or not 0 <= p[1] < size[1]:
            raise ValueError('Coordinate outside input image')

    ids = set()
    for room in e['rooms']:
        if not room.get('id') or room['id'] in ids:
            raise ValueError('Room ids must be unique and nonempty')
        ids.add(room['id'])
        if not room.get('name') or room.get('basis') not in (
            'dataset_annotation', 'user_confirmed', 'visual_verified', 'unresolved'):
            raise ValueError('Room needs a name and a supported evidence basis')
        if not room.get('sources') or not room.get('evidence'):
            raise ValueError('Room needs sources and supporting evidence')
        point(room['label_xy'])
    metrics, dims = e['metrics'], e.get('dimensions', [])
    if metrics['status'] not in ('available', 'absent', 'unusable'):
        raise ValueError('Invalid metric status')
    if metrics['status'] == 'available' and not dims:
        raise ValueError('Available metrics need selected dimensions')
    if metrics['status'] != 'available' and (dims or not metrics.get('reason')):
        raise ValueError('Unavailable metrics need a reason and no dimensions')
    for d in dims:
        if len(d['endpoints_px']) != 2 or not positive(d['value_m']):
            raise ValueError('Invalid measurement')
        for p in d['endpoints_px']:
            point(p)
        calculated = dimension_value(d, size)
        if not positive(calculated) or not math.isclose(calculated, d['value_m'], rel_tol=1e-6, abs_tol=1e-6):
            raise ValueError('Dimension differs from its source calculation')
        if d.get('approximate'):
            expected = f'≈{calculated:.1f} m'
        else:
            expected = f'{calculated:.2f} m'
        if d['label'] != expected:
            raise ValueError(f'Dimension text must be {expected!r}')
        if not d.get('kind') or not d.get('evidence'):
            raise ValueError('Dimension needs a measurement kind and evidence')


def audit(args):
    root = Path(args.root).resolve()
    rows = []
    pattern = args.pattern or ('*/rgb_td/rgb_td_mirror.png' if args.dataset == 'fpstru3d' else '*/rgb_td/rgb_td.png')
    for src in sorted(root.glob(pattern)):
        row = {'input': str(src), 'scene': src.parent.parent.name}
        try:
            with Image.open(src) as im:
                row['size'] = list(im.size)
                im.verify()
            meta = src.parent.parent / 'camera_plan/camera_params_plan.json'
            row['metadata'] = str(meta) if meta.exists() else None
            row['metric_status'] = 'not_inspected_requires_adapter' if args.dataset == 'generic' else 'absent'
            row['room_semantics'] = 'not_detected'
            if args.dataset in ('tdhm3d', 'realsee'):
                meta = (src.parent.parent/'camera_plan/camera_params_plan.json' if args.dataset == 'tdhm3d'
                        else src.parent/'render.log')
                row['metadata'] = str(meta) if meta.exists() else None
                if meta.exists():
                    row['metric_status'] = 'present_requires_rgb_registration'
                    try:
                        row['meters_per_pixel'] = orthographic_scale(meta, args.dataset, row['size'])
                    except (ValueError, KeyError, TypeError) as err:
                        row['metric_status'] = 'unusable'
                        row['projection_error'] = str(err)
            elif args.dataset == 'fpstru3d' and meta.exists():
                d = read(meta)
                row['metadata_keys'] = sorted(d)
                m = d.get('scene_mapping', {})
                if positive(m.get('mm_per_pixel')):
                    row['metric_status'] = 'present_requires_plane_and_rgb_registration'
                    row['mm_per_pixel'] = m['mm_per_pixel']
                    try:
                        row['projection_residual_px'] = projection_check(d)
                    except (ValueError, KeyError, TypeError) as err:
                        row['projection_error'] = str(err)
                row['room_semantics'] = 'requires_inspection' if any(k in d for k in ('rooms', 'semantics', 'room_types')) else 'not_in_camera_json'
            out = src.parent.parent / 'floorplan_symbolic'
            final, record = out/'floorplan_symbolic.png', out/'floorplan_symbolic.json'
            row['output_status'] = 'pending'
            if final.exists():
                row['output_status'] = 'unverified_output'
                if record.exists():
                    provenance = read(record)
                    if (provenance.get('status') == 'reviewed'
                            and provenance.get('output_sha256') == digest(final)
                            and provenance.get('input_sha256') == digest(src)):
                        row['output_status'] = 'accepted'
            elif (out/'floorplan_symbolic.candidate.png').exists():
                row['output_status'] = 'candidate'
        except (OSError, ValueError, KeyError, TypeError) as err:
            row['error'] = str(err)
        rows.append(row)
    summary = {'count': len(rows), 'metric_status': dict(Counter(r.get('metric_status', 'error') for r in rows)),
               'output_status': dict(Counter(r.get('output_status', 'error') for r in rows))}
    write(args.out, {'root': str(root), 'dataset': args.dataset, 'pattern': pattern, 'summary': summary, 'scenes': rows})
    print(json.dumps(summary))


def prepare(args):
    src = Path(args.input).resolve()
    with Image.open(src) as im:
        size = im.size
    e = read(args.evidence)
    validate_evidence(e, size)
    work = Path(args.work_dir).resolve()
    if (work/'job.json').exists():
        raise FileExistsError('Job exists; use another work directory')
    output = Path(args.output_dir).resolve() if args.output_dir else src.parent.parent/'floorplan_symbolic'
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=output) as probe:
        probe.write(b'writable')
    style = Path(args.style).resolve() if args.style else BASE/'assets/style-reference.png'
    if not style.is_file():
        raise FileNotFoundError(style)
    guidance = {
        'rooms': [{'name': room['name'], 'label_xy': room['label_xy'],
                   'label_normalized': [round(room['label_xy'][0]/size[0], 4),
                                        round(room['label_xy'][1]/size[1], 4)]}
                  for room in e['rooms']],
        'dimensions': [{k: d[k] for k in ('label', 'kind', 'endpoints_px')}
                       for d in e.get('dimensions', [])],
        'geometry_notes': e.get('geometry_notes', '')}
    prompt = f'''Use case: style-transfer. Image 1 is the overhead RGB EDIT TARGET;
image 2 is STYLE ONLY. Convert image 1 to a symbolic architectural floorplan.
White background, thick black walls, thin gray fixture/furniture outlines,
restrained warm light-gray floor fills, readable black sans-serif labels.
Output {size[0]} x {size[1]}. Preserve image 1 orientation, framing, occupied
bounds, irregular footprint, room topology, wall junctions, openings and furniture
positions/categories. Flatten vertical faces to overhead footprints. Do not add
rooms, partitions, windows, furniture or unsupported door swings. Do not copy
the reference apartment's geometry, names, or dimensions. No textures or shadows.
Place each name from the evidence exactly once in its specified region, avoiding
furniture and walls. Keep open functional zones connected. Draw only the supplied
dimension labels with endpoints corresponding to their architectural extents,
using existing whitespace and fine dimension lines. Do not invent measurements.
Only room/zone names and the necessary dimension labels may appear as text.
No footnotes, corner captions, small-print explanations or disclaimers, including
"Approx. outer dimensions". Keep all uncertainty and provenance in companion
JSON, not on the image. The approx symbol on dimension labels is allowed.
No extra title, compass, legend or annotations.
Draw only this reviewed visual inventory. Source-pixel and normalized coordinates
refer to image 1, not to the style reference. Never print coordinate numbers,
geometry notes, file names or evidence commentary as image text:
{json.dumps(guidance, ensure_ascii=False, indent=2)}
'''
    write(work/'job.json', {'schema_version': 1, 'input': str(src), 'input_sha256': digest(src),
                          'size': list(size), 'style': str(style), 'style_sha256': digest(style),
                          'output_dir': str(output), 'backend': args.backend, 'evidence': e})
    (work/'prompt.txt').write_text(prompt, encoding='utf-8')
    print(str(work/'job.json'))


def finalize(args):
    job, review = read(args.job), read(args.review)
    if digest(job['input']) != job['input_sha256']:
        raise ValueError('Input changed after preparation')
    size = tuple(job['size'])
    validate_evidence(job['evidence'], size)
    failed = [key for key in CHECKS if review.get('checks', {}).get(key) is not True]
    if not review.get('reviewer') or not review.get('notes'):
        raise ValueError('Review needs reviewer identity and actual comparison notes')
    unresolved = job['evidence'].get('unresolved', []) or any(r['basis'] == 'unresolved' for r in job['evidence']['rooms'])
    if not args.draft and (failed or unresolved):
        raise ValueError(f'Cannot promote unverified candidate: {failed}; unresolved={unresolved}')
    stem = 'floorplan_symbolic.candidate' if args.draft else 'floorplan_symbolic'
    out = Path(job['output_dir'])
    png, sidecar = out/(stem+'.png'), out/(stem+'.json')
    if png.exists() or sidecar.exists():
        raise FileExistsError('Output already exists; preserve it and select a new output directory')
    with Image.open(args.candidate) as im:
        original_size = im.size
        if im.width * size[1] != im.height * size[0]:
            raise ValueError('Aspect ratio mismatch; regenerate, never crop or stretch')
        im = im.convert('RGB')
        if im.size != size:
            im = im.resize(size, Image.Resampling.LANCZOS)
        out.mkdir(parents=True, exist_ok=True)
        im.save(png)
    with Image.open(png) as saved:
        if saved.size != size:
            raise ValueError('Saved dimensions differ from source')
    record = {**job, 'status': 'candidate_needs_review' if args.draft else 'reviewed',
              'backend': job.get('backend', 'imagegen'), 'candidate': str(Path(args.candidate).resolve()),
              'candidate_sha256': digest(args.candidate), 'generated_size': list(original_size),
              'output_sha256': digest(png), 'review': review,
              'semantic_ground_truth': all(r['basis'] == 'dataset_annotation' for r in job['evidence']['rooms'])}
    write(sidecar, record)
    print(str(png))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('audit')
    p.add_argument('--root', required=True)
    p.add_argument('--dataset', choices=('fpstru3d', 'tdhm3d', 'realsee', 'generic'), default='fpstru3d')
    p.add_argument('--pattern')
    p.add_argument('--out', required=True)
    p.set_defaults(run=audit)
    p = sub.add_parser('prepare')
    for name in ('input', 'evidence', 'work-dir'):
        p.add_argument('--'+name, required=True)
    p.add_argument('--output-dir')
    p.add_argument('--style')
    p.add_argument('--backend', default='imagegen', help='Provenance only; does not invoke a backend')
    p.set_defaults(run=prepare)
    p = sub.add_parser('finalize')
    for name in ('job', 'candidate', 'review'):
        p.add_argument('--'+name, required=True)
    p.add_argument('--draft', action='store_true')
    p.set_defaults(run=finalize)
    args = parser.parse_args()
    try:
        args.run(args)
    except (OSError, ValueError, KeyError, TypeError) as err:
        parser.exit(2, f'{type(err).__name__}: {err}\n')


if __name__ == '__main__':
    main()
