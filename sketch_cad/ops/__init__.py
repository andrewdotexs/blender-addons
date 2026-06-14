"""Operatori di Sketch CAD."""

from . import (constrain, dimension, draw, dxf, edit, params, project, sketch,
               solidify)

_modules = (
    sketch,
    draw,
    edit,
    constrain,
    dimension,
    params,
    project,
    solidify,
    dxf,
)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()
