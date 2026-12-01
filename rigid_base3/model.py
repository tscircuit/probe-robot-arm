"""Build the P2S-sized rotary assembly using the shared gear and cage models."""
import json

from rigid_base import model as drive
from rigid_base2 import model as cage

ROOT = drive.ROOT
OUT = ROOT / 'output/rigid-base3'


def parameters():
    overrides = json.loads((ROOT / 'rigid_base3/parameters.json').read_text())
    return drive.parameters() | overrides


def build():
    return cage.build(parameters())


if __name__ == '__main__':
    parts, info = build()
    drive.export(parts, info, OUT, parameters())
