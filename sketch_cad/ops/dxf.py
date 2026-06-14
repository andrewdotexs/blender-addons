"""Operatore di esportazione DXF dello sketch attivo."""

import bpy
from bpy_extras.io_utils import ExportHelper

from .. import props
from ..core import dxf as dxf_core


class SKETCHCAD_OT_export_dxf(bpy.types.Operator, ExportHelper):
    bl_idname = "sketch_cad.export_dxf"
    bl_label = "Esporta DXF"
    bl_description = "Esporta il profilo 2D dello sketch in un file DXF"
    bl_options = {'REGISTER'}

    filename_ext = ".dxf"
    filter_glob: bpy.props.StringProperty(default="*.dxf", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def execute(self, context):
        model = props.load_model(context.active_object)
        if not (model.lines or model.circles or model.arcs or model.cubics):
            self.report({'WARNING'}, "Sketch vuoto: niente da esportare")
            return {'CANCELLED'}
        try:
            with open(self.filepath, "w", encoding="ascii", newline="\r\n") as f:
                f.write(dxf_core.to_dxf(model))
        except OSError as error:
            self.report({'ERROR'}, f"Scrittura fallita: {error}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"DXF esportato: {self.filepath}")
        return {'FINISHED'}


_classes = (
    SKETCHCAD_OT_export_dxf,
)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
