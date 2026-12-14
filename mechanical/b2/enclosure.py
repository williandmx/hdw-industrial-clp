"""Generate the enclosure with OpenCascade. All design inputs use PCB coordinates."""

import argparse
from pathlib import Path

import design as d
from OCP.BRep import BRep_Builder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_Transform,
)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeBox,
    BRepPrimAPI_MakeCone,
    BRepPrimAPI_MakeCylinder,
)
from OCP.collections import List_TopoDS_Shape as TopTools_ListOfShape
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.StlAPI import StlAPI_Writer
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS_Compound

HERE = Path(__file__).resolve().parent


def box(x1, y1, z1, x2, y2, z2):
    return BRepPrimAPI_MakeBox(gp_Pnt(x1, -y2, z1), x2 - x1, y2 - y1, z2 - z1).Shape()


def cylinder(x, y, z1, z2, diameter):
    pos = gp_Ax2(gp_Pnt(x, -y, z1), gp_Dir(0, 0, 1))
    return BRepPrimAPI_MakeCylinder(pos, diameter / 2, z2 - z1).Shape()


def countersink(x, y):
    # A 90-degree seat is self-supporting with the exterior against the bed.
    axis = gp_Ax2(gp_Pnt(x, -y, d.HEIGHT - 1.95), gp_Dir(0, 0, 1))
    return BRepPrimAPI_MakeCone(axis, 1.65, 3.8, 2.15).Shape()


def section(points, z):
    curve = BRepBuilderAPI_MakePolygon()
    for x, y in points:
        curve.Add(gp_Pnt(x, -y, z))
    curve.Close()
    return curve.Wire()


def loft(*profiles):
    shape = BRepOffsetAPI_ThruSections(True, True)
    for pts, z in profiles:
        shape.AddWire(section(pts, z))
    shape.CheckCompatibility(False)
    shape.Build()
    if not shape.IsDone():
        raise RuntimeError("Failed to build ruled profile")
    return shape.Shape()


def profile(inset):
    x0, y0 = -d.SIDE + inset, -d.END + inset
    x1, y1 = d.WIDTH - x0, d.DEPTH - y0
    a = 9.0 - (2 - 2**0.5) * inset
    return [
        (x0 + a, y0),
        (x1 - a, y0),
        (x1, y0 + a),
        (x1, y1 - a),
        (x1 - a, y1),
        (x0 + a, y1),
        (x0, y1 - a),
        (x0, y0 + a),
    ]


def skin(*args):
    return loft(*[(profile(inset), z) for z, inset in args])


def operation(kind, body, tools):
    todo = TopTools_ListOfShape()
    todo.Append(body)
    pending = TopTools_ListOfShape()
    for tool in tools:
        pending.Append(tool)
    op = kind()
    op.SetArguments(todo)
    op.SetTools(pending)
    op.SetRunParallel(True)
    op.Build()
    if not op.IsDone():
        raise RuntimeError("Failed boolean operation")
    return op.Shape()


def add(body, tools):
    return operation(BRepAlgoAPI_Fuse, body, tools)


def cut(body, tools):
    return operation(BRepAlgoAPI_Cut, body, tools)


def clean(shape):
    unify = ShapeUpgrade_UnifySameDomain(shape, True, True, False)
    unify.Build()
    shape = unify.Shape()
    solids = TopExp_Explorer(shape, TopAbs_SOLID)
    if not solids.More() or not BRepCheck_Analyzer(shape).IsValid():
        raise RuntimeError("Invalid part")
    result = solids.Current()
    solids.Next()
    if solids.More():
        raise RuntimeError("Disconnected solids")
    return result


def base(pilot):
    seam = d.SEAM
    tub = skin((0, 1.4), (1.4, 0), (seam - 0.6, 0), (seam, 0.6))
    cavity = skin((d.FLOOR, d.WALL), (seam + 1, d.WALL))
    tub = cut(tub, [cavity])
    # Feet remain entirely below the PCB. The cover bosses are outside the outline.
    posts = [cylinder(x, y, 2, seam, 12.5) for x, y in d.CORNERS]
    posts.extend(cylinder(x, y, 2, d.BOARD_BOTTOM, 7.6) for x, y in d.HOLES)
    posts.extend(cylinder(x, y, 2, 7, 9) for x, y in d.HOLES)
    # Short, interrupted alignment lips keep all prewired paths open.
    for x in (44, 104):
        for y in (-12.85, 171.25):
            posts.append(box(x, y, 2, x + 30, y + 1.6, seam + 2.6))
    for x, y in [(-10.85, 141), (189.25, 103), (189.25, 135)]:
        posts.append(box(x, y, 2, x + 1.6, y + 19, seam + 2.6))
    # Raised saddles carry cable ties below the removable hood.
    posts.extend(box(181.6, y - 4.5, 2, 189.6, y + 4.5, 29.6) for y in d.JST)
    tub = add(tub, posts)
    holes = [cylinder(x, y, seam - 8.8, seam + 1, pilot) for x, y in d.CORNERS]
    holes.extend(
        cylinder(x, y, d.BOARD_BOTTOM - 7.4, d.BOARD_BOTTOM + 1, pilot)
        for x, y in d.HOLES
    )
    holes.extend(cylinder(x, y, -1, 6, 4.6) for x, y in d.PANEL)
    # #6 fasteners. The lower slot accommodates clip pitch variation.
    for x, y in d.RAIL:
        holes.append(
            cylinder(x, y, -1, 6, 4.2)
            if y < 80
            else box(x - 2.1, y - 2.9, -1, x + 2.1, y + 2.9, 6)
        )
    for y in d.LEFT:
        half = d.FIELD_SLOT / 2
        holes.append(box(-16, y - half, 14, -9, y + half, seam + 1))
    holes.append(box(d.POWER - 6, 171, 14, d.POWER + 6, 178, seam + 1))
    holes.extend(box(183.7, y - 6, 23.6, 187.5, y + 6, 27.0) for y in d.JST)
    return clean(cut(tub, holes))


def lid():
    seam, high = d.SEAM, d.HEIGHT
    cover = skin((seam, 0.6), (seam + 0.6, 0), (high - 2, 0), (high, 2))
    cover = cut(cover, [skin((seam - 1, d.WALL), (high - d.ROOF, d.WALL))])
    posts = [cylinder(x, y, seam, high - 2, 12.5) for x, y in d.CORNERS]
    # Stiffeners on the underside of the face. The tallest capacitor is clear.
    for y in (39, 81, 121):
        posts.append(box(9, y - 1, high - d.ROOF - 3, 170, y + 1, high - 1))
    cover = add(cover, posts)
    holes = []
    for x, y in d.CORNERS:
        holes.extend([cylinder(x, y, seam - 1, high + 1, 3.7), countersink(x, y)])
    for y in d.JST:
        half = d.HARNESS_SLOT / 2
        holes.append(box(190, y - half, seam - 1, 196, y + half, 36.6))
    for x in d.VENTS:
        for y in (-17, 172):
            holes.append(box(x - 1.6, y, seam - 1, x + 1.6, y + 5, seam + 17.6))
    # Shallow 1.2 mm reveal on each side of the printed faceplate.
    for x in (-8, 188):
        for y in (6, 139):
            holes.append(box(x - 0.6, y, high - 0.6, x + 0.6, y + 15, high + 1))
    return clean(cut(cover, holes))


def coupon():
    # Increasing test diameters from the chamfered end. Same print axis as posts.
    pts = [(0, 4), (4, 0), (56, 0), (56, 12), (0, 12)]
    sample = loft((pts, 0), (pts, 9))
    return clean(
        cut(
            sample,
            [cylinder(8 + i * 10, 6, 1.6, 10, s) for i, s in enumerate(d.PILOTS)],
        )
    )


def move(obj, shift, flip=False):
    mat = gp_Trsf()
    if flip:
        mat.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)), 3.141592653589793)
    mat.SetTranslationPart(gp_Vec(*shift))
    return BRepBuilderAPI_Transform(obj, mat, True).Shape()


def volume(obj):
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(obj, props)
    return props.Mass()


def compound(parts):
    result = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(result)
    for component in parts:
        builder.Add(result, component)
    return result


def step(obj, path):
    writer = STEPControl_Writer()
    writer.Transfer(obj, STEPControl_AsIs)
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError(path)


def stl(obj, path):
    BRepMesh_IncrementalMesh(obj, 0.025, False, 0.15, True)
    writer = StlAPI_Writer()
    writer.ASCIIMode = False
    if not writer.Write(obj, str(path)):
        raise RuntimeError(path)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=HERE)
    cli.add_argument("--pilot", type=float, choices=d.PILOTS, default=d.INSERT)
    args = cli.parse_args()
    models = args.out / "model"
    prints = args.out / "print"
    models.mkdir(exist_ok=True, parents=True)
    prints.mkdir(exist_ok=True, parents=True)
    tray = base(args.pilot)
    hood = lid()
    gauge = coupon()
    if abs(volume(operation(BRepAlgoAPI_Common, tray, [hood]))) > 1e-6:
        raise RuntimeError("Case halves intersect")
    for part, name in [(tray, "base"), (hood, "lid")]:
        print(name, "mm3", round(volume(part), 2))
        step(part, models / f"{name}.step")
    step(compound([tray, hood]), models / "case.step")
    stl(move(tray, (d.SIDE, d.DEPTH + d.END, 0)), prints / "base.stl")
    stl(move(hood, (d.SIDE, d.END, d.HEIGHT), True), prints / "lid.stl")
    stl(move(gauge, (0, 12, 0)), prints / "gauge.stl")


if __name__ == "__main__":
    main()
