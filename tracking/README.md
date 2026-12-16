# Fin Lab

Open `app/index.html` to inspect the model offline. For physical bench testing and live MPU6050 data, run `run_fin_lab.py` and open http://127.0.0.1:8765/. Each browser saves its pin assignments, trim and visual reversal locally.

## Inspect and identify

The model starts nose-up. Drag to orbit, scroll to zoom, and click a fin to select it. The 3D model is a visual reconstruction with illustrative pivots. The original STEP assembly is available for CAD inspection.

1. Open **Bench fin test**. Stand the model upright with the MPU facing you. Call the nearest fin **Front** and the farthest **Back**. Left and right are from where you stand.
2. Select **Enable physical servos**. This commands all four outputs to 90°. Pick an Uno pin and press **Wiggle**. It tests only that pin, up to 6° each way, and returns to its starting command.
3. Click the position you saw move, or click that blade on the model. The pin tile shows the saved position. Repeat for the next unknown pin. Choosing the next pin sends no movement command.
4. If **Nothing moved**, check servo power, the shared ground and which digital pin carries the signal wire. The supplied sketch tests D3, D9, D5 and D6. It has no physical position feedback. You can retest any saved pin or remove an incorrect assignment under **Manual angle & calibration**.

Under **Manual angle & calibration**, the slider commands 60°–120°. The CAD pivot previews one degree per degree of servo travel relative to the selected fin’s saved neutral, with optional visual reversal. Actual linkage travel can differ. “Board accepted” reports a serial acknowledgement. Unidentified physical outputs have no assumed CAD blade. With physical servos disabled, click a blade to preview it without moving hardware. Disabling output requests 90° on every channel.

## Follow live MPU6050 data

Leave the Arduino and sensor connected, then close any Serial Monitor using COM7. Run the reader from this folder.

```powershell
python .\bridge\read_mpu_com7.py
```

For PyCharm, open and run `run_fin_lab.py` at the project root. It always starts the same COM7 reader.

The script uses pySerial. If it is missing, install it with `python -m pip install pyserial`. The reader takes over COM7 from Arduino Serial Monitor at 115200 baud. Open **http://127.0.0.1:8765/** while it is running. The same MPU lines appear in the terminal and stream directly to Fin Lab without a log file. Stop the reader with Ctrl+C.

The small COM7 box shows the latest complete MPU line. Its numbers retain their printed precision. The replica starts upright from the first live acceleration sample, then uses the raw `Acc[g]` values. The confirmed mounting frame is +X vehicle-left, +Y down, and +Z forward toward the viewer. It holds its last pose if the stream goes stale. Absolute yaw is unavailable.

## Track Balloon

Open **Track Balloon** and start the camera. The browser mirrors the feed, downsamples it to 320 px wide, and finds connected sky-blue regions in `app/balloon-tracking.js`. It initially selects the largest region, then follows the nearby region of similar size so other blue objects do not pull the pointer away. Time-based smoothing and a small deadband steady the crosshair while still following movement. The camera and offset panes use the same filtered position; large yellow rings are removed. In both views a visible stationary balloon keeps its live crosshair. If detection drops out, the crosshair turns grey and holds the last measured position and angles until another detection, a camera restart, or a reset.

**Stationary mirror mount (fixed camera).** Use [the stationary mirror sketch](firmware/stationary_mirror/stationary_mirror.ino) on the mount Arduino with two positional servos. The defaults are pan on D3, tilt on D9, neutral at 90 degrees, and travel from 60 to 120 degrees. Check the pin constants against the wiring before uploading. Use a suitable servo supply and a common ground with the Arduino. Start the dashboard and open **Track Balloon**. A fixed image position maps to a fixed pair of servo angles. Both commands advance together. If the target disappears, the camera stops, or updates time out, the sketch holds the last commanded position while powered. A board reset starts at neutral. To reverse a mirrored axis, change its sign in the sketch.

The offset pane shows the target center plus **Roll position** and **Pitch position** converted from pixels to approximate degrees using a 70° horizontal FOV. With a current detection, the page streams the filtered `VISION <pitch> <roll>` to `/servo` at about 10 Hz. Losing the target, stalled camera frames, stopping the camera or leaving the tab sends `VISION OFF`; a held grey pointer never sends steering commands. The separate four-fin sketch also drops vision control after 500 ms without updates. Upload `firmware/active_fin_control/active_fin_control.ino` so LIVE mode accepts those commands. These are image-plane estimates, not fused with the MPU6050; if a fin pair moves the wrong way, flip the sign of that channel in `pitchMix` or `rollMix` and adjust `controlGain`.

Tracking regression checks (no camera or Arduino required):

```powershell
node --test .\tests\balloon-tracking.test.cjs
python -m unittest discover -s .\tests -p "test_balloon_tracking.py"
```

## Project layout

- `app/` holds the browser UI.
- `bridge/` holds the COM7 reader and local live server.
- `firmware/` holds the Arduino sketches.
- `cad/` holds the STEP assembly.

Upload `firmware/active_fin_control/active_fin_control.ino` to apply the corrected tilt direction and the two-mode protocol. In **Live MPU** mode the sketch now mixes calibrated pitch and roll errors into the four fin outputs; channel order is Left, Front, Right, Back. If a fin pair moves the wrong way, flip the sign of that channel in `pitchMix` or `rollMix`; adjust `controlGain` for more or less deflection. **Bench** mode remains the only mode that accepts limited manual servo commands.

