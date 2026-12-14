"""Convert binary STL to single-part, millimetre 3MF without machine settings."""

import struct
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

TYPES = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
</Types>"""
RELS = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Target="/3D/3dmodel.model" Id="model" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>"""


def read_mesh(stl: Path):
    raw = stl.read_bytes()
    if len(raw) != 84 + 50 * struct.unpack_from("<I", raw, 80)[0]:
        raise ValueError(f"Invalid binary STL size in {stl}")
    vertices = {}
    faces = []
    edges = Counter()
    for record in struct.iter_unpack("<12fH", raw[84:]):
        face = tuple(
            vertices.setdefault(
                tuple(round(n, 5) for n in record[i : i + 3]), len(vertices)
            )
            for i in (3, 6, 9)
        )
        if len(set(face)) != 3:
            raise ValueError(f"Degenerate triangle in {stl}")
        faces.append(face)
        a, b, c = face
        edges.update([(a, b), (b, c), (c, a)])
    if not faces or any(
        edges[b, a] != 1 or count != 1 for (a, b), count in edges.items()
    ):
        raise ValueError(f"Open or non-manifold edges in {stl}")
    return list(vertices), faces


def encode(stl: Path) -> bytes:
    vertices, faces = read_mesh(stl)
    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
        f'<metadata name="Title">HDW B2 {stl.stem}</metadata>',
        f'<resources><object id="1" type="model" name="HDW B2 {stl.stem}"><mesh><vertices>',
    ]
    xml.extend(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in vertices)
    xml.append("</vertices><triangles>")
    xml.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in faces)
    xml.append(
        '</triangles></mesh></object></resources><build><item objectid="1"/></build></model>'
    )
    return "\n".join(xml).encode("utf-8")


def convert(stl: Path) -> None:
    doc = encode(stl)
    with ZipFile(stl.with_suffix(".3mf"), "w") as archive:
        for key, data in [
            ("[Content_Types].xml", TYPES),
            ("_rels/.rels", RELS),
            ("3D/3dmodel.model", doc),
        ]:
            archive.writestr(
                ZipInfo(key), data, compress_type=ZIP_DEFLATED, compresslevel=9
            )


if __name__ == "__main__":
    for part in (Path(__file__).resolve().parent / "print").glob("*.stl"):
        convert(part)
