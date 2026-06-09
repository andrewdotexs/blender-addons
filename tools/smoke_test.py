"""Smoke test headless per le extensions del monorepo.

Crea una repo extensions temporanea puntata alla root del monorepo
(con --factory-startup non viene salvato nulla nelle preferenze), poi
abilita e disabilita ogni extension trovata: se register() solleva,
il test fallisce.

Uso:
    blender --background --factory-startup --python-exit-code 1 --python tools/smoke_test.py
"""

from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parent.parent
REPO_MODULE = "smoke_test"


def main():
    addon_ids = sorted(p.parent.name for p in ROOT.glob("*/blender_manifest.toml"))
    if not addon_ids:
        raise RuntimeError(f"Nessuna extension trovata in {ROOT}")

    bpy.context.preferences.extensions.repos.new(
        name=REPO_MODULE, module=REPO_MODULE, custom_directory=str(ROOT)
    )
    bpy.ops.extensions.repo_refresh_all()

    failures = []
    for addon_id in addon_ids:
        module_name = f"bl_ext.{REPO_MODULE}.{addon_id}"
        mod = addon_utils.enable(module_name, default_set=False)
        if mod is None:
            failures.append(addon_id)
            continue
        addon_utils.disable(module_name, default_set=False)
        print(f"OK: {addon_id}")

    if failures:
        raise RuntimeError(f"Extension non abilitabili: {', '.join(failures)}")
    print(f"Smoke test superato ({len(addon_ids)} extension)")


main()
