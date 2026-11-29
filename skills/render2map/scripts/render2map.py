#!/usr/bin/env python3
"""Evidence, prompt preparation and reviewed artifact handling; no image API calls."""
import argparse
from collections import Counter
import hashlib
import json
import math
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
        if 'name' not in room or (room['name'] is not None and (not isinstance(room['name'],str) or not room['name'].strip())):
            raise ValueError('Room needs a name or explicit null to omit an unknown label')
        if room['name'] is None and (not isinstance(room.get('label_omission_reason'),str) or not room['label_omission_reason'].strip()):
            raise ValueError('Unnamed area needs label_omission_reason')
        if room.get('basis') not in (
            'dataset_annotation', 'user_confirmed', 'visual_verified', 'unresolved'):
            raise ValueError('Room needs a name and a supported evidence basis')
        if not room.get('sources') or not room.get('evidence'):
            raise ValueError('Room needs sources and supporting evidence')
        if room['name'] is not None or 'label_xy' in room:point(room['label_xy'])
    metrics, dims = e['metrics'], e.get('dimensions', [])
    if dims or metrics.get('status') == 'available':
        raise ValueError('Metric annotations are disabled for all datasets; dimensions must be empty')
    if metrics.get('status') not in ('disabled', 'absent', 'unusable') or not metrics.get('reason'):
        raise ValueError('Metrics need a disabled status and reason; legacy absent/unusable accepted without dimensions')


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
            row['metric_status'] = 'disabled'
            row['metric_reason'] = 'Metric annotations are excluded for all datasets'
            row['room_semantics'] = 'requires_visual_inspection'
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
                        if provenance.get('backend') == 'entity_graph_compiler':
                            from scene_graph import validate
                            graph_path=out/'floorplan_symbolic.graph.json'
                            graph=read(graph_path)
                            review=provenance.get('review',{})
                            valid=validate(graph)
                            bound=(provenance.get('graph_sha256')==digest(graph_path)
                                   and graph['source']['sha256']==provenance['input_sha256']
                                   and Path(graph['source']['path']).resolve()==src.resolve()
                                   and graph['source']['size']==row['size']
                                   and all(review.get(k)==provenance.get(k) for k in ('input_sha256','output_sha256','graph_sha256')))
                            if valid['valid'] and not valid['warnings'] and bound and all(review.get('checks',{}).get(k) is True for k in CHECKS):
                                row['output_status']='accepted'
                        else:
                            validate_evidence(provenance['evidence'], tuple(row['size']))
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
                  for room in e['rooms'] if room['name'] is not None],
        'unlabeled_region_ids':[room['id'] for room in e['rooms'] if room['name'] is None],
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
furniture and walls. Keep open functional zones connected.
Leave unnamed regions blank; do not invent a function or print Room/Unknown/N/A
placeholders. Keep the region's geometry and every existing opening unchanged.
Only room/zone names may appear as text. No metric measurements, units, area
values, scale bars, dimension lines, ticks or arrows, even if source data has scale.
No footnotes, corner captions, small-print explanations or disclaimers.
Keep all uncertainty and provenance in companion JSON, not on the image.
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
              'semantic_ground_truth': all(r['basis'] == 'dataset_annotation' and r['name'] is not None for r in job['evidence']['rooms'])}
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
