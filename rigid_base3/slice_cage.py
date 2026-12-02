"""Check the upright Z cage with automatic tree and normal supports on an H2S."""
import argparse
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .model import OUT
from .slice_p2s import BAMBU, preset

MACHINE = 'Bambu Lab H2S 0.4 nozzle'
PROCESS = '0.20mm Standard @BBL H2S'
FILAMENT = 'Generic PETG @BBL H2S'
PROJECT = 'rigid-base3-z-support-h2s.3mf'


def support_paths(lines):
    support = False
    moves = 0
    filament = 0.0
    for line in lines:
        if line.startswith(b'; FEATURE:'):
            support = line.startswith(b'; FEATURE: Support')
        elif line.startswith(b'; CHANGE_LAYER'):
            support = False
        elif support and line.startswith((b'G1 ', b'G2 ', b'G3 ')) and (b' X' in line or b' Y' in line):
            extrusion = re.search(rb' E([.\d]+)', line.partition(b';')[0])
            if extrusion and float(extrusion[1]) > 0:
                moves += 1
                filament += float(extrusion[1])
    return moves, round(filament, 2)


def slice_one(bambu, profiles, stl, mode, folder):
    folder.mkdir(parents=True, exist_ok=True)
    machine = preset(profiles, 'machine', MACHINE)
    process = preset(profiles, 'process', PROCESS)
    filament = preset(profiles, 'filament', FILAMENT)
    process.update(enable_support='1', support_type=mode + '(auto)')
    for name, settings in [('machine', machine), ('process', process), ('filament', filament)]:
        (folder / (name + '.json')).write_text(json.dumps(settings))
    project = folder / PROJECT
    with (folder / 'slice.log').open('w') as log:
        subprocess.run([str(bambu), '--load-settings', f'{folder}/machine.json;{folder}/process.json',
                        '--load-filaments', str(folder / 'filament.json'), '--curr-bed-type', 'Textured PEI Plate',
                        '--orient', '0', '--arrange', '1', '--allow-rotations=0', '--slice', '1',
                        '--export-3mf', project.name, '--outputdir', str(folder), str(stl)],
                       cwd=folder, stdout=log, stderr=subprocess.STDOUT, check=True)
    status = json.loads((folder / 'result.json').read_bytes())
    plate, = status['sliced_plates']
    assert status['return_code'] == 0 and len(plate['objects']) == 1, status['error_string']
    with ZipFile(project) as archive:
        config = json.loads(archive.read('Metadata/project_settings.config'))
        assert config['use_relative_e_distances'] == '1' and config['printer_model'] == 'Bambu Lab H2S'
        assert config['nozzle_diameter'] == ['0.4'] and config['layer_height'] == '0.2'
        assert config['enable_support'] == '1' and config['support_type'] == mode + '(auto)'
        assert config['support_on_build_plate_only'] == '0' and config['support_threshold_angle'] == '30'
        item = ET.fromstring(archive.read('3D/3dmodel.model')).find('.//{*}build/{*}item')
        transform = list(map(float, item.attrib['transform'].split()))
        assert transform[:9] == [1, 0, 0, 0, 1, 0, 0, 0, 1] and transform[11] == 0
        footprint = json.loads(archive.read('Metadata/plate_1.json'))
        xmin, ymin, xmax, ymax = footprint['bbox_all']
        assert 0 <= xmin < xmax <= 340 and 0 <= ymin < ymax <= 320
        assert [obj['name'] for obj in footprint['bbox_objects']] == [stl.name]
        with archive.open('Metadata/plate_1.gcode') as gcode:
            gcode.readline()
            version = gcode.readline().decode().strip().removeprefix('; ')
            assert b'; total layer number: 1620' in gcode.read(4096)
            gcode.seek(0)
            moves, length = support_paths(gcode)
    seconds = sum(t for feature, t in plate['feature_type_times'].items() if 'support' in feature.lower())
    return dict(slicer=version, support_type=mode + '(auto)', threshold_deg=30, layers=1620,
                plate_origin_mm=transform[9:], support_extrusion_moves=moves, support_filament_mm=length,
                support_time_s=round(seconds, 2), stl_sha256=hashlib.sha256(stl.read_bytes()).hexdigest(),
                project_sha256=hashlib.sha256(project.read_bytes()).hexdigest())


def main(bambu, profiles, reference=None):
    root = OUT / 'cage-slices'
    stl = OUT / 'STL/Cylindrical_Z_support.stl'
    slices = [slice_one(bambu, profiles, stl, mode, root / mode) for mode in ('tree', 'normal')]
    assert all(r['support_extrusion_moves'] == 0 and r['support_time_s'] == 0 for r in slices), slices
    report = dict(passed=True, machine=MACHINE, process=PROCESS, filament=FILAMENT, bed='Textured PEI Plate',
                  layer_height_mm=.2, scale=1, physical_print_tested=False, slices=slices)
    if reference:
        baseline = slice_one(bambu, profiles, reference, 'tree', root / 'reference')
        assert baseline['support_extrusion_moves'] > 0
        assert math.dist(baseline['plate_origin_mm'], slices[0]['plate_origin_mm']) < .001
        report['reference'] = baseline
    (OUT / 'cage-slice.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--bambu', type=Path, default=BAMBU / 'MacOS/BambuStudio')
    cli.add_argument('--profiles', type=Path, default=BAMBU / 'Resources/profiles/BBL')
    cli.add_argument('--reference-stl', type=Path, help='Previous cage STL for a matched tree-support comparison')
    args = cli.parse_args()
    main(args.bambu.resolve(), args.profiles.resolve(), args.reference_stl.resolve() if args.reference_stl else None)
