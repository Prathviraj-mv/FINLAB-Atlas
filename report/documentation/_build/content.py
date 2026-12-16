CONTENT = r'''
# Project status and scope
Fin Lab now has the main software pieces needed to inspect a four-fin assembly, identify servo wiring on a bench, display MPU6050 measurements and experiment with a sky-blue camera target. The browser interface, local Python bridge, Arduino control sketch and desktop tracking application are present in the project folder. The current firmware contains proportional fin mixing for calibrated MPU tilt and a separate vision-input override.
The useful distinction is between an implemented feature and a demonstrated result. The files establish how the system is intended to behave. They do not establish that the current sketch has been uploaded to the connected board, that each fin moves in the correct physical direction, or that the assembly has met any stability or tracking target. No bench measurement log, flight result, calibrated camera record or signed test sheet was found in the reviewed folder.
This report records the project as it exists on 5 December 2026. It is based on D:\FIN ARDUNI, including the README, browser sources, bridge scripts, three Arduino sketches, desktop tracker and supplied CAD file. It does not reconstruct earlier conversations or claim a dated development history that is absent from those files. Source identifiers such as [S01] refer to the source register near the end of the report.
## What is in place
|Area|Present work|Evidence boundary|
|Assembly inspection|Original STEP file and a packed exterior mesh, WebGL view, orbit, zoom, selection and fin animation|The display is available; animation pivots are illustrative rather than a measured linkage model.|
|Bench work|Four channel tiles, single-channel wiggle, manual angles, fin identification and browser calibration storage|A serial acknowledgement confirms a command reply, not measured fin position.|
|Live orientation|COM7 bridge, server-sent telemetry, roll/pitch readouts and gravity-based model pose|No absolute yaw; browser pose and firmware tilt use different estimation paths.|
|Onboard control|MPU calibration, complementary filter, LIVE/BENCH modes, bounded fin mixing and vision override|Control direction, gain and physical limits still require verification on the assembly.|
|Browser tracking|Mirrored camera, sky-blue pixel centroid, offset display and VISION messages|Color-based detection; no shape recognition, distance estimate or IMU fusion.|
|Desktop tracking|OpenCV masking, contour selection, smoothing, optical-flow velocity and PySide6 display|A separate analysis application; it does not send servo commands in the reviewed code.|
The most complete way to read the project is as a bench development platform with implemented control paths. Treating it as a validated autonomous vehicle would go beyond the evidence. [S01–S20]
@figure 01_dashboard.png|The actual Fin Lab dashboard opened offline. No live sensor was connected for this capture; the interface correctly shows “No IMU feed.”

# How the system fits together
The browser is the operator interface. It loads the assembly, renders its pose, exposes bench controls and processes camera frames. It cannot directly open the Arduino serial port through the current implementation. Commands travel over local HTTP to Python, which owns the serial connection. Sensor text travels in the opposite direction: Arduino to Python, then Python to the browser through an event stream. [S02, S06, S07]
The firmware is responsible for the actual control decision. In LIVE mode it calculates fin commands from either calibrated MPU errors or fresh camera errors. In BENCH mode it holds the manually commanded values. The camera loop does not stream a complete set of four servo angles; it sends two errors and leaves the firmware mixer to turn those errors into four outputs. [S07, S09]
The desktop tracker is a separate route through the image-processing work. It opens a camera itself, detects a blue object, estimates its image motion and displays offsets. The bridge also contains an optional JPEG endpoint that reuses those desktop analysis classes. The current browser tracker performs its own JavaScript pixel scan and does not call that endpoint. These implementations share the general aim of locating a sky-blue target, but they are not one common tracking pipeline. [S05, S07, S08, S10–S17]
@figure 07_architecture.png|System architecture derived from the current source files. Arrows show information paths, not measured timing or performance.
## Three browser tabs and two firmware modes
The browser has Live orientation, Bench fin test and Track Balloon tabs. The Arduino has only LIVE and BENCH control modes. Track Balloon is a browser workflow that uses the firmware's LIVE mixer with vision input selected. Merely displaying the tracking tab does not create a third Arduino mode. [S02, S03, S09]
Opening the page from disk supports model inspection, but the page disables physical bench enabling under the file: protocol. The live bridge serves the same interface at http://127.0.0.1:8765/. Camera startup also expects the browser's media-device API to be available. The README directs the operator to use the local server for physical bench testing and live data. [S01–S03]

# Files, entry points and dependencies
The root launcher, run_fin_lab.py, resolves the bridge path from its own location and runs it with COM7 explicitly selected. This makes it convenient to run from PyCharm without depending on the IDE working directory. It also means that a different port should be selected by invoking bridge/read_mpu_com7.py directly with --port rather than expecting the root launcher to discover the device. [S21]
|Location|Purpose|How it is used|
|run_fin_lab.py|Convenience launcher|Starts the COM7 bridge.|
|app/|Browser application|Static HTML, CSS and JavaScript, including the packed CAD mesh.|
|bridge/read_mpu_com7.py|Serial reader and local web server|Owns serial access, forwards telemetry and validates commands.|
|bridge/balloon_preview.py|Optional desktop analysis adapter|Accepts decoded JPEG frames and keeps short-lived tracking sessions.|
|firmware/active_fin_control/|Current Fin Lab Arduino sketch|Provides the text protocol and two control modes.|
|cad/ACtIVE FIN.step|Original assembly exchange file|Used for CAD inspection; not parsed by the browser at runtime.|
|X Balloon_tracking/|Desktop camera application|OpenCV processing and PySide6 interface.|
|X Balloon_tracking/ardunio code/|Two earlier/special-purpose sketches|A four-angle command sketch and a fixed 90° servo test.|
The browser uses plain scripts loaded in a deliberate order: CAD data, scene renderer, telemetry helpers, balloon view and application logic. The scene and telemetry modules expose shared functions on globalThis. There is no package-manager build step or external browser framework in the reviewed app files. The 3D renderer uses the browser's WebGL API directly. [S02–S06]
The bridge imports pySerial in addition to Python standard-library modules. The desktop requirements file lists opencv-python>=4.9, numpy>=1.26 and PySide6>=6.8. Those minimum versions are recorded requirements, not the versions proven to be installed on the operator's computer. The bridge's optional image-analysis imports are lazy, so ordinary serial work can run without importing the vision packages. [S07, S08, S18]
No root requirements file, automated build pipeline or project test suite was found among the reviewed project files. The report's verification checks are listed separately and should not be confused with a maintained test suite.

# Assembly model and mechanical record
The CAD source is cad/ACtIVE FIN.step, a 77,516,624-byte STEP exchange file. Its header records a timestamp of 29 November 2026 at 17:26:25 +05:30, ST-DEVELOPER v20.2 as the preprocessor and Autodesk Translation Framework v15.17.0.0 as the originating system. Its declared schema is AUTOMOTIVE_DESIGN, associated with the AP214 family. These are file-header facts; the timestamp is not evidence of when the physical assembly was built. [S22]
The browser does not load that 77.5 MB file. It loads app/cad-model.js, a 1,669,638-byte packed exterior drawing mesh. Decoding the supplied data gives 10 parts and 34,777 triangles. The assembly labels in that mesh are Untitled:1, canards:1, ec bay:1 and payload:1. These labels provide useful structure, but the report does not infer material specifications, dimensions or manufacturing tolerances from their names. [S23]
The renderer decodes signed 16-bit values. Position components are divided by 4096 and normal components by 32767. Parts 3 through 6 within canards:1 are assigned to the four animated fins. If four CAD fins and a body are available, the imported display is used; otherwise a procedurally constructed body, nose, fin housing and blade set provides a fallback view. [S04, S23]
@figure 03_side.png|Actual side view of the supplied display mesh in the bench interface. The image documents the visualization, not a dimensional inspection.
## What the model can and cannot establish
The model starts nose-up. Front, Side and Reset buttons set standard camera orientations; drag or arrow keys orbit, and wheel or plus/minus controls zoom. An Edges control draws selected geometric feature lines. Fin selection uses a color-coded picking pass, so clicking a visible blade can select its corresponding fin. [S04]
Fin animation rotates around an illustrative pivot in the imported display frame. The README explicitly notes that real linkage travel can differ. A degree of servo-command change should therefore not be treated as a measured degree of aerodynamic blade rotation. The source also does not provide a structural analysis, center-of-gravity measurement, inertia tensor, aerodynamic coefficient set or tolerance stack. Those remain separate engineering records. [S01, S04]
The STEP file remains the appropriate starting point for detailed CAD inspection. For a future mechanical release, the useful additions would be dimensioned drawings, part materials, assembly instructions, fastener details, servo mounting geometry and measured blade travel. They are proposed follow-up records, not completed project outputs.

# Hardware connections and channel identity
The current sketch configures four Servo outputs on digital pins 3, 9, 5 and 6, in that order. It uses Wire for MPU6050 communication and address 0x68 by default. Its comment notes 0x69 as the alternative when AD0 is high. The earlier balloon_fins sketch explicitly describes Uno/Nano SDA on A4, SCL on A5, AD0 grounded and a separate servo supply sharing ground with the Arduino. [S09, S19]
@figure 08_connections.png|Logical connection map compiled from the sketches. It is not a verified wiring photograph or a manufacturer-specific power schematic.
|Current channel|Signal pin|Firmware's assumed physical fin|Pitch coefficient|Roll coefficient|
|1|D3|Left|+1|0|
|2|D9|Front|0|+1|
|3|D5|Right|−1|0|
|4|D6|Back|0|−1|
The fixed firmware order matters. The bench interface lets the operator discover which physical fin is wired to each pin, and it saves that association locally. Those browser assignments are used for the visual preview. They do not rewrite pitchMix, rollMix or the pin array in the Arduino. If the physical wiring differs from the firmware assumptions, correct the wiring or firmware configuration after identification. [S03, S09]
Servo model, rated voltage, stall current, torque, horn geometry, cable lengths and supply capacity are not specified in the project folder. A complete bill of materials cannot be reconstructed from pin numbers alone. The connection diagram deliberately avoids inventing part numbers or power ratings. Verify the markings and documentation for the actual sensor breakout and servos before fixing a final electrical design.
The Servo library's read() result is the last commanded angle. It is not a sensor that measures horn or blade position. The telemetry therefore reports commanded servo angles even if a servo is stalled, disconnected or mechanically reversed. Physical observation remains necessary. [S09]

# Coordinate frames, tilt and naming
The project records the mounted MPU frame as +X toward vehicle-left, +Y down the body and +Z forward toward the viewer standing in front of the MPU face. The model's local frame instead uses +X along the nose/up direction, +Y toward vehicle-left and +Z forward. The browser applies the mapping [x, y, z]MPU → [−y, x, z]model before computing orientation. [S01, S06, S09]
@figure 09_axes.png|Fin names and the confirmed mounting convention used by the current code. The front is the operator-facing side of the upright model.
The firmware names left/right lean “roll” and toward/away lean “pitch.” These names should be read in the documented mounting frame. The accelerometer formulas are roll_acc = atan2(ax, −ay) and pitch_acc = atan2(az, sqrt(ax² + ay²)), converted to degrees. The gyro terms used to propagate those estimates are −(gz − bias_z) for roll and +(gx − bias_x) for pitch. [S09]
Yaw requires particular care. The MPU display leaves absolute yaw blank. The camera's horizontal image angle was named yaw in some variables and in the angle-demo dialog, while the current tracking pane labels that quantity Roll position and sends it as the roll field of VISION. It is a horizontal image-plane offset, not a measured vehicle yaw angle. This terminology difference is present in the source and should be resolved before combining subsystems. [S02, S05, S06]
The browser also establishes its upright pose from the first acceptable fresh acceleration sample. The firmware establishes its pitch and roll references during startup calibration. These references may be taken at different moments. A visually upright model and a zero firmware tilt reading are therefore not guaranteed to represent exactly the same reference capture. [S03, S09]

# Arduino startup and MPU6050 acquisition
At startup the sketch begins serial communication at 115200 baud, attaches the four servos and centers them. It starts I²C, applies a 3000 μs Wire timeout and waits 100 ms. It then wakes the MPU and writes register settings for gyro range, accelerometer range and the digital low-pass filter. Failure to configure the sensor enters a centered halt loop that prints a diagnostic and repeatedly requests neutral. [S09]
|Register|Written value|Role in this sketch|
|0x6B|0|Wake the MPU6050.|
|0x1B|0|Select the gyro range used by the 131.0 scaling factor.|
|0x1C|0|Select the acceleration range used by the 16384.0 scaling factor.|
|0x1A|3|Enable the sensor low-pass setting described in the source comments.|
The data read begins at register 0x3B and requests 14 bytes. Seven signed 16-bit words are assembled. The temperature word is present in that block but is not used by the control calculation. Acceleration is converted with raw/16384.0 to g, and angular rate with raw/131.0 to degrees per second. [S09]
Calibration asks the operator to hold the vehicle still in the desired reference position, waits one second and averages 400 samples with a 5 ms delay between samples. The delay contribution is about two seconds, so startup includes roughly three seconds of explicit calibration waiting plus I²C and other execution time. This is an estimate from the code, not a measured boot time. [S09]
The average gyro readings become the three bias terms. Average acceleration becomes the initial roll and pitch and their stored references. Calibration runs on each reset; no saved bias record, temperature compensation model or in-use recalibration command is implemented in the reviewed sketch. Movement during calibration can become part of the assumed reference or bias, so a repeatable startup position is part of the operating procedure.

# Firmware orientation filter and timing
The main loop processes incoming commands first and then waits until at least 10,000 μs have elapsed since the previous sensor update. This is a nominal 100 Hz scheduling condition, not a guarantee of a fixed 100 Hz measured sample rate. Actual timing depends on I²C, serial processing and the rest of the loop. [S09]
Gyro rates propagate the stored roll and pitch estimates using the measured dt. Roll is wrapped into −180° to +180°. When acceleration magnitude is between 0.8 g and 1.2 g, the accelerometer is allowed to correct the estimate. Outside that interval the code retains gyro propagation without that gravity correction. This rejects some acceleration and vibration effects; it does not make the estimator independent of vehicle dynamics. [S09]
The complementary correction uses weight = dt/(0.5 + dt). With dt = 0.010 s, that weight is about 0.0196, so the new accelerometer observation contributes approximately 1.96% of that correction step. The remaining estimate retains the propagated orientation. Roll correction takes the wrapped angular difference so it does not jump across the ±180° boundary. [S09]
If dt exceeds 0.1 s, the estimate is left unchanged for that update and LIVE outputs are centered. A failed MPU read also centers outputs in LIVE mode. BENCH mode is treated differently: it preserves manual output rather than centering on every sensor failure. The diagnostic text “MPU read failed; servos centered.” is printed by that failure branch even though the actual centering call is conditional on LIVE mode. [S09]
Telemetry is printed every 250 ms, nominally 4 Hz. This lower reporting rate keeps text printing separate from the faster control schedule. It also means the browser view updates from a much sparser stream than the onboard control calculation. A smooth screen animation should not be read as proof of a particular control-loop response time.

# Fin control, modes and actual output behavior
LIVE is the firmware's startup mode. When vision is inactive, the mixer uses pitch − pitchReference and wrap180(roll − rollReference). With the default coefficients, pitch acts on Left and Right with opposite signs, and roll acts on Front and Back with opposite signs. controlGain is 1.0. Each output is bounded by a 60° minimum and 120° maximum around a 90° neutral. [S09]
@figure 10_control.png|Input selection and fin mixing in LIVE mode. These are implemented software paths; their physical corrective direction still needs verification.
The nominal mixing equation is offset_i = gain × (pitch_error × pitchMix_i + roll_error × rollMix_i). Before integer conversion, the requested angle is neutral_i + offset_i. The firmware then applies its integer expression and clamps the result. At the configured gain, a 15° pitch error produces nominal opposite 15° offsets on the left and right pair before that integer step. [S09]
## Integer behavior in the current sketch
The source converts using (int)(neutral + offset + (offset >= 0 ? 0.5 : −0.5)). Because the cast is applied after adding the positive neutral angle, the negative branch does not give symmetric rounding around neutral. For neutral 90 and offset −1.0, the expression becomes int(88.5), giving 88; the nominal sum is 89. The corresponding +1.0 offset gives 91. This is a source-derived behavior to verify and correct before relying on a symmetric response; no firmware edit was made for this report. [S09]
@figure 12_mixing.png|Nominal continuous mixing and saturation before the sketch's integer conversion. The asymmetry described above is not plotted in these idealized curves.
## BENCH, CENTER and returning to LIVE
MODE BENCH clears vision selection, centers all channels and allows SET commands. A SET request outside BENCH returns ERR BENCH REQUIRED. MODE LIVE also clears vision selection and centers once, then resumes onboard control. CENTER centers and clears vision selection, but does not change the current mode. In LIVE, the next control update can move the fins again. [S09]
This affects the dashboard wording. Disabling “Enable physical servos” sends MODE LIVE; it does not detach the servos or create an electrically inactive output state. It centers at the mode transition, then LIVE control continues. Leaving the bench workflow likewise returns through that path when output was enabled. The interface's “Physical output off” status should therefore be read as manual bench output being disabled, rather than a promise that no physical servo movement can occur. [S03, S09]
There is no general serial-disconnect watchdog for BENCH in the current sketch. If the host disappears, the last bench command remains. In LIVE without vision, the onboard MPU loop continues independently of the browser. These behaviors differ from the earlier balloon_fins sketch, which has a two-second host-command timeout. [S09, S19]

# Vision selection, loss of target and stale input
A valid VISION pitch roll command stores both errors, marks visionActive true and records its arrival time. In LIVE, fresh vision replaces the MPU errors used by the mixer. The sketch does not combine the two sources into a fused orientation or pointing estimate. MPU acquisition and estimation continue, but their errors do not drive the selected vision session. [S09]
Fresh means less than 500 ms since the last VISION update. When visionActive remains true but updates become stale, both selected errors become zero. The fins are therefore requested toward neutral while that stale session remains selected. The code deliberately does not fall back to MPU control merely because the vision stream pauses. A new fresh update restores vision errors; VISION OFF clears vision selection and restores the MPU path on subsequent LIVE control. [S09]
The browser sends zero pitch and roll when no qualifying sky-blue pixels are found. This keeps an active vision session at zero error while searching. Stopping the camera or leaving the tracking tab calls VISION OFF if vision messages had been sent. A sudden page or process failure may prevent that last message; the firmware's 500 ms freshness check handles that case by choosing zero errors while the vision session remains active. [S03, S05, S09]
The camera sender uses fetch without checking response.ok or reading the reply body. HTTP failures can therefore leave the visual tracker running without a visible command-failure indication. The bridge's fast vision path confirms its local write request rather than waiting for the board echo. A moving target marker, a successful HTTP response and an actual moving fin are three different observations. The diagnostic /vision-status route can expose the last board-side vision reply and servo telemetry. [S05, S07]
No gain schedule, integral term, derivative term, rate limit, aerodynamic model or vision/IMU coordinate fusion appears in this control implementation. These are limits of the present scope, not claims that they are required in one particular future design.

# Local bridge, serial ownership and event delivery
bridge/read_mpu_com7.py combines a ThreadingHTTPServer with a background serial reader. The default bind address is 127.0.0.1 and the port is 8765. Static files come from an explicit asset map, and the current Arduino sketch is available as a download. The server checks the Host header against its local address forms. [S07]
Only the bridge should own COM7 during this workflow. The README instructs the operator to close Arduino Serial Monitor. The port is configured at 115200 baud, a 0.25 s read timeout and a 0.5 s write timeout. DTR and RTS are set false before opening the selected port, with the intent of avoiding an additional line toggle after selection. Opening behavior still depends on the actual USB board and driver; it was not physically tested during preparation of this report. [S01, S07]
The serial reader assembles complete newline-terminated records. It keeps a pending buffer and discards an oversized record until a newline arrives. MAX_LINE_BYTES is 4096. This prevents an incomplete fragment from being treated as a complete telemetry sample and limits the accepted record size. [S07]
Lines starting with Acc[g] and containing the gyro separator are treated as MPU telemetry. The full line is retained for diagnostic servo telemetry. The portion before Servo[deg] is published to the browser and printed to the terminal. Other lines pass through command-reply handling; they are not all displayed as general sensor diagnostics in the UI. This is why a firmware error message can be absent from the main serial box even though the browser eventually reports stale data. [S07]
If serial access fails, the bridge detaches and closes the handle, publishes a serial-fault event and retries after a one-second wait. The server can remain available while the hardware connection is being retried. Reopening COM7 is therefore automatic, but successful reconnect behavior on the physical board remains a bench check. [S07]
The event stream stores the latest published event with a revision number; it is not a persistent history or a replayable log. Clients receive the latest state after a revision change. A 10-second wait with no new state produces a keepalive comment. No long-term telemetry file is created by this code. For experiments that require plots or repeatable evidence, deliberate data recording still needs to be added or performed separately. [S07]

# HTTP endpoints and command protocol
The protocol is text over serial with newline terminators. Browser requests use JSON over local HTTP. Commands with finite angle fields are formatted to three decimal places where appropriate. The bridge's ordinary command path serializes requests and waits up to two seconds for an exact expected board reply or an error. Vision commands use a non-waiting path to avoid holding up the high-frequency camera sender. [S07]
|HTTP route|Method|Purpose|
|/ and mapped app assets|GET|Serve the interface and its scripts, styles and CAD mesh.|
|/imu|GET|Stream waiting, mpu and serial-fault events using text/event-stream.|
|/bench-info|GET|Return acknowledgement support and the selected port; not a physical connectivity test.|
|/vision-status|GET|Return serial connection state, last vision reply, its age and stored servo telemetry.|
|/servo|POST|Validate JSON and forward a mode, manual, echo or vision command.|
|/balloon-preview|POST|Decode a JPEG and run optional desktop tracking analysis.|
|/firmware/active_fin_control/active_fin_control.ino|GET|Download the current sketch.|
The /servo body must be between 1 and 256 bytes. Invalid JSON, request types or validated values produce a 400 response. Serial failures produce 503. A successful ordinary command response means the expected board acknowledgement was received; a successful vision response means the fast forwarding operation completed. [S07]
|Action and example JSON|Serial text|Expected response or behavior|
|{"action":"mode","mode":"bench"}|MODE BENCH|MODE BENCH; center and accept manual control.|
|{"action":"mode","mode":"live"}|MODE LIVE|MODE LIVE; center and resume automatic control.|
|{"action":"set","channel":1,"angle":96}|SET 1 96|SET CH1 96; BENCH required.|
|{"action":"center"}|CENTER|CENTERED; clear vision, keep current control mode.|
|{"action":"tilt","pitch":5,"roll":-3}|TILT 5.000 -3.000|Text echoed by firmware; not an actuator command.|
|{"action":"angles","pitch":5,"yaw":-3}|ANGLES 5.000 -3.000|Text echoed by firmware; not an actuator command.|
|{"action":"vision","pitch":5,"roll":-3}|VISION 5.000 -3.000|Select these image-plane errors for LIVE mixing.|
|{"action":"vision_off"}|VISION OFF|Clear vision selection.|
The bridge validates SET channels from 1 to 4 and integer angles from 60 to 120. The echo and vision fields must be finite numbers between −360 and +360. Firmware VISION parsing separately checks both values and rejects trailing non-whitespace text. The firmware receives a 40-byte command buffer, while the earlier four-angle sketch uses a different 64-byte buffer. [S07, S09, S19]
The current firmware reports ERR VISION, ERR BENCH REQUIRED, ERR CHANNEL, ERR COMMAND or ERR COMMAND TOO LONG for its handled failures. The manual SET parser uses sscanf with two integer fields; direct serial use can differ from the stricter bridge path. Overlong command handling resets the buffer rather than maintaining the earlier sketch's discard-to-newline flag. Stronger line-level validation is a sensible follow-up for a hardened protocol. [S09, S19]

# Browser bench workflow and saved calibration
The bench workflow starts with unknown pin assignments. The operator stands the assembly upright with the MPU face toward them, calls the nearest fin Front, and identifies the other fins from that viewpoint. Choosing a pin selects it without commanding motion. Enabling the bench outputs requests MODE BENCH and waits for the board acknowledgement before presenting physical bench control as ready. [S01, S03]
@figure 02_bench.png|Actual bench interface opened offline, showing unknown assignments and the manual calibration section. Physical output is unavailable in this offline capture.
Wiggle tests only the selected channel. It requests the starting command plus 6°, then minus 6°, then the original command, with 500 ms waits between the two offset stages. Commands are clamped to the 60°–120° interval, so a starting point near a limit gives a smaller movement on that side. After the sequence, the operator records the fin that visibly moved. [S03]
The interface protects one-to-one assignments. If a new observation would replace a saved association, it presents the affected pair and waits for the operator's replacement action. A successful observation advances to another unidentified pin when one remains. “Nothing moved” keeps the saved mapping unchanged and gives a wiring/power check message. A saved association can also be forgotten under manual calibration. [S03]
Per-fin settings are stored under fin-lab:bench-v2 in localStorage. Each entry contains a channel or null, a neutral between 60 and 120, and a visual reversal flag. The loader rejects duplicate channel ownership and invalid saved values. Storage errors are caught, with a message that changes will last only for the current session. These values belong to that browser profile and origin; another browser or localhost address can have a different saved map. [S03]
Neutral and Reverse visual movement affect the CAD preview: displayed deflection is (command − saved neutral) × sign. They do not update the Arduino neutral array, reverse the firmware mixer or measure a linkage. With physical output disabled, an explicitly selected unassigned blade can be previewed without claiming a wire assignment. [S03]
The browser serializes ordinary servo requests through a promise queue. Per-channel revisions and a generation counter prevent superseded slider values or obsolete wiggle steps from becoming current actions after a mode transition. The UI still relies on the bridge and board for actual command execution and on the operator for actual motion confirmation. [S03]

# Live telemetry and the 3D pose
The telemetry helper recognizes signed decimal and scientific-notation values in the Acc[g] fields. It reads optional Tilt[deg] roll and pitch fields without reformatting their printed strings. The readout can therefore preserve the precision supplied by the firmware. The current firmware prints acceleration to two decimal places, gyro to one and tilt to one. [S06, S09]
An illustrative line has the form: Acc[g] X:0.00 Y:-1.00 Z:0.00 | Gyro[deg/s] X:0.0 Y:0.0 Z:0.0 | Tilt[deg] roll:0.0 pitch:0.0 | Servo[deg] pin3:90 pin9:90 pin5:90 pin6:90. This is a constructed format example, not a captured hardware record. The bridge removes the servo suffix from the text it publishes to the main UI stream. [S07, S09]
The model's pose is calculated from acceleration rather than the firmware's complementary-filter roll and pitch. The browser normalizes acceleration only when magnitude is within 0.8–1.2 g and the sample is fresh and newer than the last accepted gravity update. It smooths that direction with a time-dependent weight based on a 450 ms time constant and caps the elapsed interval used for a resumed update at 500 ms. [S03, S06]
The first accepted gravity direction becomes uprightAcceleration. A quaternion aligns current mapped acceleration with that reference. For nearly opposite vectors the helper uses a fixed 180° rotation case. The visual transition blends quaternion endpoints over 70 ms, choosing a consistent sign to avoid an unnecessary long interpolation path. [S03, S06]
The connection status becomes stale after 1500 ms without a fresh sample, checked every 250 ms. The displayed pose holds its last valid reading. This stale-screen behavior does not command a firmware stop. The Arduino may continue LIVE control or hold BENCH values depending on its current mode. [S03, S09]
The live fin animation is also a simulation. It uses [pitch, roll, −pitch, −roll] from reported tilt, with each error clamped to ±30°. It does not consume the physical Servo[deg] values or the active vision commands. During vision operation the actual fins can therefore be driven by camera offsets while a preview based on MPU tilt describes a different signal. [S03, S07, S09]
The TILT echo visible in the browser checks a round trip for pitch and roll text. The firmware echoes that command and returns; it does not apply the echoed numbers as control input. Failed echoes back off for five seconds before retrying. A successful echo confirms that a compatible response path exists, not that a physical correction was achieved. [S03, S07, S09]

# Browser camera acquisition and color detection
Start camera asks for video with an ideal 1280×720 resolution and no audio. An explicit device ID can be selected when multiple cameras are enumerated. The code cancels obsolete startup requests, stops their tracks and applies a 30-second startup timeout. It reports blocked permission, missing device, busy/unreadable camera and disconnected-camera conditions through the status text. [S03]
Each available video frame is processed on requestAnimationFrame. The analysis canvas is at most 320 pixels wide, preserving aspect ratio and avoiding upscaling smaller input. The frame is mirrored before pixel analysis, matching the mirrored display convention. The detector scans all pixels and collects qualifying sky-blue locations. [S05]
|Browser pixel condition|Requirement|
|Blue intensity|B ≥ 105|
|Green intensity|G ≥ 65|
|Red intensity|R ≤ 175|
|Blue dominance|B ≥ 1.35 × R|
|Green dominance|G ≥ 1.12 × R|
|Detection size|At least 20 qualifying pixels in the analysis frame|
The detector returns the mean x and y of all qualifying pixels. It also finds their overall bounding box and uses at least a 7-pixel radius, otherwise half the bounding-box diagonal, for the displayed circle. This is deliberately independent of shape. It does not divide blue regions into objects, choose the largest connected component or verify a balloon outline. Two separate blue objects can pull the centroid between them, and a blue background can dominate the result. [S05]
@figure 05_synthetic_tracking.png|Actual browser detector and overlay processing a generated sky-blue test frame. The balloon image is synthetic; no physical camera, serial link or servo result is represented.
The offset pane maps the detected center into a fixed 480×360 display. Its center crosshair gives the reference and a line connects that reference to the target point. The marker is an image-coordinate visualization. It does not represent a mapped location in the room or a target range. Detection performance under shadows, glare, sky backgrounds, changing exposure or multiple blue objects is not measured in the project files.

# Image offsets, camera angles and the demonstration
For the browser's analysis frame, dx = target_x − width/2 and dy_up = height/2 − target_y. A target on the mirrored image's right gives positive horizontal error; a target above center gives positive pitch. The configured horizontal field of view is 70°. Vertical FOV is derived from that value and the image aspect ratio: 2 × atan(tan(70°/2) × height/width). [S05]
The browser estimates horizontal roll_error = dx × 70°/width and pitch_error = dy_up × vertical_FOV/height. This is a linear mapping across the image. At a 320×180 analysis frame, a target 32 pixels right of center gives +7° horizontally. A target 18 pixels above center gives approximately +4.3° vertically with the derived vertical field of view. These are calculated examples, not observed camera accuracy. [S05]
The desktop OffsetCalculator instead uses focal lengths fx = width/[2 tan(HFOV/2)] and fy = height/[2 tan(VFOV/2)], then atan2(dx, fx) and atan2(dy_down, fy). Its pitch is the negative vertical angle so that up is positive. With the same 320-pixel width, 70° horizontal FOV and +32-pixel offset, the pinhole expression gives about +7.97°, while the browser gives +7.00°. Both meet at the image edge for the assumed FOV, but they differ inside the frame. [S05, S15]
@figure 11_angles.png|Calculated comparison of the current linear browser conversion and the desktop pinhole conversion. The chart uses configuration values and is not a calibration result.
The browser's Angle demo contains five fixed example positions in a 480×360 frame. Its displayed pitch and yaw values are stored constants. They illustrate sign and displacement, but they are not recalculated by the live detector's linear formulas. For example, the far-right example stores yaw +21.8° for dx +144 px, whereas the browser's linear 70° conversion would give +21.0°. Treat the demo as an illustration rather than a numerical acceptance test. [S05]
@figure 06_demo.png|The built-in simulated angle dialog. Its fixed example values use yaw terminology, while the live tracking pane labels the horizontal signal Roll position.
Camera FOV is configured, not measured. No intrinsic calibration matrix, distortion coefficients, camera-to-vehicle rotation or image timestamp synchronization is stored in the project. The camera angles should therefore be described as approximate image-plane errors. They cannot by themselves establish vehicle orientation, target distance or a fused guidance state.

# Desktop balloon detector
The desktop application starts from main.py, creates a QApplication, applies the Fusion style and opens MainWindow. Its default configuration selects camera index 1 rather than silently using index 0, requests 1280×720 at 30 FPS, and assigns a 70° horizontal and 43° vertical FOV. Resolution and camera index can be changed from the interface. [S10, S16, S17]
BalloonDetector first applies a 5×5 Gaussian blur and converts the frame from BGR to HSV. The HSV mask uses lower (80, 40, 45) and upper (115, 255, 255) thresholds in OpenCV's convention. A separate channel test requires blue >65, blue > green +8 and blue > red +25. The two masks are intersected. [S11]
The detector uses a 7×7 elliptical morphology kernel: opening once and closing three times. It then examines external contours, rejects areas below 80 pixels and enclosing-circle radii below 4 pixels, and selects the largest remaining contour by area. A minimum enclosing circle supplies the raw center and radius. [S10, S11]
Circularity is computed as 4π × area/perimeter² and stored in BalloonDetection. The configuration includes min_circularity = 0.42, but the current detect() function does not compare a candidate to that threshold. It would therefore be inaccurate to describe the implementation as enforcing a circular-balloon shape test. Blue elongated shapes that survive the other filters can be selected. [S10, S11]
|Feature|Browser detector|Desktop detector|
|Working color space|Direct RGB pixel ratios|Blurred BGR channels plus HSV mask|
|Object separation|All matching pixels pooled|External contours; largest valid area|
|Cleanup|None beyond threshold and count|Morphological opening and closing|
|Shape threshold|None|Circularity calculated but not enforced|
|Temporal center filter|None in detector|Tracker applies EMA smoothing|
|Angle model|Linear across configured FOV|atan2 with configured focal lengths|
|Servo transmission|VISION via local bridge|No serial command sender in reviewed app|
The different minimum sizes are also applied at different image resolutions. A threshold of 20 pixels in a downsampled browser frame should not be compared directly with an 80-pixel contour threshold at a desktop camera resolution. Lighting, exposure and frame dimensions all affect what these thresholds accept.

# Desktop tracking, velocity and target loss
BalloonTracker maintains a smoothed center and radius, loss count, previous grayscale frame, feature points, last raw detection, timestamps and a filtered velocity. It rejects a detection more than 320 pixels from the current smoothed center as an implausible jump. That distance is a configured absolute pixel threshold rather than a scale-normalized measure. [S10, S12]
When a valid detection is available, its center and radius are updated with an exponential moving average using alpha = 0.35. The first detection initializes the smoothed values directly. Later values contribute 35% of the new observation and retain 65% of the previous estimate. Smoothing reduces visible jitter at the cost of lag. The project does not include a measured lag or noise study. [S12]
The tracker asks goodFeaturesToTrack for up to 45 corners inside a circular region near the detected object, with qualityLevel 0.01, minDistance 4 and blockSize 7. On the next frame, pyramidal Lucas–Kanade optical flow uses a 21×21 window and maxLevel 3. If at least three points remain valid, median displacement divided by dt becomes the motion observation. Otherwise, raw center displacement supplies a fallback. [S12]
Velocity observations with magnitude below 1800 pixels/s are blended as 0.32 × new motion + 0.68 × previous velocity. The result is projected forward for 0.20, 0.40, 0.60, 0.80 and 1.00 seconds. The UI draws this path and a short velocity arrow. This is constant-velocity image-space extrapolation, not a ballistic trajectory or a prediction of fin motion. [S12, S16]
If detection is absent, the tracker increments lost_frames, clears optical-flow points and returns detected=False with no target center. For up to eight lost frames after a previous center, status is LOST; after that it becomes SEARCHING and clears the smoothed center and radius. A predicted point is not promoted into a valid detection during loss. This is a useful property of the current data contract. [S12]
The loss path does not fully call reset(), and some raw history, timestamps and velocity can survive until reacquisition. The GUI's Reset tracking button resets displayed state but does not send a reset request into the running CameraWorker's tracker. Those behaviors should be considered when interpreting a reset or reacquisition experiment. [S12, S16]

# Desktop camera, interface and optional JPEG analysis
CameraWorker runs capture in a QThread and uses DirectShow first on Windows, falling back to CAP_ANY if the selected camera cannot open through that backend. It does not silently switch to camera index 0. It requests configured width, height and FPS, flips each frame horizontally before any detection, converts to grayscale for motion estimation and emits the frame, TrackingResult and a smoothed FPS estimate. [S13]
Its FPS estimate blends 15% of the latest reciprocal frame interval with 85% of the existing estimate. This is a live software estimate rather than a stored benchmark. Capture failure emits an error and exits the loop, with capture.release() in a finally block. Stop requests thread interruption and waits up to 2000 ms. [S13]
The main window offers camera index 0–16 and three resolutions: 1280×720, 1920×1080 and 640×480. It displays the annotated image on the left and an offset panel on the right. The overlay includes center crosshair, target ring, vector to image center, velocity arrow, projected path and pixel offsets. The status line includes tracking source, FPS, offsets, yaw/pitch and image velocity. [S16]
The right-hand panel scales and clamps its display marker into the widget. Its “Separation” field is math.hypot(horizontal_angle, vertical_angle), a combined magnitude of the two angular components. It is not an independently measured spatial angular separation. The source marks angular values approximate. [S15, S16]
The bridge's /balloon-preview endpoint expects image/jpeg and a body from 1 to 500,000 bytes. The analysis adapter accepts a lowercase hexadecimal-and-hyphen session string matching a 36-character pattern, decodes the frame with OpenCV and rejects frames whose pixel area exceeds 1280×720. The session pattern is not a full semantic UUID validation. [S07, S08]
Sessions expire after 15 seconds without a frame, and at most four active sessions are retained. A lock protects the session dictionary and image analysis. Each session stores a detector and tracker; OffsetCalculator converts its result to dx, dy, yaw and pitch in the returned JSON. The current browser code does not use this endpoint, so these controls should not be mistaken for limits on its local JavaScript detector. [S08]

# The two additional Arduino sketches
The X Balloon_tracking/ardunio code directory contains balloon_fins and servo_90_test. Their names and location suggest earlier or specialized bench work, but no dated development history was supplied. They are recorded here as alternative sketches, not as firmware proven to be deployed. [S19, S20]
balloon_fins uses the pin order {3, 5, 6, 9}, which differs from the current Fin Lab order {3, 9, 5, 6}. It accepts C,angle1,angle2,angle3,angle4 with each angle in 0–180, writes all four channels and returns OK. A command must be refreshed within 2000 ms or it neutralizes all outputs. It has a 64-byte command buffer and an overflow flag that discards the rest of an overlong line. [S19]
Its sensor output is comma-separated, beginning IMU, and it reports every 100 ms. Acceleration is low-pass filtered using 0.2 × sample + 0.8 × previous. The tilt formulas use a different mounting assumption from the current sketch: roll = atan2(ay, az), pitch = atan2(−ax, sqrt(ay² + az²)). It does not provide the current MODE, SET or VISION protocol. [S19]
servo_90_test attaches four servos on {3, 5, 6, 9}, initially commands 90° and leaves loop() empty. It is useful as an isolated neutral-position check. It does not read the MPU or accept interactive commands. Its source explicitly writes the starting pulse before attaching each servo. [S20]
|Characteristic|Current active_fin_control|Alternative balloon_fins|servo_90_test|
|Pin order|3, 9, 5, 6|3, 5, 6, 9|3, 5, 6, 9|
|Control inputs|MODE, SET, CENTER, VISION and echo text|C,a,b,c,d|None|
|Manual bounds|60°–120°|0°–180°|90° fixed|
|Telemetry prefix|Acc[g]|IMU,|Startup message only|
|Host timeout|Vision freshness at 500 ms; no general BENCH watchdog|Neutralize after 2000 ms|Not applicable|
Uploading one of these alternative sketches while using the current dashboard would create a protocol mismatch. The browser can still render a model even when the board runs incompatible firmware, so an attractive screen is not proof of software-version compatibility.

# Operating procedures for the current project
These procedures describe how to use the implemented bench workflows. They also state the observations to record so that later reports can distinguish actual results from implementation intent. The current folder does not contain completed records for these procedures. [S01, S03, S07, S09]
## Start the local dashboard
1. Open firmware/active_fin_control/active_fin_control.ino in the Arduino toolchain, check the board selection and port, and upload the current sketch when preparing the hardware for this workflow.
2. Hold the assembly still in the desired reference position during startup calibration. Read the serial startup messages if checking configuration, then close Serial Monitor before handing the port to Python.
3. Ensure the Python environment used for the bridge has pySerial. The project's README gives python -m pip install pyserial as its installation command.
4. From the project root run python .\run_fin_lab.py, or use python .\bridge\read_mpu_com7.py --port COM7 directly. For a different port, use the latter form with the intended port name.
5. Open http://127.0.0.1:8765/. Wait for complete MPU lines and check that the port label, roll and pitch change as expected when the stationary assembly is gently tilted.
6. Record the sketch version, actual pin map, sensor mounting and observed response. Stop the bridge with Ctrl+C after the session.
## Identify the four fins
1. Stand the assembly upright with the MPU facing the operator. Confirm the Front/Back/Left/Right convention before saving any associations.
2. Open Bench fin test. Enabling physical servos requests BENCH and centers all channels at 90°.
3. Select one pin and press Wiggle. Watch the assembly rather than relying on its screen model. Identify exactly one moving fin.
4. Select that observed fin in the interface. Check any replacement prompt before accepting an overwritten mapping.
5. Repeat until all four pins are identified. If nothing moved, inspect signal wiring, suitable servo power and shared ground before repeating.
6. Compare the discovered physical order with the firmware mixer table. A saved browser mapping alone does not correct a mismatch in onboard control.
## Set visual calibration and verify the control direction
1. Use the 60°–120° manual slider only after observing mechanical clearance. A numeric software bound does not prove that the physical linkage can use that entire interval.
2. Set each preview neutral and reversal to match how the visible model should respond. Record any actual mechanical offset separately.
3. If the firmware needs different neutral values, signs or mixing coefficients, make those changes in its arrays and re-upload through the ordinary development process. Those edits were not performed as part of this documentation task.
4. Return to LIVE with the knowledge that automatic control resumes. Apply a small known tilt and observe the real fin pair and direction.
5. Record left/right and front/back response signs, saturation behavior, centering and any oscillation. Do not call the loop verified until those observations exist.
## Run the browser camera experiment
1. Open Track Balloon and start the intended camera. Confirm the device selection and mirrored image convention.
2. Use a single sky-blue target against a background with few competing blue areas. Observe the target ring and the center-offset line.
3. Move the target right, left, above and below center and record the reported signs. Remember that the horizontal channel is labelled Roll position.
4. Check /vision-status and the physical outputs if testing the command path. The camera marker alone does not establish successful serial delivery.
5. Remove the target to check zero-error searching behavior, then stop the camera to check VISION OFF and the return to the MPU source.
6. For a stale-input test, deliberately pause the sender in a controlled bench setup and record whether the fins request neutral after the 500 ms threshold. This remains a proposed physical check until observed.

# Parameter reference
The following values are transcribed from the current source snapshot. They are configuration facts, not tuned performance recommendations. Source locations in the register and the complete listings in the appendix allow the values to be checked without relying on the prose. [S03, S05, S07–S13]
|Subsystem|Parameter|Current value|
|Bridge|Bind address and port|127.0.0.1:8765|
|Bridge|Default serial port / baud|COM7 / 115200|
|Bridge|Read / write timeout|0.25 s / 0.5 s|
|Bridge|Normal acknowledgement wait|2.0 s|
|Bridge|Serial record limit|4096 bytes|
|Bridge|/servo request limit|1–256 bytes|
|Firmware|Pins in channel order|D3, D9, D5, D6|
|Firmware|Neutral / minimum / maximum|90° / 60° / 120° on each channel|
|Firmware|pitchMix|[+1, 0, −1, 0]|
|Firmware|rollMix|[0, +1, 0, −1]|
|Firmware|controlGain / filterTau|1.0 / 0.5 s|
|Firmware|Calibration|400 samples, 5 ms delay each, 1 s lead-in|
|Firmware|Nominal update / print interval|10,000 μs / 250 ms|
|Firmware|Acceptable gravity magnitude|Strictly greater than 0.8 g and less than 1.2 g|
|Firmware|Delayed-update threshold|dt > 0.1 s|
|Firmware|Vision freshness|Age < 500 ms|
|Browser|Freshness threshold|1500 ms|
|Browser|Gravity smoothing / pose transition|450 ms time constant / 70 ms blend|
|Browser|Wiggle sequence|+6°, −6°, 0° relative to start; 500 ms waits|
|Browser camera|Analysis width / horizontal FOV|At most 320 px / 70°|
|Browser camera|VISION update interval|At least 100 ms between sends|
|Browser camera|Camera startup timeout|30 s|
|Desktop|Default camera / requested capture|Index 1 / 1280×720 / 30 FPS|
|Desktop|Horizontal / vertical FOV|70° / 43°|
|Desktop|Minimum area / circle radius|80 px² / 4 px|
|Desktop|Smoothing / loss allowance|0.35 / 8 frames|
|Desktop|Maximum position jump|320 px|
|Desktop|Velocity blend / gate|0.32 new + 0.68 prior / magnitude <1800 px/s|
|JPEG adapter|Maximum body / frame area|500,000 bytes / 1280×720 pixels|
|JPEG adapter|Session retention / count|15 s / at most 4|
The firmware and browser gravity gates differ at the exact endpoints: firmware uses strict comparisons while the browser accepts magnitude >=0.8 and <=1.2. In normal experiments the printed two-decimal acceleration precision also limits how finely the browser can reconstruct gravity. The source register is the authority for these implementation details. [S03, S09]

# Verification completed for this report
The documentation pass reviewed the local files and rendered the actual browser interface in headless Chrome. Six screenshots were captured: offline orientation view, bench view, side view, tracking tab, a synthetic target frame passed through the real browser detector, and the built-in angle demonstration. No uncaught page errors were recorded during that capture sequence. The synthetic scene is labelled wherever it is used. [V01]
Python source files were checked with the bundled runtime's syntax parser. JavaScript files were checked with Node's syntax checker. The source snapshot and hashes were recorded for the register. These checks establish parseability and the visual states observed during capture; they do not establish that every branch is correct or that all optional runtime packages are installed. [V02]
The current firmware was read but not compiled, uploaded or exercised on a board during this documentation task. No COM port was opened and no physical servo command was sent. The report consequently does not invent response curves, measured noise, tracking precision, power draw, test-pass percentages or a completion percentage. Those measurements would require a defined test and an actual record.
|Check|Result recorded here|Practical limit|
|Source review|All functional application, bridge, firmware and desktop source files covered|File presence and code behavior do not prove physical execution.|
|Browser rendering|Six screenshot states; no uncaught page errors in capture|Offline session and synthetic target; no live sensor or camera validation.|
|Python / JavaScript syntax|See verification record included with the build|No Arduino compile or installed-dependency acceptance test.|
|CAD display data|10 mesh parts and 34,777 triangles decoded|No dimensional, strength or manufacturing validation.|
|Document quality|Word pagination and page images checked before delivery|Future edits can change page numbers and wrapping.|
The Word report is intended to serve both as a readable project record and as a handover reference. The source appendix preserves the readable implementation as reviewed. Generated mesh payloads, the large STEP text, Python bytecode and IDE housekeeping files are represented in the inventory rather than printed as pages of machine data.

# Known gaps and work that remains
The first remaining task is physical identity and direction verification. The browser map and firmware assumptions must agree, and each sign must produce the intended physical response in the documented mounting frame. Gain 1.0 is an implemented setting, not evidence of adequate damping or stability. Fin travel, backlash, neutral positions and supply behavior should be measured on the actual assembly. [S03, S09]
The second task is to make output state unambiguous. The current bench checkbox returns to LIVE rather than detaching or inhibiting servo output. CENTER in LIVE also centers only until the automatic loop runs again. A future interface and protocol should explicitly distinguish manual control, automatic control, neutral hold and any true disarmed state if those states are needed. That is a proposed improvement; it is not present in the reviewed snapshot. [S03, S09]
The third task is consistency between control signals and displays. The 3D pose comes from smoothed gravity, readout tilt comes from the firmware filter, simulated fin deflection comes from reported MPU errors, and physical vision control comes from a separate camera path. Showing the active source and actual commanded servo values would make experiments easier to interpret. [S03, S05–S07, S09]
|Open item|Why it matters|Evidence that would close it|
|Fin pin order and signs|An incorrect pair or sign changes the physical response|Recorded one-channel identification and small-tilt direction checks.|
|Negative offset integer conversion|Current conversion is asymmetric around neutral|Corrected expression plus recorded output values around zero.|
|Servo supply and linkage limits|Software angles do not establish current capacity or clearance|Part specifications and observed travel/current measurements.|
|General BENCH disconnect behavior|Host loss can leave the last command held|Defined intended behavior and a controlled unplug test.|
|Browser vision error reporting|Tracker can remain visible while HTTP commands fail|Displayed delivery status and forced-failure checks.|
|Camera geometry|Configured FOV and image signs remain approximate|Intrinsic calibration and camera-to-vehicle mounting record.|
|Detector robustness|Blue regions need not be balloons|Recorded trials across lighting and competing backgrounds.|
|Desktop reset semantics|UI reset does not reset the worker tracker|A worker reset path and reacquisition observations.|
|Data recording|Current feed retains latest state rather than an experiment log|Timestamped capture format and repeatable experiment records.|
|Control validation|No response or stability results are stored|A defined bench test with measured inputs, outputs and acceptance criteria.|
Further refinements can be prioritized once the bench behavior is recorded. Plausible work includes a common angle model, clearer yaw/roll terminology, actual command telemetry in the UI, explicit ownership when several tabs are open, stronger serial-line rejection and a single documented dependency setup. None should be represented as completed until it exists in the project.

# Troubleshooting reference
|Observed symptom|Likely checks from the current design|
|Page opens but shows No IMU feed|If opened from disk, start the Python bridge and use the localhost address.|
|COM7 cannot open|Close Serial Monitor or another serial owner; confirm the actual port; inspect the bridge terminal.|
|Local server cannot start|Check whether port 8765 is already occupied; the script prints its bind error.|
|Board never acknowledges a command|Confirm the current sketch is uploaded; alternative sketches use incompatible protocols.|
|MPU readout becomes stale|Check bridge connection and sensor communication; stale screen state holds the last pose.|
|Model remains upright despite motion|Check fresh complete acceleration fields, accepted gravity magnitude and first-sample reference.|
|Roll/pitch signs look wrong|Recheck MPU mounting against +X left, +Y down, +Z front before changing signs.|
|Wiggle moves a different fin|Record the actual association and reconcile wiring with the fixed firmware mixing order.|
|Nothing moves during wiggle|Check suitable servo power, common ground, selected signal pin, compatible firmware and BENCH acknowledgement.|
|Preview reverses but hardware does not|Reverse visual movement is a browser display option; firmware signs are separate.|
|Fins move after bench is disabled|The command returns the board to LIVE; this is not a detached output state.|
|Camera cannot start|Review permission, selected device, other camera users, localhost availability and startup message.|
|Tracking selects the background|Browser accepts all qualifying blue pixels; isolate target or improve segmentation.|
|Tracker marker moves but fins do not|Check bridge errors, /vision-status, current Arduino mode and actual serial delivery.|
|Camera stop changes fin response|VISION OFF restores the MPU source in LIVE.|
|Desktop camera 1 fails|Choose the intended available index; the code does not silently choose camera 0.|
|Desktop reset seems temporary|The current button resets the view state rather than the worker's tracker state.|
These are diagnostic starting points derived from the implementation, not confirmed causes for a particular hardware fault. Record the exact message, active mode, uploaded sketch and last complete telemetry line when reporting a problem.

# Suggested experiment record and handover notes
A short record for each experiment would make the next project report substantially stronger. Start with the date, board and firmware snapshot, COM port, supply details, physical fin mapping, sensor mounting and camera configuration. Then record the requested input, expected behavior, observed behavior and any retained data or image. Avoid calling a result “working” without saying which behavior was observed.
|Record field|What to write|
|Experiment identity|Date, operator, objective and source snapshot or hash.|
|Physical configuration|Board, servos, power supply, pin map, linkage and MPU orientation.|
|Software configuration|Sketch, Python environment, browser, active mode, gain and mixing signs.|
|Input|Applied tilt, manual command, target displacement or deliberate failure condition.|
|Observation|Actual fin direction/angle, telemetry, timing, camera status and messages.|
|Acceptance basis|A defined expected response with a measurable condition where practical.|
|Evidence location|Saved data, screenshot, photograph or video from the actual experiment.|
|Disposition|Accepted observation, unresolved difference or a specific next check.|
For handover, keep the current firmware sketch, the readable browser and bridge sources, the original STEP file and the desktop tracker together. Preserve the distinction between a browser-local calibration and firmware configuration. If the app is opened through a different origin, explicitly check whether the saved fin associations are still available.
The implementation is now documented from architecture down to parameter and command level. The next useful evidence is a set of repeatable bench observations tied to this source snapshot. Until those exist, the report's status statements remain bounded by file review, syntax checks and the labelled visual captures.
'''
