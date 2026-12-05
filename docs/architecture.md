# Architecture

Polyte is two independent tools connected by a folder or ZIP of JPEG photos and
one textured OBJ.

```text
Phone app  ->  session folder or ZIP  ->  Windows processing tool  ->  OBJ
```

## Capture app

The Flutter app lives in `capture_app/` and targets Android and iOS.

### Session model

`CaptureSession` owns the scan state:

- 36 segments around the object, 10 degrees each.
- 3 height passes: low, level and high.
- Target of 90 photos, hard stop at 108 photos.
- Coverage bitmap for every pass and segment.
- JSON metadata with capture time, yaw, tilt, sharpness and file name.

A session directory is created under the app documents folder:

```text
Polyte/session_YYYYMMDD_HHMMSS/
```

Photos are named `pass1_seg00.jpg` through `pass3_seg35.jpg`. Re-capturing the
same pass and segment replaces the previous file.

### Orientation tracking

`OrientationTracker` integrates gyroscope Y into yaw and uses the accelerometer
to estimate tilt. The phone is locked to portrait. The current segment is
`round(relativeYaw / 10 degrees) mod 36`.

Gyroscope yaw drifts slowly. A scan lasts a few minutes, so the drift is small
compared with the 10-degree segment spacing. The accelerometer keeps the tilt
reading stable and lets the UI explain which height pass is active.

### Automatic capture

A 100 ms timer evaluates the current pose. Auto capture requires all of:

- The current segment is not covered in this pass.
- Angle error is below 3.5 degrees.
- Angular speed is below 0.6 rad/s.
- The pose has been stable for 350 ms.
- The 900 ms cooldown has elapsed.

After a successful capture the segment turns green. When all 36 segments of a
pass are covered, the app advances to the next pass. Manual shutter capture is
always available and replaces the current segment if needed.

### Blur rejection

`BlurDetector` decodes the JPEG, bakes EXIF orientation, converts to grayscale,
resizes to 512 px wide and computes a four-neighbour Laplacian variance. The
default threshold is 55. A rejected frame does not mark the segment, so the user
can retry after the cooldown.

### Sharing

`SessionStore` writes `session.json` after every capture. On finish it streams
the photos and metadata into `polyte_session.zip` with `ZipFileEncoder` and opens
the system share sheet through `share_plus`. The ZIP can be copied to the PC or
sent to another device.

## Processing tool

The Python package lives in `processing/polyte_process/`.

### Pipeline

```text
input folder/ZIP
  -> prepare and resize photos (max side 2000)
  -> COLMAP sparse reconstruction
  -> COLMAP dense reconstruction and undistortion
  -> OpenMVS InterfaceCOLMAP
  -> OpenMVS DensifyPointCloud
  -> OpenMVS ReconstructMesh
  -> OpenMVS RefineMesh (GPU only)
  -> OpenMVS TextureMesh
  -> load mesh, clean, simplify, recenter
  -> model.obj + model.mtl + model_texture.png
```

Each stage writes a marker under `work/.stages/`. Re-running the same command
skips finished stages and resumes at the first unfinished one.

### Tool discovery

`tooling.py` locates COLMAP and OpenMVS through `COLMAP_PATH`, `OPENMVS_PATH` and
`PATH`. It searches common install layouts, including `bin`, `Release`,
`vcpkg_installed` and OpenMVS tool folders. On Windows it can run `.bat` and
`.cmd` launchers through `cmd.exe`. If `COLMAP_PATH` points at a `.bat` launcher,
the sibling `bin\colmap.exe` is preferred.

### GPU detection

`gpu_check.py` runs `nvidia-smi`. If an NVIDIA GPU is available, COLMAP and
OpenMVS use CUDA settings and `RefineMesh` runs. Otherwise the pipeline selects
CPU settings, skips `RefineMesh` and reports the fallback.

### Mesh processing

- `mesh_loader.py` parses OBJ positions, UVs, normals and faces. It preserves
  separate position and UV indices so textured meshes survive simplification.
- `mesh_cleaner.py` merges duplicate positions, drops degenerate triangles and
  keeps the largest connected component.
- `mesh_simplifier.py` uses `meshoptimizer` with UV attributes when available.
  The fallback clusters vertices by position and UV, collapses faces and cleans
  the result. The default target is 1000 triangles.
- `mesh_transformer.py` centers X/Z and places the lowest point at `y = 0`.
- `obj_writer.py` writes the OBJ, MTL and texture PNG.

### Input and output

The input can be a directory or a ZIP. Images are resized into `work/images` so
the original photos are never modified. The final output is written to the
requested output folder. Intermediates stay under `work`.

## Failure handling

- Missing tools produce install instructions before any heavy work starts.
- COLMAP and OpenMVS command failures include the last 40 output lines.
- Unknown COLMAP options fall back to older flag names.
- CUDA failures fall back to CPU settings where possible.
- Stage markers make reruns idempotent.
- Degenerate meshes produce an empty mesh instead of crashing the pipeline.

## Limits

- No LiDAR is required. The app uses photogrammetry only.
- No delighting, material or roughness estimation.
- No cloud processing, accounts or live 3D preview.
- iOS builds require macOS or a signing service; Windows cannot run Xcode.
