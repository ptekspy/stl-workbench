# STL Workbench

An offline GUI for opening and inspecting **one STL model at a time**, with a software triangle renderer and a collection of **20 original CC0 models in five formats**. This is the starter for a print-preparation application.

The application uses browser Canvas 2D, a web worker, and a small Python server. It has no package downloads, CDN, telemetry, accounts, GPU requirement, or external runtime service. Models opened from disk stay in browser memory; they are not uploaded to the local server or stored by the application.

![The offline workbench displaying the original flanged-spool fixture](docs/viewer.png)

## Run

Requirements: **Python 3.10+** and a current Chrome, Edge, or Firefox browser with JavaScript enabled. No `pip install`, `npm install`, or build step is needed.

```sh
python3 server.py
```

On Windows, use `python server.py` or double-click `run.bat`. Open **http://127.0.0.1:8080** in a browser. The listener binds to loopback only. Use `--port 8081` to choose another port. Stop it with Ctrl+C.

Keep the entire repository together when copying it to an offline Linux workspace. Open the served URL, not `web/index.html` directly: module workers and sample loading require a local HTTP origin.

## What works now

- Open a local `.stl` file or drag one onto the window.
- Read binary and ASCII STL, including binary files whose header begins with `solid`.
- View a shaded, depth-buffered model using CPU rasterisation in a worker.
- Orbit, pan, zoom, fit, and choose isometric, front, right, or top views. Projection is orthographic in every view.
- Toggle the ground grid and triangle wireframe.
- Inspect triangle count, file size, encoding, and axis-aligned dimensions.
- Choose how STL coordinates should be interpreted: millimetres, centimetres, inches, or metres. Displayed dimensions are always millimetres. Changing units never rewrites the file.
- Search the bundled library and filter it to supported models.
- Reject malformed, empty, non-finite, excessively large, or entirely degenerate geometry while keeping the previous valid model.

STL carries no unit metadata. **Millimetres are an explicit default assumption**, including for local files. The generator uses millimetres for every STL fixture.

### Controls

| Action | Control |
| --- | --- |
| Orbit | Left drag |
| Pan | Shift + drag, right drag, or middle drag |
| Zoom | Scroll |
| Fit current view | F or the fit button |
| Isometric / front / top / right | 1 / 2 / 3 / 4 |
| Toggle grid / wireframe | G / W |

One-finger touch dragging also orbits. Pinch zoom and two-finger gestures are not implemented. On a narrow display the library and inspector move below the viewer.

## Model collection

| Format | Count | Starter import |
| --- | ---: | --- |
| STL | 8 | Supported: 3 ASCII and 5 binary |
| OBJ | 4 | Future milestone |
| 3MF | 4 | Future milestone |
| GLB | 2 | Future milestone |
| STEP | 2 | Future milestone |

All 20 files are original procedural geometry, **not downloaded third-party assets**. They are dedicated under CC0-1.0. The model catalogue, provenance, format conventions, and intended inspection cases are in [models/README.md](models/README.md). All assets are included locally.

Regenerate the collection with the Python standard library:

```sh
python3 -B tools/generate_models.py
```

Generation is deterministic: fixed headers, timestamps, geometry, and archive metadata. `models/manifest.json` records dimensions, triangle counts, file sizes, SHA-256 checksums, and provenance. The two STEP files are planar boundary representations with shared edges and explicit face surfaces; they are not curved CAD examples. GLB positions use metres and a node transform converts the source Z-up geometry to glTF Y-up.

## Tests

The application has no Node dependency. **Node 18+** is optional for the parser and renderer tests:

```sh
node --test tests/*.test.js
python3 -B -m unittest discover -s tests -p "test_*.py" -v
python3 -B tools/check_privacy.py
```

The JavaScript tests exercise real fixture loading, malformed input, unit-coordinate bounds, depth ordering, camera rendering, and recovery from overlapping imports. The Python tests independently decode the exported model formats, check topology, units, bounds, checksums, regeneration, and local HTTP behaviour. The privacy check scans text and metadata in all repository files outside `.git`, including the contents of 3MF archives, GLB JSON chunks, binary STL headers, and PNG text metadata. Image pixels need visual review. It is a targeted check, not a general-purpose personal-data detector.

## Deliberate starter limits

- One active model; **STL import only**. The other 12 models are included on disk and marked as future formats in the GUI.
- Maximum file size: **32 MiB**. Maximum triangles: **250,000**. These are input limits, not a promise of interactive performance at that size. Dense models can render slowly on CPU.
- Framebuffer resolution is capped at 1100 × 850 pixels to bound rendering cost. Lighting is flat shading; no materials, textures, transparency, or perspective projection.
- Opening a mesh is not printability certification. The viewer does not yet check manifoldness, self-intersections, wall thickness, overhang angles, printer limits, or physical strength.
- There is no repair, editing, slicing, adaptive layer calculation, G-code generation, or printer connection yet.

## Source layout

| Path | Purpose |
| --- | --- |
| `server.py` | Loopback HTTP server; only `web/` and `models/` are served |
| `web/app.js` | GUI, files, camera controls, library, and worker coordination |
| `web/src/stl.js` | Validating ASCII/binary STL parser |
| `web/src/renderer.js` | Orthographic CPU rasteriser, depth buffer, grid, and wireframe |
| `web/src/worker.js` | Off-main-thread parsing and rendering |
| `tools/generate_models.py` | Original model definitions and five format writers |
| `tools/check_privacy.py` | Targeted repository and embedded-metadata checks |
| `models/` | Ready-to-use CC0 fixtures, manifest, and licence |
| `tests/` | Parser, rendering, exported-model, and server checks |

## Future work

Natural directions are geometry inspection, cross-section previews, printer profiles, adaptive layer selection against a geometric error tolerance, and eventually toolpath generation. Adding a file format should serve those capabilities. Future milestones should be chosen from actual use and test results.

## Licences and privacy

Application code is [MIT licensed](LICENSE). Generated model files are [CC0-1.0](models/LICENSE). The full CC0 legal text is bundled for offline use.

No personal author names, email addresses, personal filesystem paths, or author metadata are intentionally included outside `.git`. The original assets require no third-party personal author attribution. Provenance identifies the generator and public specification/licence URLs. Git history may contain author identity, as permitted; the application does not serve `.git`.
