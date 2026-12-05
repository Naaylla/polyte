# Samples

This folder is intentionally empty in the repository. Photo sets are large and
are never committed.

To test the processing pipeline locally, create a folder such as
`samples/ceramic-mug/` and drop 50 to 100 JPEG photos of one object into it.
Use a flat folder with no subdirectories. Photos from the Polyte capture app
already follow this layout.

Then run:

```powershell
.\scripts\process-sample.ps1 -InputPath samples\ceramic-mug -OutputPath output\ceramic-mug
```

Or run the tool directly:

```powershell
cd processing
python -m polyte_process ..\samples\ceramic-mug ..\output\ceramic-mug --triangles 1000
```

The output folder receives `model.obj`, `model.mtl`, `model_texture.png` and a
`work/` folder with intermediate COLMAP and OpenMVS files. Keep `work/` so an
interrupted run can resume.

The `.gitignore` excludes every subfolder under `samples/`, so local photo sets
cannot be committed by accident.
