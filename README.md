# Thermal Image Tool

A desktop tool (Tkinter) that estimates temperatures from saved FLIR ironbow images.

## Use
1. Select an image (examples are in `samples/`).
2. Enter Tmin and Tmax, or detect them with OCR.
3. Click the bottom and then the top of the colour bar to calibrate.
4. Measure by point, drag or area. Press `m` to switch mode, `Esc` to close.

## Run from source
    pip install -r requirements.txt
    python flir_thermal_app.py

OCR needs Tesseract at `C:\Tesseract-OCR\tesseract.exe`. Without it, enter Tmin and Tmax by hand.

## Build
    pip install pyinstaller
    pyinstaller --onefile flir_thermal_app.py

Prebuilt executables are in `dist/`. They predate the latest OCR fix, so rebuild to include it.

## Limitations
- Temperatures are estimated from pixel brightness, not read from the camera's radiometric data.
- OCR assumes the scale shows one decimal place, as in `22.3`. Check the values it fills in.

## Other folders
- `experiments/`: earlier versions and test scripts. Some contain old hardcoded paths.
- `third-party/`: ExifTool source archive.
