# Polyte

Scan real objects into low-poly OBJ for your games.

Polyte is two independent tools that work together:

1. **Capture** a ring of photos around an object with the Flutter phone app.
2. **Process** the photo set on a Windows PC with COLMAP and OpenMVS.
3. **Get** a centered, textured, low-poly OBJ ready to import into Blender,
   Unity, Godot, Unreal or any other engine.

## How it works

### 1. Capture on your phone

The Flutter app locks portrait orientation, keeps auto focus, tracks how far you
have walked around the object, and takes photos automatically every 10 degrees.
A 36-segment ring shows coverage for three height passes (low, mid and high).
Blurry frames are rejected before they reach the session. When the scan is done,
Share zips the session and opens the system share sheet.

### 2. Process on your PC

The Python tool resizes the photos, runs COLMAP for camera poses and a dense
point cloud, runs OpenMVS for a dense mesh and texture, then cleans, simplifies
and recenters the result. Intermediate files stay in the output folder so an
interrupted run resumes from the last finished stage.

### 3. Get an OBJ

The output folder contains `model.obj`, `model.mtl` and `model_texture.png`.
The mesh is centered at the origin, sits on `y = 0`, has the requested triangle
count (1000 by default), and keeps its UV coordinates through simplification.

## Requirements

- Any phone with a camera. The app targets Android and iOS and works on an
  iPhone 11 without LiDAR.
- Windows 10 or 11 for the processing tool.
- Python 3.11 or newer.
- COLMAP and OpenMVS installed and reachable through `PATH`, `COLMAP_PATH` and
  `OPENMVS_PATH`.
- An NVIDIA GPU is strongly recommended. Without one the pipeline falls back to
  CPU settings and is much slower.
- Flutter 3.47 or newer if you build the capture app yourself. Android builds
  directly on Windows. iOS builds run on GitHub Actions because Xcode requires
  macOS.

## Processing tool setup

From the repository root:

```powershell
cd processing
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
```

Install COLMAP from the official Windows release
(<https://github.com/colmap/colmap/releases>) and OpenMVS by building it with
CUDA support or by using a package manager such as vcpkg. Then point Polyte at
the executables:

```powershell
$env:COLMAP_PATH = "C:\Tools\COLMAP\bin\colmap.exe"
$env:OPENMVS_PATH = "C:\Tools\OpenMVS\bin"
```

`COLMAP_PATH` may be the executable or its install folder. `OPENMVS_PATH` is the
folder that contains `InterfaceCOLMAP`, `DensifyPointCloud`,
`ReconstructMesh`, `RefineMesh` and `TextureMesh`. See
[docs/windows-setup.md](docs/windows-setup.md) for a full walkthrough.

## Processing usage

```powershell
python -m polyte_process <input_folder_or_zip> <output_folder> [--triangles 1000]
```

Example:

```powershell
python -m polyte_process ..\samples\ceramic-mug ..\output\ceramic-mug --triangles 1200
```

You can also use the sample script from the repository root:

```powershell
.\scripts\process-sample.ps1 -InputPath samples\ceramic-mug -OutputPath output\ceramic-mug -Triangles 1000
```

The tool prints progress for every stage, the triangle count before and after
simplification, and the final output paths. If a stage fails, fix the problem
and run the same command again. Finished stages are skipped.

## Capture app setup

```powershell
cd capture_app
flutter pub get
flutter run
```

To build an Android APK on Windows:

```powershell
flutter build apk --release
```

The APK is written to `capture_app\build\app\outputs\flutter-apk\app-release.apk`.
Install it on the phone over USB with `adb install`, or copy the APK to the
phone and open it.

For iOS, trigger the **iOS Build** workflow manually on GitHub Actions. It runs
on a macOS runner, builds the app without code signing and uploads an unsigned
IPA artifact. See
[docs/windows-setup.md](docs/windows-setup.md#ios-builds-without-a-mac) for the
signing and installation options on an iPhone 11.

## Capture tips

- Use soft, even light. Overcast daylight or two diffused lamps work well.
- Avoid direct flash and hard shadows that move between photos.
- Pick a matte object. Shiny, transparent and mirrored surfaces reconstruct
  poorly.
- Add temporary patterned stickers or tape to a plain object so feature
  matching has something to lock onto.
- Keep the object still and walk around it. Do not rotate the object by hand.
- Fill the frame but leave a little space around the object.
- Do three passes: low, mid and high. Keep the phone at the same distance.
- Move slowly. The app waits for roughly 10 degrees of rotation and rejects
  blurry frames.
- Aim for 60 to 100 photos. The app targets 90 and stops at 108, the maximum
  coverage of 36 angles across three passes.

## Repository layout

```text
capture_app/    Flutter capture app for Android and iOS
processing/     Python photogrammetry and mesh processing tool
docs/           Architecture, capture guide and Windows setup
samples/        Instructions for local photo sets (photos are never committed)
scripts/        PowerShell helpers
```

The two parts are independent. They share no code and only exchange a folder or
ZIP of JPEG photos and an output OBJ.

## Verification

```powershell
cd processing
python -m pytest

cd ..\capture_app
flutter analyze
flutter test
```

The processing tests cover mesh cleanup, simplification, recentering and OBJ
round-tripping. The Flutter tests cover session coverage, yaw-to-segment mapping,
pass progression and blur scoring.

## Roadmap

- Texture baking and UV atlas repacking after simplification.
- Delighting to remove baked-in lighting from the texture.
- On-device processing for previews and quick scans.
- Optional cloud processing queue.
- Material and roughness estimation.
