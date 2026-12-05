# Windows setup

Polyte has two parts: the Flutter capture app and the Python processing tool.
This guide covers the Windows machine that processes photo sessions.

## 1. Install Python

Install Python 3.11 or newer from <https://www.python.org/downloads/windows/>.
Enable **Add python.exe to PATH** during setup.

```powershell
py --version
```

If `py` cannot find a suitable version, install Python 3.11 or 3.12 explicitly
and use that version in the commands below.

## 2. Install COLMAP

1. Open <https://github.com/colmap/colmap/releases>.
2. Download a Windows release with CUDA support if you have an NVIDIA GPU.
3. Extract it to a stable folder, for example `C:\Tools\COLMAP`.
4. Confirm that `C:\Tools\COLMAP\bin\colmap.exe` exists.

Point Polyte at COLMAP for the current PowerShell session:

```powershell
$env:COLMAP_PATH = "C:\Tools\COLMAP\bin\colmap.exe"
```

`COLMAP_PATH` may be the executable, its `bin` folder, or the install folder.
If it points at a `.bat` launcher, Polyte also looks for `bin\colmap.exe` next to
that launcher.

To make the setting permanent, add `C:\Tools\COLMAP\bin` to your user `PATH`
instead.

## 3. Install OpenMVS

OpenMVS must provide these executables:

- `InterfaceCOLMAP`
- `DensifyPointCloud`
- `ReconstructMesh`
- `RefineMesh`
- `TextureMesh`

Build OpenMVS from <https://github.com/cdcseacave/openMVS> with CMake, or use a
package manager such as vcpkg:

```powershell
vcpkg install openmvs:x64-windows
```

Point Polyte at the folder that contains the executables:

```powershell
$env:OPENMVS_PATH = "C:\Tools\OpenMVS\bin"
```

OpenMVS builds that include CUDA are much faster. Without CUDA the pipeline
skips `RefineMesh`, uses CPU settings and takes longer.

## 4. Install the processing tool

From the repository root:

```powershell
cd processing
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
```

`meshoptimizer` is distributed as a source package. If pip cannot build it,
install the Microsoft C++ Build Tools and retry. Polyte also has a NumPy
clustering fallback, but the meshoptimizer path preserves UVs better.

## 5. Run a session

```powershell
python -m polyte_process C:\Scans\mug C:\Scans\mug-output --triangles 1000
```

The input may be a folder of JPEGs or a ZIP exported by the phone app. The output
contains:

```text
model.obj
model.mtl
model_texture.png
```

Intermediate files are kept in the output `work` folder. If a stage fails, fix
the problem and run the same command again; finished stages are skipped.

## 6. Install the Android app

On Windows, build the APK directly:

```powershell
cd capture_app
flutter pub get
flutter build apk --release
```

The APK is written to:

```text
capture_app\build\app\outputs\flutter-apk\app-release.apk
```

The generated release build uses the Android debug signing key so it installs
locally. Replace it with your own keystore before publishing to a store.

Install it over USB:

```powershell
adb install -r capture_app\build\app\outputs\flutter-apk\app-release.apk
```

You can also copy the APK to the phone and open it. Android may ask you to allow
installing apps from that file manager.

## 7. iOS builds without a Mac

The repository includes a manual **iOS Build** GitHub Actions workflow. It runs
on a macOS runner, builds the app without code signing, packages an unsigned
IPA and uploads it as an artifact.

An unsigned IPA cannot be installed directly on a normal iPhone. Your options
are:

1. **Use a Mac with Xcode.** Open `capture_app/ios/Runner.xcworkspace`, select
   your Apple ID team, connect the iPhone 11 and run the app. This is the
   simplest route for personal use.
2. **Sign the CI build.** Add your Apple Developer certificate and provisioning
   profile as GitHub secrets, then extend the workflow to sign and export a
   development or ad-hoc IPA.
3. **Sideload with a personal Apple ID.** Tools such as AltStore or Sideloadly
   can install a development-signed IPA. Free Apple IDs require re-signing
   roughly every seven days.
4. **Use TestFlight.** Enrol in the Apple Developer Program, sign with an
   App Store distribution profile and upload the build to App Store Connect.

The workflow artifact is still useful for checking that the iOS project
compiles and for handing the unsigned IPA to a signing service.

## Troubleshooting

### COLMAP is not found

```powershell
Get-Command colmap
Test-Path $env:COLMAP_PATH
```

Use the full path to `colmap.exe`, not just the folder, if PATH lookup is
ambiguous.

### OpenMVS is missing an executable

```powershell
Get-ChildItem $env:OPENMVS_PATH
```

`OPENMVS_PATH` must be the folder that directly contains the five executables,
or a parent folder that Polyte can search.

### CUDA errors

Update the NVIDIA driver and confirm the GPU is visible:

```powershell
nvidia-smi
```

If CUDA still fails, unset the CUDA-specific settings or use a CPU build of
COLMAP/OpenMVS. The pipeline reports which fallback it selected.

### The reconstruction has holes

Add more overlap, use softer light, avoid shiny surfaces and add temporary
patterned stickers to featureless objects. See
[capture-guide.md](capture-guide.md).
