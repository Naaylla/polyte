# Polyte Capture

Flutter app for capturing a 36-angle, three-pass photo ring around an object.

## Run

```powershell
flutter pub get
flutter run
```

The app needs camera and motion access. It locks portrait orientation, tracks
yaw with the gyroscope, and captures automatically when the current ring segment
is centred and the phone is stable. Blurry frames are rejected. Finished
sessions are zipped and opened in the system share sheet.

## Build

```powershell
flutter build apk --release
```

For iOS, run the **iOS Build** workflow in the repository root. It produces an
unsigned IPA artifact on a macOS runner.

## Test

```powershell
flutter analyze
flutter test
```
