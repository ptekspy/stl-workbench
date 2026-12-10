"""Generate the 20 original CC0 models without third-party packages.

All construction dimensions are millimetres. GLB positions are exported in metres.
Asset timestamps and headers are fixed. No personal metadata is emitted.
"""

import hashlib
import json
import math
import struct
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
TAU = 2 * math.pi


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


class Mesh:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self._lookup = {}

    def vertex(self, point):
        point = tuple(0.0 if abs(v) < 1e-10 else round(v, 9) for v in point)
        if point not in self._lookup:
            self._lookup[point] = len(self.vertices)
            self.vertices.append(point)
        return self._lookup[point]

    def triangle(self, a, b, c):
        if math.sqrt(dot(cross(sub(b, a), sub(c, a)), cross(sub(b, a), sub(c, a)))) < 1e-10:
            return
        self.faces.append(tuple(self.vertex(v) for v in (a, b, c)))

    def quad(self, a, b, c, d):
        self.triangle(a, b, c)
        self.triangle(a, c, d)

    def orient(self):
        volume = sum(dot(self.vertices[a], cross(self.vertices[b], self.vertices[c])) for a, b, c in self.faces)
        if volume < 0:
            self.faces = [(a, c, b) for a, b, c in self.faces]
        return self

    def combine(self, other, offset=(0, 0, 0)):
        for face in other.faces:
            self.triangle(*(tuple(v[i]+offset[i] for i in range(3)) for v in (other.vertices[j] for j in face)))
        return self


def triangulate(points):
    """Ear clipping for the simple, counter-clockwise polygons used here."""
    area = sum(points[i][0]*points[(i+1) % len(points)][1]-points[(i+1) % len(points)][0]*points[i][1] for i in range(len(points)))
    remaining = list(range(len(points)))
    if area < 0:
        remaining.reverse()
    result = []

    def turn(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

    while len(remaining) > 3:
        for k in range(len(remaining)):
            a, b, c = remaining[k-1], remaining[k], remaining[(k+1) % len(remaining)]
            if turn(points[a], points[b], points[c]) <= 1e-10:
                continue
            inside = any(all(turn(points[i], points[j], points[p]) >= -1e-10 for i, j in [(a, b), (b, c), (c, a)])
                         for p in remaining if p not in (a, b, c))
            if inside:
                continue
            result.append((a, b, c))
            remaining.pop(k)
            break
        else:
            raise ValueError("Fixture polygon cannot be triangulated")
    result.append(tuple(remaining))
    return result


def extrude(points, height):
    area = sum(points[i][0]*points[(i+1) % len(points)][1]-points[(i+1) % len(points)][0]*points[i][1] for i in range(len(points)))
    if area < 0:
        points = list(reversed(points))
    mesh = Mesh()
    for a, b, c in triangulate(points):
        mesh.triangle((*points[c], 0), (*points[b], 0), (*points[a], 0))
        mesh.triangle((*points[a], height), (*points[b], height), (*points[c], height))
    for i, a in enumerate(points):
        b = points[(i+1) % len(points)]
        mesh.quad((*a, 0), (*b, 0), (*b, height), (*a, height))
    return mesh.orient()


def extrude_profile(points, depth):
    base = extrude(points, depth)
    mesh = Mesh()
    for face in base.faces:
        mesh.triangle(*((base.vertices[i][0], -base.vertices[i][2]+depth/2, base.vertices[i][1]) for i in face))
    return mesh.orient()


def rectangle(width, depth):
    return [(-width/2, -depth/2), (width/2, -depth/2), (width/2, depth/2), (-width/2, depth/2)]


def lathe(profile, segments=64):
    mesh = Mesh()
    for p in range(len(profile)):
        r0, z0 = profile[p]
        r1, z1 = profile[(p+1) % len(profile)]
        for i in range(segments):
            t0, t1 = TAU*i/segments, TAU*(i+1)/segments
            mesh.quad((r0*math.cos(t0), r0*math.sin(t0), z0), (r0*math.cos(t1), r0*math.sin(t1), z0),
                      (r1*math.cos(t1), r1*math.sin(t1), z1), (r1*math.cos(t0), r1*math.sin(t0), z1))
    return mesh.orient()


def ring_solid(rings):
    mesh = Mesh()
    for low, high in zip(rings, rings[1:]):
        for i in range(len(low)):
            j = (i+1) % len(low)
            mesh.quad(low[i], low[j], high[j], high[i])
    for ring, reverse in [(rings[0], True), (rings[-1], False)]:
        center = tuple(sum(p[i] for p in ring)/len(ring) for i in range(3))
        for i, a in enumerate(ring):
            b = ring[(i+1) % len(ring)]
            mesh.triangle(center, b if reverse else a, a if reverse else b)
    return mesh.orient()


def tray(width=60, depth=40, height=18):
    mesh = Mesh()
    rings = [[(x, y, z) for x, y in rectangle(w, d)] for w, d, z in
             [(width, depth, 0), (width, depth, height), (width-4, depth-4, height), (width-4, depth-4, 3)]]
    for a, b in zip(rings, rings[1:]):
        for i in range(4):
            j = (i+1) % 4
            mesh.quad(a[i], a[j], b[j], b[i])
    for a, b, c in [(0, 2, 1), (0, 3, 2)]:
        mesh.triangle(*(rings[0][i] for i in (a, b, c)))
    for a, b, c in [(0, 1, 2), (0, 2, 3)]:
        mesh.triangle(*(rings[-1][i] for i in (a, b, c)))
    return mesh.orient()


def fixtures():
    yield "calibration-block", "Calibration block", "STL", extrude(rectangle(40, 30), 20), ["dimensions", "flat faces"], "A 40 × 30 × 20 mm block for checking scale, axis directions and flat surfaces.", True
    yield "flanged-spool", "Flanged spool", "STL", lathe([(9, 0), (22, 0), (22, 4), (13, 4), (13, 28), (22, 28), (22, 32), (9, 32)], 80), ["through-hole", "overhangs", "curves"], "A hollow spool with two wide flanges, a narrow barrel and an 18 mm through-bore.", False
    yield "thin-wall-cup", "Thin-wall cup", "STL", lathe([(0, 0), (20, 0), (20, 40), (18.8, 40), (18.8, 2), (0, 2)]), ["thin walls", "cavity"], "A cup with 1.2 mm walls and a 2 mm base. Useful for future wall-thickness analysis.", True
    profile = [(0, 0), (16, 0), (18, 3), (22, 14), (21, 26), (14, 38), (12, 48), (10.5, 48), (12.5, 38), (19.5, 26), (20.5, 14), (16, 3), (0, 3)]
    yield "curved-vase", "Curved vase", "STL", lathe(profile, 96), ["curvature", "hollow"], "A hollow vase with changing slopes, a narrow neck and curved transitions.", False
    rings = [[(x, y, z) for x, y in rectangle(w, w)] for w, z in [(50, 0), (50, 8), (38, 8), (38, 16), (26, 16), (26, 24), (14, 24), (14, 32)]]
    yield "stepped-pyramid", "Stepped pyramid", "STL", ring_solid(rings), ["ledges", "height changes"], "Four square terraces with repeated 8 mm height changes and sharp horizontal ledges.", True
    arch = [(-30, 0), (-20, 0), (-20, 10)] + [(20*math.cos(math.pi-i*math.pi/32), 10+20*math.sin(math.pi-i*math.pi/32)) for i in range(1, 33)] + [(20, 0), (30, 0), (30, 40), (-30, 40)]
    yield "arched-bridge", "Arched bridge", "STL", extrude_profile(arch, 20), ["arch", "unsupported regions"], "A bridge with a curved underside and two feet for future overhang and support analysis.", False
    spiral = []
    for i in range(145):
        angle=TAU*1.4*i/144
        z=40*i/144
        spiral.append([(r*math.cos(angle), r*math.sin(angle), z+h) for r, h in [(12, 0), (24, 0), (24, 3), (12, 3)]])
    yield "helical-ramp", "Helical ramp", "STL", ring_solid(spiral), ["continuous slope", "curvature"], "A solid ribbon rising through 1.4 turns with a constant 3 mm vertical thickness.", False
    dome = [(0, 0), (25, 0)] + [(25*math.cos(i*math.pi/48), 25*math.sin(i*math.pi/48)) for i in range(1, 25)]
    yield "rounded-dome", "Rounded dome", "STL", lathe(dome, 96), ["shallow slopes", "adaptive layers"], "A closed hemisphere whose progressively shallower slopes make layer stepping easy to study.", False

    gear = [(r*math.cos(TAU*i/72), r*math.sin(TAU*i/72)) for i in range(72) for r in [24 if i % 4 in (1, 2) else 20]]
    yield "gear-wheel", "Gear wheel", "OBJ", extrude(gear, 10), ["fine edges", "concavity"], "An 18-tooth geometric wheel. This is a mesh fixture, not a rated mechanical gear.", False
    yield "mounting-bracket", "Mounting bracket", "OBJ", extrude_profile([(0, 0), (45, 0), (45, 6), (8, 6), (8, 40), (0, 40)], 24), ["right angles", "uneven walls"], "An L-shaped bracket with two different wall thicknesses and a long horizontal foot.", False
    yield "faceted-planter", "Faceted planter", "OBJ", lathe([(0, 0), (22, 0), (29, 40), (26, 40), (20, 3), (0, 3)], 6), ["hollow", "facets"], "A six-sided hollow planter with sloping walls, a thick rim and a closed base.", False
    twisted = []
    for i in range(25):
        angle=i*math.pi/48
        twisted.append([(x*math.cos(angle)-y*math.sin(angle), x*math.sin(angle)+y*math.cos(angle), i*2.5) for x, y in rectangle(20, 14)])
    yield "twisted-column", "Twisted column", "OBJ", ring_solid(twisted), ["twist", "changing cross-section"], "A rectangular column twisting 90 degrees across a 60 mm height.", False

    yield "storage-tray", "Storage tray", "3MF", tray(), ["cavity", "thin walls"], "An open rectangular tray with 2 mm walls and a 3 mm base.", False
    yield "support-overhang", "T-shaped overhang", "3MF", extrude_profile([(-6, 0), (6, 0), (6, 35), (25, 35), (25, 42), (-25, 42), (-25, 35), (-6, 35)], 16), ["overhang", "support planning"], "A wide horizontal beam on a narrow stem for support-planning experiments.", False
    assembly=tray(70, 50, 20)
    assembly.combine(extrude(rectangle(32, 22), 8), (0, 0, 5))
    yield "nested-parts", "Nested parts", "3MF", assembly, ["two components", "clearance"], "A tray and a separate rectangular insert with an air gap. A deliberately disconnected assembly.", False
    knob_rings=[]
    for z, base in [(0, 17), (2, 19), (18, 19), (22, 15)]:
        knob_rings.append([((base+1.1*math.cos(16*TAU*i/128))*math.cos(TAU*i/128), (base+1.1*math.cos(16*TAU*i/128))*math.sin(TAU*i/128), z) for i in range(128)])
    yield "ribbed-knob", "Ribbed knob", "3MF", ring_solid(knob_rings), ["small features", "grip ridges"], "A closed knob with sixteen grip ridges and chamfered top and bottom transitions.", False

    housing=[]
    for width, depth, radius, z in [(54, 34, 4, 0), (60, 40, 7, 3), (60, 40, 7, 17), (54, 34, 4, 20)]:
        ring=[]
        for cx, cy, start in [(width/2-radius, depth/2-radius, 0), (-width/2+radius, depth/2-radius, math.pi/2), (-width/2+radius, -depth/2+radius, math.pi), (width/2-radius, -depth/2+radius, math.pi*1.5)]:
            for i in range(9):
                angle=start+i*math.pi/16
                ring.append((cx+radius*math.cos(angle), cy+radius*math.sin(angle), z))
        housing.append(ring)
    yield "rounded-housing", "Rounded housing", "GLB", ring_solid(housing), ["rounded corners", "material"], "A rounded enclosure blank with chamfered transitions. GLB stores positions in metres.", False
    fan=[]
    for i in range(8):
        angle=TAU*i/8
        for radius, offset in [(8, 0), (30, .12), (30, .42), (8, .58)]:
            fan.append((radius*math.cos(angle+offset), radius*math.sin(angle+offset)))
    yield "radial-fan", "Radial fan", "GLB", extrude(fan, 8), ["radial detail", "concavity"], "An eight-blade solid outline for inspecting small gaps and repeated radial features.", False

    yield "precision-block", "Precision block", "STEP", extrude(rectangle(40, 30), 18), ["planar CAD", "units"], "A 40 × 30 × 18 mm solid represented as a planar STEP boundary representation.", False
    yield "tapered-wedge", "Tapered wedge", "STEP", extrude_profile([(0, 0), (50, 0), (50, 25), (0, 5)], 30), ["sloping face", "planar CAD"], "A closed wedge with a sloping top, represented as a planar STEP boundary representation.", False


def normal(mesh, face):
    a, b, c = (mesh.vertices[i] for i in face)
    n = cross(sub(b, a), sub(c, a))
    length = math.sqrt(dot(n, n))
    return tuple(v/length for v in n)


def write_stl(path, mesh, ascii_mode):
    if ascii_mode:
        lines=["solid workbench_fixture"]
        for face in mesh.faces:
            lines.append("  facet normal " + " ".join(f"{v:.9g}" for v in normal(mesh, face)))
            lines.append("    outer loop")
            for i in face:
                lines.append("      vertex " + " ".join(f"{v:.9g}" for v in mesh.vertices[i]))
            lines.extend(["    endloop", "  endfacet"])
        lines.append("endsolid workbench_fixture")
        path.write_text("\n".join(lines)+"\n", encoding="ascii", newline="\n")
    else:
        output=bytearray(struct.pack("<80sI", b"STL Workbench original CC0 fixture; coordinates in millimetres", len(mesh.faces)))
        for face in mesh.faces:
            output.extend(struct.pack("<12fH", *normal(mesh, face), *(v for i in face for v in mesh.vertices[i]), 0))
        path.write_bytes(output)


def write_obj(path, mesh):
    lines=["# STL Workbench original CC0 fixture; coordinates in millimetres", "o workbench_fixture"]
    lines.extend("v " + " ".join(f"{v:.9g}" for v in vertex) for vertex in mesh.vertices)
    lines.extend("f " + " ".join(str(i+1) for i in face) for face in mesh.faces)
    path.write_text("\n".join(lines)+"\n", encoding="ascii", newline="\n")


def write_3mf(path, mesh):
    namespace="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    ET.register_namespace("", namespace)
    model=ET.Element(f"{{{namespace}}}model", {"unit":"millimeter", "{http://www.w3.org/XML/1998/namespace}lang":"en-US"})
    resources=ET.SubElement(model, "resources")
    obj=ET.SubElement(resources, "object", {"id":"1", "type":"model"})
    shape=ET.SubElement(obj, "mesh")
    vertices=ET.SubElement(shape, "vertices")
    for vertex in mesh.vertices:
        ET.SubElement(vertices, "vertex", {axis:f"{value:.9g}" for axis, value in zip("xyz", vertex)})
    triangles=ET.SubElement(shape, "triangles")
    for face in mesh.faces:
        ET.SubElement(triangles, "triangle", {f"v{i+1}":str(value) for i, value in enumerate(face)})
    build=ET.SubElement(model, "build")
    ET.SubElement(build, "item", {"objectid":"1"})
    parts={
        "[Content_Types].xml": b'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>',
        "_rels/.rels": b'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
        "3D/3dmodel.model": ET.tostring(model, encoding="utf-8", xml_declaration=True),
    }
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for name, data in parts.items():
            info=zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type=zipfile.ZIP_DEFLATED
            info.create_system=0
            package.writestr(info, data)


def write_glb(path, mesh):
    positions=[tuple(v/1000 for v in point) for point in mesh.vertices]
    data=bytearray(b"".join(struct.pack("<3f", *point) for point in positions))
    offset=len(data)
    data.extend(b"".join(struct.pack("<3I", *face) for face in mesh.faces))
    bounds_min=[min(p[i] for p in positions) for i in range(3)]
    bounds_max=[max(p[i] for p in positions) for i in range(3)]
    document={"asset":{"version":"2.0", "generator":"STL Workbench"}, "scene":0,
              "scenes":[{"nodes":[0]}], "nodes":[{"mesh":0, "rotation":[-math.sqrt(.5), 0, 0, math.sqrt(.5)]}],
              "meshes":[{"primitives":[{"attributes":{"POSITION":0}, "indices":1, "material":0}]}],
              "materials":[{"pbrMetallicRoughness":{"baseColorFactor":[.72,.31,.16,1], "metallicFactor":0, "roughnessFactor":.7}}],
              "buffers":[{"byteLength":len(data)}],
              "bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":offset,"target":34962}, {"buffer":0,"byteOffset":offset,"byteLength":len(data)-offset,"target":34963}],
              "accessors":[{"bufferView":0,"componentType":5126,"count":len(positions),"type":"VEC3","min":bounds_min,"max":bounds_max}, {"bufferView":1,"componentType":5125,"count":len(mesh.faces)*3,"type":"SCALAR"}]}
    encoded=json.dumps(document, separators=(",",":"), ensure_ascii=True).encode()
    encoded+=b" "*((-len(encoded))%4)
    data.extend(b"\0"*((-len(data))%4))
    path.write_bytes(struct.pack("<III", 0x46546c67, 2, 12+8+len(encoded)+8+len(data))+
                     struct.pack("<II", len(encoded), 0x4e4f534a)+encoded+struct.pack("<II", len(data), 0x004e4942)+data)


def write_step(path, mesh):
    """ISO 10303-203 BREP with explicit vertices, shared edges and planar faces."""
    entities=[]

    def entity(value):
        entities.append(f"#{len(entities)+1}={value};")
        return f"#{len(entities)}"

    def real(value):
        result=f"{value:.9g}"
        return result if "." in result or "e" in result.lower() else result+"."

    points=[entity("CARTESIAN_POINT('',("+",".join(real(v) for v in p)+"))") for p in mesh.vertices]
    vertices=[entity(f"VERTEX_POINT('',{p})") for p in points]
    edges={}
    for face in mesh.faces:
        for start, end in zip(face, face[1:]+face[:1]):
            key=tuple(sorted((start,end)))
            if key in edges:
                continue
            a,b=key
            direction=sub(mesh.vertices[b],mesh.vertices[a])
            length=math.sqrt(dot(direction,direction))
            unit=entity("DIRECTION('',("+",".join(real(v/length) for v in direction)+"))")
            vector=entity(f"VECTOR('',{unit},{real(length)})")
            line=entity(f"LINE('',{points[a]},{vector})")
            edges[key]=entity(f"EDGE_CURVE('',{vertices[a]},{vertices[b]},{line},.T.)")
    faces=[]
    for face in mesh.faces:
        oriented=[]
        for a,b in zip(face,face[1:]+face[:1]):
            edge=edges[tuple(sorted((a,b)))]
            orientation='.T.' if a<b else '.F.'
            oriented.append(entity(f"ORIENTED_EDGE('',*,*,{edge},{orientation})"))
        loop=entity("EDGE_LOOP('',("+",".join(oriented)+"))")
        bound=entity(f"FACE_OUTER_BOUND('',{loop},.T.)")
        n=normal(mesh,face)
        u=sub(mesh.vertices[face[1]],mesh.vertices[face[0]])
        length=math.sqrt(dot(u,u))
        axis=entity("DIRECTION('',("+",".join(real(v) for v in n)+"))")
        ref=entity("DIRECTION('',("+",".join(real(v/length) for v in u)+"))")
        placement=entity(f"AXIS2_PLACEMENT_3D('',{points[face[0]]},{axis},{ref})")
        plane=entity(f"PLANE('',{placement})")
        faces.append(entity(f"ADVANCED_FACE('',({bound}),{plane},.T.)"))
    shell=entity("CLOSED_SHELL('',("+",".join(faces)+"))")
    solid=entity(f"MANIFOLD_SOLID_BREP('workbench_fixture',{shell})")
    length=entity("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
    angle=entity("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
    solid_angle=entity("(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())")
    uncertainty=entity(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-7),{length},'distance_accuracy_value','')")
    context=entity(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({uncertainty})) GLOBAL_UNIT_ASSIGNED_CONTEXT(({length},{angle},{solid_angle})) REPRESENTATION_CONTEXT('',''))")
    representation=entity(f"ADVANCED_BREP_SHAPE_REPRESENTATION('',({solid}),{context})")
    application=entity("APPLICATION_CONTEXT('configuration controlled 3d designs of mechanical parts and assemblies')")
    entity(f"APPLICATION_PROTOCOL_DEFINITION('international standard','config_control_design',1994,{application})")
    product_context=entity(f"PRODUCT_CONTEXT('',{application},'mechanical')")
    product=entity(f"PRODUCT('workbench_fixture','workbench_fixture','',({product_context}))")
    formation=entity(f"PRODUCT_DEFINITION_FORMATION('','',{product})")
    definition_context=entity(f"PRODUCT_DEFINITION_CONTEXT('part definition',{application},'design')")
    definition=entity(f"PRODUCT_DEFINITION('design','',{formation},{definition_context})")
    shape=entity(f"PRODUCT_DEFINITION_SHAPE('','',{definition})")
    entity(f"SHAPE_DEFINITION_REPRESENTATION({shape},{representation})")
    header="ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('STL Workbench original CC0 fixture'),'2;1');\nFILE_NAME('workbench_fixture','2000-01-01T00:00:00',(''),(''),'STL Workbench','STL Workbench','');\nFILE_SCHEMA(('CONFIG_CONTROL_DESIGN'));\nENDSEC;\nDATA;\n"
    path.write_text(header+"\n".join(entities)+"\nENDSEC;\nEND-ISO-10303-21;\n", encoding="ascii", newline="\n")


def generate():
    records=[]
    for slug, label, format, mesh, tags, description, ascii_mode in fixtures():
        folder=MODELS / format.lower()
        folder.mkdir(parents=True, exist_ok=True)
        path=folder / f"{slug}.{format.lower()}"
        if format=="STL":
            write_stl(path, mesh, ascii_mode)
        else:
            {"OBJ":write_obj,"3MF":write_3mf,"GLB":write_glb,"STEP":write_step}[format](path, mesh)
        records.append({"id":slug,"label":label,"format":format,"path":path.relative_to(MODELS).as_posix(),
                        "license":"CC0-1.0","source":"../tools/generate_models.py","units":"m" if format=="GLB" else "mm",
                        "encoding":("ASCII" if ascii_mode else "binary") if format=="STL" else format,
                        "bytes":path.stat().st_size,"triangles":len(mesh.faces),"vertices":len(mesh.vertices),
                        "dimensions_mm":[round(max(p[i] for p in mesh.vertices)-min(p[i] for p in mesh.vertices), 6) for i in range(3)],
                        "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"tags":tags,"description":description})
    manifest={"collection":"STL Workbench original geometry fixtures","version":1,"license":"CC0-1.0",
              "model_count":len(records),"models":records}
    (MODELS / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False)+"\n", encoding="utf-8", newline="\n")
    print(f"Generated {len(records)} original CC0 models across 5 formats.")


if __name__=="__main__":
    generate()
