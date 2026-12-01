"""Slice the two rotary STLs on separate P2S plates using installed Bambu profiles."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .model import OUT

BAMBU = Path('/Applications/BambuStudio.app/Contents')
MACHINE = 'Bambu Lab P2S 0.4 nozzle'
PROCESS = '0.20mm Standard @BBL P2S'
FILAMENT = 'Generic PETG @BBL P2S'
PARTS = ('Internal_216T_ring', 'Rigid_rotating_deck')


def preset(profiles, kind, name):
    settings = json.loads((profiles / kind / (name + '.json')).read_text())
    parent = settings.pop('inherits', None)
    resolved = preset(profiles, kind, parent) if parent else {}
    for included in settings.pop('include', []):
        resolved.update(preset(profiles, kind, included))
    return resolved | settings


def slice_plates(bambu, profiles):
    root = OUT / 'p2s-slices'
    root.mkdir(exist_ok=True)
    machine = preset(profiles, 'machine', MACHINE)
    process = preset(profiles, 'process', PROCESS)
    filament = preset(profiles, 'filament', FILAMENT)
    process.update(brim_type='outer_only', brim_width='3', enable_prime_tower='0')
    for name, data in [('machine', machine), ('process', process), ('filament', filament)]:
        (root / (name + '.json')).write_text(json.dumps(data))

    plates = []
    for part in PARTS:
        stl = OUT / 'STL' / (part + '.stl')
        plates.append(dict(plate_name=part.replace('_', ' '), need_arrange=True,
                           objects=[dict(path=str(stl), count=1, assemble_index=[1], filaments=[1])]))
    layout = root / 'plates.json'
    layout.write_text(json.dumps(dict(plates=plates)))
    project = root / 'rigid-base3-p2s.3mf'
    draft = root / 'layout.3mf'
    with (root / 'layout.log').open('w') as log:
        subprocess.run([str(bambu), '--load-settings', str(root / 'machine.json') + ';' + str(root / 'process.json'),
                        '--load-filaments', str(root / 'filament.json'), '--curr-bed-type', 'Textured PEI Plate',
                        '--load-assemble-list', str(layout), '--orient', '0', '--arrange', '1',
                        '--export-3mf', draft.name, '--outputdir', str(root)],
                       cwd=root, stdout=log, stderr=subprocess.STDOUT, check=True)
    # Bambu's assembly-list CLI names each one-object plate "assemble_1".
    # Give the editable project its STL names before slicing that exact file.
    with ZipFile(draft) as source, ZipFile(project, 'w') as named:
        for entry in source.infolist():
            data = source.read(entry)
            if entry.filename == 'Metadata/model_settings.config':
                config = ET.fromstring(data)
                for obj in config.findall('object'):
                    path = obj.find("part/metadata[@key='source_file']").get('value')
                    name = Path(path).stem
                    assert name in PARTS
                    obj.find("metadata[@key='name']").set('value', name)
                data = ET.tostring(config, encoding='utf-8', xml_declaration=True)
            named.writestr(entry, data)
    sliced = root / 'verified.3mf'
    with (root / 'slice.log').open('w') as log:
        subprocess.run([str(bambu), '--slice', '0', '--export-3mf', sliced.name,
                        '--outputdir', str(root), str(project)], cwd=root,
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    status = json.loads((root / 'result.json').read_text())
    assert status['return_code'] == 0 and len(status['sliced_plates']) == len(PARTS)
    results = []
    with ZipFile(sliced) as archive:
        for index, part in enumerate(PARTS, start=1):
            stl = OUT / 'STL' / (part + '.stl')
            plate = json.loads(archive.read(f'Metadata/plate_{index}.json'))
            gcode = archive.read(f'Metadata/plate_{index}.gcode').decode()
            assert [obj['name'] for obj in plate['bbox_objects']] == [part]
            xmin, ymin, xmax, ymax = plate['bbox_all']
            assert min(xmin, ymin) > 0 and max(xmax, ymax) < 256, (part, plate)
            assert '; printer_model = Bambu Lab P2S' in gcode and '; nozzle_diameter = 0.4' in gcode
            assert '; curr_bed_type = Textured PEI Plate' in gcode
            rows = re.search(r'; total layer number: (\d+)', gcode)
            results.append(dict(plate=index, part=part, stl_sha256=hashlib.sha256(stl.read_bytes()).hexdigest(),
                                first_layer_bounds_with_brim_mm=[xmin, ymin, xmax, ymax], layers=int(rows[1]),
                                slicer_version=gcode.splitlines()[1].lstrip('; ')))
    report = dict(passed=True, machine=MACHINE, process=PROCESS, filament=FILAMENT, bed='Textured PEI Plate', brim_mm=3,
                  project_sha256=hashlib.sha256(project.read_bytes()).hexdigest(), physical_print_tested=False, plates=results)
    (OUT / 'p2s-slice.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--bambu', type=Path, default=BAMBU / 'MacOS/BambuStudio')
    cli.add_argument('--profiles', type=Path, default=BAMBU / 'Resources/profiles/BBL')
    args = cli.parse_args()
    slice_plates(args.bambu.resolve(), args.profiles.resolve())
