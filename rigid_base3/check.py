"""Validate the compact rotary assembly and the flat, full-scale P2S print meshes."""
import argparse
import hashlib
import json
import math

import cadquery as cq
import numpy as np
import trimesh

from rigid_base import check, check_explosion, check_rotation, prepare_prints
from rigid_base.model import annulus, box, cyl, overlap, polar
from .model import ROOT, OUT, build, parameters


def fit(p, assembly):
    parts, info = assembly
    shapes = {part['name']: part['shape'] for part in parts}
    ring_name = check.ring_name(parts)
    ring = shapes[ring_name]
    deck = shapes['Rigid_rotating_deck']
    cage = shapes['Cylindrical_Z_support']
    dt = p['deck_top_mm']
    assert info['ratio'] == 18 and info['center_mm'] == 102
    assert len(ring.Solids()) == len(deck.Solids()) == len(cage.Solids()) == 1

    # Six coaxial clearance bores and flat lands where each ring boss meets the deck.
    for i in range(6):
        angle = math.radians(p['ring_bolt_phase_deg'] + 60 * i)
        x, y = polar(p['ring_bolt_radius_mm'], angle)
        bore = cyl(1.69, dt - 23, (x, y, 23))
        assert overlap(ring, bore) < 1e-6 and overlap(deck, bore) < 1e-6
        seat = annulus(4.4, 1.71, .1, dt - 8).translate((x, y, 0))
        assert seat.cut(deck).Volume() < 1e-5
        assert seat.translate((0, 0, -.1)).cut(ring).Volume() < 1e-5

    # The M4 feet keep a full head seat on the cage and enough deck for the insert.
    feet = p['support_mounts_mm'] + [[0, -p['strut_bolt_radius_mm']]]
    for x, y in feet:
        assert overlap(cyl(2.19, 8, (x, y, dt - 1)), cage) < 1e-6
        assert annulus(3.5, 2.21, .2, dt + 5.8).translate((x, y, 0)).cut(cage).Volume() < 1e-5
        assert annulus(4.5, 2.81, 6, dt - 6.3).translate((x, y, 0)).cut(deck).Volume() < 1e-5

    # Each roof clears a round M3 shank and leaves a continuous bearing land on the grid face.
    actuator = info['arm_layout']['z_actuator']
    origin_z = info['arm_parameters']['z_origin'] + info['arm_z_shift_mm']
    centers = [(-b, origin_z - a) for a in actuator['grid_x'] for b in actuator['grid_y']]
    bores = [cyl(1.7, 6, (x, -48, z), (0, 1, 0)) for x, z in centers]
    land = annulus(2.75, 2.42, .2, 0).rotate((0, 0, 0), (1, 0, 0), 90)
    lands = [land.translate((x, -42, z)) for x, z in centers]
    assert overlap(cage, cq.Compound.makeCompound(bores)) < 1e-5
    assert cq.Compound.makeCompound(lands).cut(cage).Volume() < 1e-5

    # Sweep both linear carriages across their complete travel against the smaller cage.
    swept = []
    for part in parts:
        motion = part.get('motion')
        if motion not in ('z_rack', 'r_rack'):
            continue
        bounds = part['shape'].BoundingBox()
        extra_x = info['arm_layout']['radial_stroke'] if motion == 'r_rack' else 0
        travel = box(bounds.xlen + extra_x, bounds.ylen, bounds.zlen + info['arm_parameters']['z_stroke'],
                     bounds.center.toTuple())
        assert overlap(travel, cage) < 1e-6, part['name']
        swept.append(part['name'])

    results = []
    for name in (ring_name, 'Rigid_rotating_deck', 'Rigid_fixed_base', 'Braced_test_stand'):
        path = OUT / 'STL' / (name + '.stl')
        mesh = trimesh.load_mesh(path)
        size = mesh.extents
        assert mesh.is_volume and len(mesh.split(only_watertight=False)) == 1, name
        assert abs(mesh.bounds[0, 2]) < 1e-5, name
        bed_faces = np.all(np.abs(mesh.triangles[:, :, 2]) < 1e-5, axis=1) & (mesh.face_normals[:, 2] < -.999)
        bed_area = float(mesh.area_faces[bed_faces].sum())
        assert bed_area > 1000 and np.all(size[:2] <= 244.001) and size[2] < 256, name
        if name in (ring_name, 'Rigid_rotating_deck'):
            assert np.allclose(size[:2], [244, 244], atol=.01), name
            assert abs(mesh.volume - shapes[name].Volume()) < shapes[name].Volume() * .002
        results.append(dict(part=name, size_mm=size.round(3).tolist(),
                            centered_edge_margin_mm=((256 - size[:2]) / 2).round(3).tolist(),
                            flat_bed_contact_mm2=round(bed_area, 1),
                            sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    report = dict(passed=True, printer='Bambu Lab P2S', bed_mm=[256, 256], scale=1,
                  separate_plates=True, ring_bolt_seats=6, cage_bolt_seats=len(feet),
                  cage_grid_bores=len(bores), cage_grid_bore_diameter_mm=3.4,
                  continuous_cage_sweeps=swept, parts=results, physical_print_tested=False)
    (OUT / 'p2s-fit.json').write_text(json.dumps(report, indent=2))
    print('Verified the P2S footprints, six ring bolts, ten cage feet and full linear travel.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    checks = dict(prints=prepare_prints.main, collision=check.main, rotation=check_rotation.main,
                  explosion=check_explosion.main)
    parser.add_argument('stage', choices=[*checks, 'fit'])
    stage = parser.parse_args().stage
    p, assembly = parameters(), build()
    if stage == 'fit':
        fit(p, assembly)
    else:
        checks[stage](p, OUT, assembly)
    reports = dict(fit='p2s-fit.json', collision='validation.json', rotation='print-validation.json',
                   explosion='explosion-validation.json')
    if stage in reports:
        path = OUT / reports[stage]
        report = json.loads(path.read_bytes())
        inputs = ('rigid_base3/parameters.json', 'rigid_base3/model.py', 'rigid_base3/check.py',
                  'rigid_base2/model.py', 'rigid_base/model.py', 'parameters.json')
        report.setdefault('source_sha256', {}).update(
            {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in inputs})
        path.write_text(json.dumps(report, indent=2))
