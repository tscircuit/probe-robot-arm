"""Package the compact viewer and its downloadable, versioned CAD and print files."""
import argparse
import gzip
import hashlib
import json
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from .model import OUT, ROOT
from .slice_cage import PROJECT as CAGE_PROJECT

RELEASE = 'https://github.com/tscircuit/probe-robot-arm/releases/download/rigid-base3-v2/'
REDESIGNED = {'Internal_216T_ring', 'Rigid_rotating_deck', 'Rigid_fixed_base',
              'Braced_test_stand', 'Pinion_bearing_cap', 'Cylindrical_Z_support'}
REPORTS = ('validation.json', 'print-validation.json', 'explosion-validation.json',
           'p2s-fit.json', 'p2s-slice.json', 'cage-slice.json')


def read_json(file):
    return json.loads(file.read_bytes())


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def bounds_and_volume(part):
    vertices = np.asarray(part['vertices'])
    low, high = vertices.min(axis=0), vertices.max(axis=0)
    triangles = (vertices - low)[np.asarray(part['triangles'])]
    volume = np.einsum('ij,ij->i', triangles[:, 0], np.cross(triangles[:, 1], triangles[:, 2])).sum() / 6
    return (low + high) / 2, high - low, volume


def viewer_mesh(web, target):
    # The six redesigned components carry their own triangles. The other components
    # come from the same upstream CAD and differ only by a rigid translation.
    parent = json.loads(gzip.decompress((web / 'downloads/rigid-base2/mesh.json.gz').read_bytes()))
    base = {part['name']: part for part in parent}
    scene = read_json(OUT / 'mesh.json')
    assert REDESIGNED <= {part['name'] for part in scene}
    packed = []
    for part in scene:
        if part['name'] in REDESIGNED:
            packed.append(part)
            continue
        source = base[part['name']]
        center, span, volume = bounds_and_volume(part)
        old_center, old_span, old_volume = bounds_and_volume(source)
        assert np.allclose(span, old_span, atol=.005, rtol=0), part['name']
        assert np.isclose(volume, old_volume, rtol=.002, atol=.02), part['name']
        entry = {k: v for k, v in part.items() if k not in ('triangles', 'vertices')}
        entry['translation'] = (center - old_center).round(4).tolist()
        packed.append(entry)
    raw = json.dumps(packed, separators=(',', ':')).encode()
    target.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))


def write_zip(path, files):
    with ZipFile(path, 'w', ZIP_DEFLATED, compresslevel=9) as archive:
        for source, name in files:
            archive.write(source, name)
    with ZipFile(path) as archive:
        assert set(archive.namelist()) == {name for _, name in files}
        for source, name in files:
            assert archive.read(name) == source.read_bytes()


def package(web):
    dest = web / 'downloads/rigid-base3'
    release = OUT / 'release'
    dest.mkdir(parents=True, exist_ok=True)
    release.mkdir(exist_ok=True)
    manifest = read_json(OUT / 'print-manifest.json')
    rows = {row['name']: row for row in manifest}
    for row in manifest:
        assert digest(OUT / row['file']) == row['sha256'], row['file']
    for name in REPORTS:
        report = read_json(OUT / name)
        assert report['passed'], name
        for path, expected in report.get('source_sha256', {}).items():
            assert digest(ROOT / path) == expected, (name, path)
        shutil.copyfile(OUT / name, dest / name)
    for item in read_json(OUT / 'print-validation.json')['prints']:
        assert rows[item['part']]['sha256'] == item['sha256']
    for item in read_json(OUT / 'p2s-fit.json')['parts']:
        assert rows[item['part']]['sha256'] == item['sha256']
    slices = read_json(OUT / 'p2s-slice.json')
    for plate in slices['plates']:
        assert rows[plate['part']]['sha256'] == plate['stl_sha256']
    project = OUT / 'p2s-slices/rigid-base3-p2s.3mf'
    assert digest(project) == slices['project_sha256']
    shutil.copyfile(project, release / project.name)
    cage_slices = read_json(OUT / 'cage-slice.json')['slices']
    assert {s['support_type'] for s in cage_slices} == {'tree(auto)', 'normal(auto)'}
    for result in cage_slices:
        assert result['stl_sha256'] == rows['Cylindrical_Z_support']['sha256']
        assert result['support_extrusion_moves'] == result['support_time_s'] == 0
    project = OUT / 'cage-slices/tree' / CAGE_PROJECT
    tree = next(s for s in cage_slices if s['support_type'] == 'tree(auto)')
    assert digest(project) == tree['project_sha256']
    shutil.copyfile(project, release / project.name)

    viewer_mesh(web, dest / 'mesh.json.gz')
    config = read_json(OUT / 'config.json')
    config['print_urls'] = {name: RELEASE + name + '.stl' for name in rows}
    (dest / 'config.json').write_text(json.dumps(config, indent=2))
    for name in ('explosion.json', 'print-manifest.json'):
        shutil.copyfile(OUT / name, dest / name)
    for source, name in [('viewer.html', 'rigid-base3.html'), ('viewer-mesh.js', 'rigid-base3-mesh.js')]:
        shutil.copyfile(ROOT / 'rigid_base3' / source, web / name)

    guide = (ROOT / 'rigid_base3/README.md', 'README.md')
    write_zip(release / 'rigid-base3-ring-and-deck.zip',
              [(OUT / rows[n]['file'], n + '.stl') for n in ('Internal_216T_ring', 'Rigid_rotating_deck')])
    write_zip(release / 'rigid-base3-print-kit.zip',
              [(OUT / r['file'], r['file']) for r in manifest] + [guide, (OUT / 'config.json', 'parameters.json')]
              + [(OUT / n, n) for n in (*REPORTS, 'print-manifest.json')])
    write_zip(release / 'rigid-base3-step.zip', [(OUT / 'rigid-arm.step', 'rigid-base3.step'), guide])

    # The base-test page is generated from a standalone HTML template.
    bench = web / 'base-test.html'
    if bench.exists() and 'href="rigid-base3.html"' not in bench.read_text():
        html = bench.read_text()
        marker = '>Rigid Base 2</a>'
        assert html.count(marker) == 1
        bench.write_text(html.replace(marker, marker + '<a href="rigid-base3.html">Rigid Base 3</a>'))
    size = sum(p.stat().st_size for p in web.rglob('*') if p.is_file())
    assert size < 255 * 1024 ** 2, size
    print(f'{len(rows)} prints, {len(REDESIGNED)} new viewer meshes, {size / 1024 ** 2:.2f} MiB on site')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site-root', type=Path, default=ROOT / 'site/dist')
    package(parser.parse_args().site_root)
