# FinLab Atlas

Explore a 3D assembly in the browser, follow a sky-blue balloon in a camera feed, or compare survey checkpoints against georeferenced imagery. FinLab Atlas brings the Fin Lab dashboard, a standalone OpenCV desktop tracker, and two mapping tools into one repository.

[Dashboard](tracking/app/) · [Desktop tracker](tracking/X%20Balloon_tracking/) · [Mapping tools](drone%20mapping/) · [Detailed report](report/documentation/Fin_Lab_Detailed_Project_Report.pdf) · [Combined report](report/combine/combines.pdf)

| Offline dashboard | Balloon tracking with a synthetic image |
| :---: | :---: |
| ![Fin Lab 3D viewer with the sensor disconnected](report/documentation/_build/images/01_dashboard.png) | ![Sky-blue balloon and tracking overlay on a simulated camera frame](report/documentation/_build/images/05_synthetic_tracking.png) |

## Explore the dashboard offline

Clone the repository and open the local HTML file in a WebGL-capable browser. The model is bundled with the page, so you can orbit and zoom without installing Python or connecting hardware.

```powershell
git clone https://github.com/Prathviraj-mv/FinLab-Atlas.git
cd FinLab-Atlas
Start-Process .\tracking\app\index.html
```

The offline view shows **No IMU feed** until a live data source is available. The [tracking guide](tracking/README.md) covers the local dashboard and serial bridge. The visualization is illustrative. The project reports describe a bench prototype and do not establish flight performance.

## Run the Python tools

The examples use PowerShell from the repository root and Python 3.13. Choose the tool you need. The desktop tracker and mapping tools can run independently of the dashboard.

### Desktop balloon tracker

The desktop application uses OpenCV for image processing and PySide6 for the interface. Allow camera access when prompted.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ".\tracking\X Balloon_tracking\requirements.txt"
.\.venv\Scripts\python.exe ".\tracking\X Balloon_tracking\main.py"
```

### Survey inspector and waypoint viewer

The survey inspector accepts 8-bit grayscale or RGB GeoTIFFs in WGS 84 / UTM. Open a local orthophoto and compare known checkpoints to see horizontal errors in metres. The waypoint viewer offers synchronized map views with terrain and image features. Online imagery and terrain require internet access.

```powershell
python -m venv ".\drone mapping\.survey-env"
& ".\drone mapping\.survey-env\Scripts\python.exe" -m pip install -r ".\drone mapping\requirements.txt"
& ".\drone mapping\.survey-env\Scripts\python.exe" ".\drone mapping\survey_inspector.py"
```

After setup, you can also double-click **Open survey inspector.cmd** in the mapping folder. To open the waypoint viewer, run the following command.

```powershell
& ".\drone mapping\.survey-env\Scripts\python.exe" ".\drone mapping\waypoint_demo.py"
```

### Local dashboard

The root [launcher](run_fin_lab.py) uses the Python bridge on `COM7` and serves the dashboard at [127.0.0.1:8765](http://127.0.0.1:8765/). The bridge needs [pySerial](tracking/bridge/requirements.txt). Use the offline preview above if you have no serial device.

## Project archive

| Directory | Contents |
| --- | --- |
| [tracking/](tracking/) | Browser app, Python bridge, Arduino sketches, STEP assembly, desktop application, and tests |
| [drone mapping/](drone%20mapping/) | Survey inspector, waypoint viewer, map sources, and terrain and structure layers |
| [report/documentation/](report/documentation/) | Illustrated report in PDF and Word, source figures, and build scripts |
| [report/combine/](report/combine/) | Combined PDF, editable Word copy, and original project report |
| [report/images/](report/images/) | Original image archive |

The [organization manifest](report/organization_manifest.json) records paths and hashes from an earlier reorganization. The reports and manifests are historical snapshots and may differ from the current source.

## Software checks

With Node.js 24 and the desktop tracker dependencies installed in `.venv`, run the following from the repository root. The checks use synthetic input and mock devices.

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\tracking\bridge\requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tracking/tests
.\.venv\Scripts\python.exe -m unittest discover -s tracking/bridge
node --test "tracking/app/*.test.js" "tracking/tests/*.test.cjs"
```

**Known issue** — One legacy camera test in [balloon-tracking.test.cjs](tracking/tests/balloon-tracking.test.cjs) uses an incomplete browser mock and expects earlier behavior. The newer [camera view suite](tracking/app/balloon-view.test.js) covers the current interface.
