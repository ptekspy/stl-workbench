import collections
import hashlib
import importlib.util
import json
import math
import re
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
MANIFEST = json.loads((MODELS / "manifest.json").read_text(encoding="utf-8"))


def decode(path):
    if path.suffix == ".obj":
        vertices, faces = [], []
        for line in path.read_text(encoding="ascii").splitlines():
            if line.startswith("v "):
                vertices.append(tuple(map(float, line.split()[1:])))
            if line.startswith("f "):
                faces.append(tuple(int(n)-1 for n in line.split()[1:]))
        return vertices, faces
    if path.suffix == ".3mf":
        with zipfile.ZipFile(path) as package:
            assert set(package.namelist()) == {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"}
            tree = ET.fromstring(package.read("3D/3dmodel.model"))
        assert tree.attrib["unit"] == "millimeter"
        ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
        vertices = [tuple(float(v.attrib[k]) for k in "xyz") for v in tree.findall(".//m:vertex", ns)]
        faces = [tuple(int(f.attrib[k]) for k in ("v1", "v2", "v3")) for f in tree.findall(".//m:triangle", ns)]
        return vertices, faces
    if path.suffix == ".glb":
        data = path.read_bytes()
        magic, version, length = struct.unpack_from("<III", data)
        assert (magic, version, length) == (0x46546C67, 2, len(data))
        size, kind = struct.unpack_from("<II", data, 12)
        assert kind == 0x4E4F534A
        doc = json.loads(data[20:20+size])
        bin_size, bin_kind = struct.unpack_from("<II", data, 20+size)
        assert bin_kind == 0x004E4942
        binary = data[28+size:28+size+bin_size]
        assert len(binary) == doc["buffers"][0]["byteLength"]
        vertices = [tuple(v*1000 for v in struct.unpack_from("<3f", binary, i*12)) for i in range(doc["accessors"][0]["count"])]
        view = doc["bufferViews"][1]
        faces = [struct.unpack_from("<3I", binary, view["byteOffset"]+i*12) for i in range(doc["accessors"][1]["count"]//3)]
        return vertices, faces
    if path.suffix == ".stl":
        data = path.read_bytes()
        if data.startswith(b"solid "):
            points = [tuple(map(float, line.split()[1:])) for line in data.decode("ascii").splitlines() if line.strip().startswith("vertex ")]
        else:
            count = struct.unpack_from("<I", data, 80)[0]
            assert len(data) == 84+count*50
            points = [struct.unpack_from("<3f", data, 96+i*50+j*12) for i in range(count) for j in range(3)]
        vertices, faces, lookup = [], [], {}
        for i in range(0, len(points), 3):
            face = []
            for point in points[i:i+3]:
                key = tuple(round(x, 5) for x in point)
                if key not in lookup:
                    lookup[key] = len(vertices)
                    vertices.append(point)
                face.append(lookup[key])
            faces.append(tuple(face))
        return vertices, faces
    if path.suffix == ".step":
        data = path.read_text(encoding="ascii")
        entities = dict(re.findall(r"#(\d+)=(.*?);", data))
        cartesian = {ref: tuple(map(float, re.search(r"\(([^()]*)\)\)$", body)[1].split(","))) for ref, body in entities.items() if body.startswith("CARTESIAN_POINT")}
        point_ids = list(cartesian)
        vertices = list(cartesian.values())
        vertex_points = {ref: re.search(r"#(\d+)", body)[1] for ref, body in entities.items() if body.startswith("VERTEX_POINT")}
        faces = []
        for body in entities.values():
            if not body.startswith("EDGE_LOOP"):
                continue
            face = []
            for edge_id in re.findall(r"#(\d+)", body):
                oriented = entities[edge_id]
                edge = entities[re.search(r"#(\d+)", oriented)[1]]
                start, end, _ = re.findall(r"#(\d+)", edge)
                vertex = start if oriented.endswith(".T.)") else end
                face.append(point_ids.index(vertex_points[vertex]))
            faces.append(tuple(face))
        assert "MANIFOLD_SOLID_BREP" in data and "SI_UNIT(.MILLI.,.METRE.)" in data
        referenced = set(re.findall(r"#(\d+)", data))
        assert referenced == set(entities)
        return vertices, faces
    raise AssertionError("Unrecognised fixture format")


class ModelTests(unittest.TestCase):
    def test_twenty_distinct_files_with_exact_format_distribution(self):
        records = MANIFEST["models"]
        self.assertEqual(len(records), 20)
        self.assertEqual(len({m["id"] for m in records}), 20)
        self.assertEqual(collections.Counter(m["format"] for m in records), {"STL": 8, "OBJ": 4, "3MF": 4, "GLB": 2, "STEP": 2})
        files = [p for p in MODELS.rglob("*") if p.suffix in {".stl", ".obj", ".3mf", ".glb", ".step"}]
        self.assertEqual(len(files), 20)

    def test_serialized_geometry_bounds_topology_winding_and_hashes(self):
        for model in MANIFEST["models"]:
            with self.subTest(model=model["id"]):
                path = MODELS / model["path"]
                vertices, faces = decode(path)
                self.assertEqual(len(faces), model["triangles"])
                self.assertEqual(len(vertices), model["vertices"])
                self.assertTrue(all(len(f) == 3 for f in faces))
                self.assertTrue(all(math.isfinite(v) for p in vertices for v in p))
                for i in range(3):
                    size = max(p[i] for p in vertices)-min(p[i] for p in vertices)
                    self.assertAlmostEqual(size, model["dimensions_mm"][i], places=4)
                edges = collections.Counter(tuple(sorted((a,b))) for face in faces for a,b in zip(face, face[1:]+face[:1]))
                self.assertTrue(all(count == 2 for count in edges.values()), "Open or nonmanifold edge")
                directed = collections.Counter((a,b) for face in faces for a,b in zip(face,face[1:]+face[:1]))
                self.assertTrue(all(directed[(b,a)] == count for (a,b),count in directed.items()), "Inconsistent face winding")
                volume = 0
                for ia, ib, ic in faces:
                    a,b,c = vertices[ia],vertices[ib],vertices[ic]
                    volume += (a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]))/6
                self.assertGreater(volume,0)
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),model["sha256"])
                self.assertEqual(path.stat().st_size,model["bytes"])

    def test_fixed_metadata_and_no_external_resources(self):
        self.assertNotIn(b"\r",(MODELS/"manifest.json").read_bytes())
        for model in MANIFEST["models"]:
            path = MODELS/model["path"]
            self.assertEqual(model["license"],"CC0-1.0")
            self.assertEqual(model["units"],"m" if model["format"]=="GLB" else "mm")
            if model["format"] in {"OBJ","STEP"} or model["encoding"]=="ASCII":
                self.assertNotIn(b"\r",path.read_bytes())
            if model["format"]=="3MF":
                with zipfile.ZipFile(path) as package:
                    self.assertTrue(all(i.date_time==(1980,1,1,0,0,0) for i in package.infolist()))
                    self.assertFalse(package.comment)
                    for member in package.namelist():
                        text=package.read(member).decode()
                        self.assertNotIn("<metadata",text)
                        self.assertNotIn('TargetMode="External"',text)
            if model["format"]=="GLB":
                data=path.read_bytes()
                size=struct.unpack_from("<I",data,12)[0]
                doc=json.loads(data[20:20+size])
                self.assertEqual(doc["asset"],{"version":"2.0","generator":"STL Workbench"})
                self.assertTrue(all("uri" not in b for b in doc["buffers"]))
            if model["format"]=="STEP":
                self.assertIn("(''),(''),'STL Workbench'",path.read_text())

    def test_regeneration_is_byte_for_byte_deterministic(self):
        spec=importlib.util.spec_from_file_location("fixture_generator",ROOT/"tools/generate_models.py")
        generator=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(generator)
        with tempfile.TemporaryDirectory() as folder:
            generator.MODELS=Path(folder)
            generator.generate()
            self.assertEqual((Path(folder)/"manifest.json").read_bytes(),(MODELS/"manifest.json").read_bytes())
            for record in MANIFEST["models"]:
                self.assertEqual((Path(folder)/record["path"]).read_bytes(),(MODELS/record["path"]).read_bytes())


if __name__=="__main__":
    unittest.main()
