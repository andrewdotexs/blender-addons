"""Rende importabile il core/ di sketch_cad senza passare dal package,
il cui __init__.py importa bpy (disponibile solo dentro Blender)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sketch_cad"))
