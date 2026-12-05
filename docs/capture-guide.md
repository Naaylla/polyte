# Capture guide

Good photos matter more than any processing setting. The app can reject blurry
frames, but it cannot fix bad lighting, motion blur between frames or a
featureless object.

## What you need

- A phone with a camera. The app works on an iPhone 11 without LiDAR.
- An object that stays still for the whole scan.
- Soft, even light.
- About two to five minutes.

## Prepare the object

- Put the object on a matte surface.
- Remove reflective, transparent and mirrored items from the background.
- Add temporary patterned stickers or painter's tape to plain, glossy or
  featureless areas. The stickers give feature matching something to lock onto.
- Keep the background still. Do not move the object between photos.

## Light

- Use overcast daylight or two diffused lamps.
- Avoid direct flash.
- Avoid hard shadows that move as you walk around.
- Keep the light consistent for all three passes.

## Scan

1. Open Polyte Capture and allow camera and motion access.
2. Stand at a comfortable distance and fill the frame, leaving a little space
   around the object.
3. Press **Start scan**.
4. Hold the phone upright in portrait.
5. Rotate slowly around the object. The app captures when the highlighted ring
   segment is centred and the phone is stable.
6. Complete the low pass, then the level pass, then the high pass. The app
   advances automatically when all 36 segments of a pass are green.
7. Use the shutter button if you need to capture manually. It replaces the
   current segment if it was already captured.
8. Press **Finish and share** when done. Share the ZIP to your PC.

## Passes

- **Low pass:** tilt the phone slightly down. Capture the lower half and the
  base.
- **Level pass:** keep the phone level. Capture the middle band.
- **High pass:** tilt the phone slightly up. Capture the top and any details on
  the upper surface.

Keep the same distance from the object in every pass. Do not zoom.

## What good coverage looks like

- Every segment in all three rings is green.
- Photos overlap by roughly 60 to 80 percent.
- The object stays in the centre of the frame.
- No photo is blurry.
- The background has visible texture or markers.

Aim for 60 to 100 photos. The app targets 90 and stops at 108.

## Common problems

### The app will not auto-capture

- Rotate more slowly.
- Hold the phone still for about half a second.
- Make sure the highlighted segment is centred.
- Check that motion access is enabled.
- Use the shutter button as a fallback.

### Photos are rejected as blurry

- Add more light.
- Hold the phone with both hands.
- Clean the lens.
- Move more slowly.
- Avoid capturing while walking.

### The reconstruction has holes

- Add more overlap.
- Add patterned stickers to plain areas.
- Remove shiny or transparent objects.
- Use softer, more even light.
- Capture the top and bottom more carefully.

### The model looks stretched or incomplete

- Keep the same distance in all passes.
- Do not tilt the phone too far in the low or high pass.
- Make sure the object did not move.
- Check that the background did not change between photos.

## After the scan

Copy `polyte_session.zip` to the Windows PC and run:

```powershell
python -m polyte_process .\polyte_session.zip .\output\my-object --triangles 1000
```

Open `model.obj` in Blender to inspect the result. If the shape is good but the
texture is soft, capture at a higher resolution or add more light.
