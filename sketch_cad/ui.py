"""Pannelli e menu di Sketch CAD."""

import bpy


class SKETCHCAD_PT_main(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Sketch"
    bl_label = "Sketch CAD"

    def draw(self, context):
        col = self.layout.column()
        col.label(text="Slice 0 — scheletro", icon='GREASEPENCIL')
        col.label(text="Nessuno strumento ancora")


_classes = (
    SKETCHCAD_PT_main,
)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
