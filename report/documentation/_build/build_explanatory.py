"""Build the explanatory report without source listings or code examples."""
from pathlib import Path
import hashlib,json,re
from datetime import datetime,timezone
from docx import Document
from docx.shared import Pt
import build_report as b
from content import CONTENT

OUTPUT=b.REPORT_ROOT/'documentation'/'Fin_Lab_Detailed_Project_Report.docx'
PREFIX_REPLACEMENTS={
'MODE BENCH clears vision selection': 'Selecting BENCH clears camera selection, centers all channels and allows individual manual angle requests. Manual angle requests are rejected outside BENCH. Selecting LIVE also clears camera selection and centers the fins once, after which automatic control resumes. The centering action requests neutral and clears camera selection without changing the current mode. In LIVE, the next automatic update can move the fins again. [S09]',
'The TILT echo visible in the browser': 'The tilt echo visible in the browser checks that numerical information can travel to the board and return. The board repeats that information without using it as a control input. A failed echo produces a five-second pause before retrying. A successful round trip confirms a compatible communication path, not a physically successful correction. [S03, S07, S09]',
'The root launcher, run_fin_lab.py,': 'The root Fin Lab launcher locates the serial bridge relative to the project folder and starts it with COM7 selected. This makes it convenient to run from PyCharm without relying on the IDE’s working-directory setting. It does not automatically discover a different board port. If the device uses another port, select it through the bridge’s port option. [S21]',
'bridge/read_mpu_com7.py combines': 'The Python bridge runs a local web server alongside a background serial reader. It serves the dashboard at 127.0.0.1 on port 8765. The interface files are selected from an explicit list, and the current Arduino sketch can be downloaded through the page. Requests are checked against the expected local address. [S07]',
'The desktop application starts from main.py': 'The desktop application has its own entry point and opens a PySide6 window using the Fusion appearance. Its default configuration selects camera index 1, requests 1280×720 at 30 frames per second, and assumes a 70° horizontal and 43° vertical field of view. Resolution and camera index can be changed in the interface. It does not silently switch to the usual built-in camera at index 0. [S10, S16, S17]',
'BalloonDetector first applies': 'The desktop detector begins with a 5-by-5 Gaussian blur to reduce small variations in the image. It converts the camera’s blue, green and red channels into a hue, saturation and brightness representation. The accepted hue range is 80–115 on OpenCV’s scale, with minimum saturation 40 and minimum brightness 45. A separate check requires blue intensity above 65, at least 8 levels above green and at least 25 above red. Both tests must accept the pixel. [S11]',
'BalloonTracker maintains': 'The desktop tracker keeps a smoothed center and radius, the number of missed observations, the previous grayscale frame, nearby image features, the latest raw detection and an estimated velocity. A new detection more than 320 pixels from the current smoothed center is rejected as an implausible jump. This is an absolute pixel threshold, so its meaning changes with image resolution and target size. [S10, S12]',
'The tracker asks goodFeaturesToTrack': 'The motion estimator looks for up to 45 useful image corners near the detected target. It uses a quality threshold of 0.01, a four-pixel minimum separation and a seven-pixel feature block. On the next frame, optical flow follows those features through a 21-by-21 search window using a multiscale image pyramid. If at least three valid features remain, their median movement over the elapsed time supplies the velocity observation. Otherwise, movement of the raw detected center supplies a fallback. [S12]',
'If detection is absent, the tracker increments': 'When detection is absent, the tracker counts another missed frame, clears its optical-flow features and returns no valid target center. For up to eight missed frames after an existing target, it reports LOST. After that it reports SEARCHING and clears the smoothed center and radius. A predicted target point is never presented as a real detection during this loss period. [S12]',
'Sessions expire after 15 seconds': 'Optional image-analysis sessions expire after 15 seconds without a new frame, and at most four are retained. Access is coordinated to keep session state consistent. Each session has its own detector and tracker. The response includes detection status, motion source, center, radius, pixel displacement and approximate horizontal and vertical angles. The current browser tracker does not use this service, so these limits do not apply to its local pixel analysis. [S08]',
'The browser uses plain scripts loaded': 'The browser loads five kinds of material in a deliberate order: the assembly geometry, the 3D renderer, the sensor-reading helpers, the balloon view and the application controls. These components share their results inside the page. No separate browser framework or package-manager build step is needed by the reviewed interface. The 3D view uses WebGL, the browser graphics system. [S02–S06]',
'The bridge imports pySerial': 'The serial bridge needs pySerial alongside Python’s standard tools. The desktop tracker requires OpenCV version 4.9 or later, NumPy 1.26 or later and PySide6 6.8 or later, according to its dependency record. These are minimum requirements rather than verified installed versions. The bridge loads its optional vision tools only when image analysis is requested, so normal serial work is separate from that dependency path. [S07, S08, S18]',
'The fixed firmware order matters.': 'The fixed firmware order matters. The bench interface discovers which physical fin is connected to each signal pin and saves that association for the visual preview. It does not change the Arduino’s pitch and roll mixing settings or pin order. When observed wiring differs from the onboard assumptions, the wiring or firmware configuration must be reconciled after identification. [S03, S09]',
'The Servo library\'s read()': 'The servo angle reported by the Arduino is the most recent requested angle. The project has no sensor returning the measured horn or blade position. A servo may therefore be disconnected, stalled or mechanically reversed while the software continues to report its requested angle. Physical observation remains necessary when checking movement. [S09]',
'The firmware names left/right lean': 'The firmware calls left/right lean “roll” and toward/away lean “pitch,” using the mounted sensor frame shown above. The accelerometer estimates those inclinations from the direction of gravity. The gyroscope then tracks changes between observations: the corrected Z-axis rate contributes with a reversed sign to roll, and the corrected X-axis rate contributes to pitch. These choices are tied to the documented mounting orientation. [S09]',
'The complementary correction uses': 'The complementary filter has a 0.5-second time constant. At a 10-millisecond update interval, the acceleration observation contributes approximately 1.96% of the correction step; the rest retains the orientation carried forward using angular rate. Roll differences are handled across the ±180° boundary so that a small change near that boundary is not mistaken for a nearly complete revolution. [S09]',
'LIVE is the firmware\'s startup mode.': 'The board starts in LIVE mode. With vision inactive, it compares the estimated pitch and roll with the reference position saved during calibration. Pitch acts on the Left and Right fins in opposite directions; roll acts on Front and Back in opposite directions. The default control gain is 1.0. All channels use a 90° neutral, a 60° lower bound and a 120° upper bound. [S09]',
'The nominal mixing equation is': 'Each fin receives a contribution from the selected pitch or roll error, multiplied by the configured gain and the direction assigned to that fin. This contribution is added to its neutral angle, converted to a whole-degree command and limited to its permitted range. At the current gain, a 15° pitch error produces nominal opposite 15° adjustments on the left and right pair before whole-degree conversion. [S09]',
'The source converts using': 'The current whole-degree conversion is not symmetric around neutral. For a 90° neutral and a negative 1° adjustment, the implemented calculation requests 88° rather than the nominal 89°. A positive 1° adjustment gives 91°. This behavior was identified during file review and should be verified and corrected before a symmetric response is assumed. The report documents the issue; it does not change the firmware. [S09]',
'A valid VISION pitch roll command': 'A valid camera update stores the vertical and horizontal target errors and the time they arrived. In LIVE mode, a fresh camera session replaces the MPU errors selected for fin mixing. Sensor acquisition and orientation estimation continue in the background, but their errors no longer drive the fins while that vision source is selected. The project does not fuse the camera and MPU into a single orientation or pointing estimate. [S09]',
'Fresh means less than 500 ms': 'A camera update is fresh for less than 500 milliseconds. If the selected vision session stops updating, both selected errors become zero and the fins are requested toward neutral. The board keeps the vision session selected during this pause; it does not automatically substitute MPU errors. A fresh update restores camera-driven errors, while ending the vision session restores the MPU path in LIVE mode. [S09]',
'The camera sender uses fetch': 'The current camera sender does not inspect the returned success status or message. A failed HTTP request can therefore leave the visual tracker running without an obvious delivery warning. The bridge also forwards camera updates without waiting for a board acknowledgement. A moving screen marker, a successful local request and actual fin movement are separate observations. A diagnostic page exposes the last camera-command reply and stored servo telemetry for further checking. [S05, S07]',
'The current firmware reports ERR VISION': 'The board can report invalid vision input, a missing BENCH mode, an invalid channel, an unknown command or an overlong message. Direct serial commands are parsed differently from the more strictly validated browser path. The current sketch resets its message buffer on overflow, whereas the alternative four-angle sketch discards the remaining text through the end of the line. More consistent rejection of incomplete or malformed messages remains a useful follow-up. [S09, S19]',
'Per-fin settings are stored under': 'The browser saves a channel association, preview neutral and visual reversal for each fin. Neutral values must remain within 60°–120°, and duplicate channel assignments are rejected when saved settings are loaded. If browser storage is unavailable, the interface warns that changes last only for the current session. Settings belong to that browser profile and page origin, so another browser or local address can have a different saved map. [S03]',
'Neutral and Reverse visual movement': 'Neutral and Reverse visual movement change the displayed blade deflection relative to the requested servo angle. They do not change onboard neutral values, reverse the physical control mixer or measure linkage travel. With physical bench output disabled, an explicitly selected unassigned blade can be previewed without creating a wiring association. [S03]',
'An illustrative line has the form:': 'Each live telemetry record contains three acceleration values, three corrected angular-rate values, roll and pitch relative to the calibrated reference, and four requested servo angles. The bridge keeps the full record for diagnostic use but removes the servo-angle portion from the main text stream delivered to the dashboard. Consequently, the main serial display is not a direct display of measured fin position. [S07, S09]',
'The first accepted gravity direction becomes': 'The first acceptable gravity observation establishes the browser’s upright reference. The renderer computes a three-dimensional rotation that aligns the current gravity direction with that reference. A special case handles the nearly upside-down orientation. Visual changes are blended over 70 milliseconds to avoid an abrupt screen jump. [S03, S06]',
'Each available video frame is processed on': 'Each available video frame is processed in step with the browser’s animation cycle. The analysis image is no more than 320 pixels wide, keeps its original aspect ratio and is not enlarged when the camera supplies a smaller image. It is mirrored before analysis so that the detection coordinates follow the displayed convention. The detector examines the pixels and collects qualifying sky-blue locations. [S05]',
'For the browser\'s analysis frame, dx =': 'The browser measures horizontal displacement from the image center and vertical displacement upward from that center. A target to the right of the mirrored image gives a positive horizontal error; a target above center gives a positive pitch error. Horizontal field of view is configured as 70°. The vertical field of view is derived from that value and the frame’s aspect ratio. [S05]',
'The browser estimates horizontal roll_error': 'The browser converts displacement into an angle using a uniform fraction of the assumed field of view. In a 320-by-180 analysis image, a target 32 pixels right of center gives +7° horizontally. A target 18 pixels above center gives approximately +4.3° vertically with the derived vertical field of view. These are calculated examples that explain the conversion, rather than observations of camera accuracy. [S05]',
'The desktop OffsetCalculator instead uses': 'The desktop application uses a pinhole-camera calculation with focal lengths derived from its configured fields of view. It converts the target’s displacement into a viewing angle, with positive pitch pointing up. For the same 320-pixel width, assumed 70° horizontal field of view and 32-pixel rightward offset, this method gives about +7.97°, compared with the browser’s +7.00°. The two estimates meet at the assumed image edge but differ within the frame. [S05, S15]',
'Circularity is computed as': 'The desktop detector calculates how circular each candidate contour is and records that value with the detection. A circularity setting of 0.42 exists in the configuration, but the detector does not currently use it to reject candidates. It would therefore be inaccurate to say the detector enforces a circular balloon shape. An elongated blue shape can still be selected if it survives the other filters. [S10, S11]',
'The loss path does not fully call reset()': 'The target-loss path does not clear every part of the tracking history. Some raw observations, timestamps and velocity can survive until reacquisition. The desktop Reset tracking button clears the displayed state but does not reset the tracker running inside the camera worker. These differences matter when planning a reset or reacquisition experiment. [S12, S16]',
'CameraWorker runs capture in a QThread': 'The desktop application captures video in a separate worker thread so that image acquisition is separated from the main window. On Windows it first tries DirectShow and then a general capture backend if needed, while keeping the selected camera index. It requests the chosen resolution and frame rate, mirrors each frame before detection and supplies a grayscale image for motion estimation. The viewer receives the image, tracking result and estimated frame rate. [S13]',
'Its FPS estimate blends': 'The displayed frame-rate estimate gives 15% weight to the latest frame interval and retains 85% of the previous estimate. It is a live software indicator rather than a stored benchmark. A capture failure produces an error, exits the loop and releases the camera. Stopping requests the worker to finish and waits up to two seconds. [S13]',
'The right-hand panel scales': 'The desktop offset panel scales the target marker to fit within the widget and limits it to the visible area. Its “Separation” value combines the horizontal and vertical angular components into one magnitude. That value is an image-angle summary, not an independently measured spatial separation. The displayed angles are explicitly approximate. [S15, S16]',
'balloon_fins uses the pin order': 'The alternative four-angle sketch assigns channels to pins 3, 5, 6 and 9. The current Fin Lab sketch instead uses pins 3, 9, 5 and 6. The alternative sketch accepts a complete set of four requested angles between 0° and 180°, applies them and acknowledges the message. It neutralizes the outputs if no new valid command arrives within two seconds. Its 64-byte message buffer discards the remainder of an overlong line. [S19]',
'Its sensor output is comma-separated': 'The alternative sketch sends comma-separated sensor information every 100 milliseconds. Its acceleration smoothing gives each new observation 20% weight and retains 80% of the previous value. Its tilt interpretation assumes a different sensor mounting frame from the current firmware. It does not support the dashboard’s present mode selection, individual-channel bench control or camera-input protocol. [S19]',
'servo_90_test attaches four servos': 'The fixed-neutral test sketch attaches four servos to pins 3, 5, 6 and 9 and requests 90° on every channel. It continues holding those requests without running an interactive control sequence. It does not read the MPU or accept operator commands. It is useful as an isolated neutral-position check rather than a substitute for the main firmware. [S20]',
'The following values are transcribed': 'The following values are taken from the current project files. They describe the implemented settings rather than a set of proven tuning recommendations. The source register identifies the project records behind these values. [S03, S05, S07–S13]',
'The firmware and browser gravity gates differ': 'At the exact gravity limits, the firmware uses strict comparisons, while the browser accepts both the 0.8 g and 1.2 g endpoints. The two-decimal acceleration precision in the telemetry also limits how finely the browser can reconstruct gravity. These are small implementation differences that can matter when diagnosing a threshold case. [S03, S09]',
'Python source files were checked': 'The earlier documentation review checked the syntax of all ten Python files and all five JavaScript files, including the generated display mesh. Those checks completed successfully. The file snapshot was recorded so that later changes can be identified. Syntax checks establish that the files can be parsed; they do not prove every runtime behavior or confirm that all optional packages are installed. [V02]',
'The Word report is intended to serve': 'The report is a project record and an operating reference. Its figures and tables explain the implementation, its settings and the work still requiring evidence. The original CAD, software and dependency files remain in the project folder and are identified in the source register.',
}

def explanatory_content():
 lines=CONTENT.strip().splitlines();out=[];skipping=False
 for line in lines:
  if line.startswith('|Action and example JSON|'):
   out.extend(['|Operator action|What the system does|Meaning of a reply|',
    '|Select BENCH mode|Centers the fins and accepts individual manual requests|The board has accepted manual bench control.|',
    '|Select LIVE mode|Centers once and resumes the selected automatic control path|Automatic control can move the fins again.|',
    '|Request an individual angle|Updates one channel within the bench bounds|Confirms the requested command, not measured fin motion.|',
    '|Center the fins|Requests neutral and clears camera selection|The current control mode remains unchanged.|',
    '|Check the tilt echo|Sends numerical text to the board and receives it back|Checks communication; it does not command a correction.|',
    '|Send camera errors|Forwards horizontal and vertical target offsets|The fast bridge response does not wait for a board acknowledgement.|',
    '|End the camera session|Clears camera selection|LIVE mode returns to the MPU error source.|'])
   skipping=True;continue
  if skipping:
   if line.startswith('|'):continue
   skipping=False
  matched=False
  for prefix,replacement in PREFIX_REPLACEMENTS.items():
   if line.startswith(prefix):line=replacement;matched=True;break
  line=line.replace('the complete readable listings','the source register')
  line=line.replace('the source register near the end of the report','the source register at the end of the report')
  line=line.replace('They are implemented software paths','They are implemented control paths')
  line=line.replace('When visionActive remains true','While camera control remains selected')
  line=line.replace('alpha = 0.35','a smoothing factor of 0.35')
  line=line.replace('detected=False','an invalid detection state')
  line=line.replace('math.hypot(horizontal_angle, vertical_angle)','the combined magnitude of the two angle components')
  line=line.replace('atan2 with configured focal lengths','Pinhole camera geometry')
  line=line.replace('controlGain is 1.0','The configured control gain is 1.0')
  line=line.replace('uprightAcceleration','the upright reference')
  line=line.replace('source-derived behavior','behavior identified from the current implementation')
  line=line.replace('using the measured dt','using the measured elapsed time')
  line=line.replace('pitchMix or rollMix','the pitch or roll mixing direction')
  line=line.replace('sends MODE LIVE','returns the board to LIVE')
  line=line.replace('calls VISION OFF','ends camera selection')
  line=line.replace('check VISION OFF and the return to the MPU source','check the end of camera control and the return to the MPU source')
  line=line.replace('VISION OFF restores the MPU source in LIVE.','Ending the camera session restores the MPU source in LIVE.')
  line=line.replace('CENTER in LIVE','Centering in LIVE')
  line=line.replace('## BENCH, CENTER and returning to LIVE','## BENCH, centering and returning to LIVE')
  if line.startswith('3. Ensure the Python environment'):
   line='3. Ensure that the Python environment used by the bridge has the required serial-communication package, pySerial.'
  if line.startswith('4. From the project root run python'):
   line='4. Run the root Fin Lab launcher from the project folder or from PyCharm. It selects COM7. Use the bridge’s port-selection option when the actual device uses another port.'
  if line.startswith('|Firmware|pitchMix|'):line='|Firmware|Pitch contribution|Left positive; Right negative; Front and Back unaffected|'
  if line.startswith('|Firmware|rollMix|'):line='|Firmware|Roll contribution|Front positive; Back negative; Left and Right unaffected|'
  if line.startswith('|Firmware|controlGain / filterTau|'):line='|Firmware|Control gain / filter time constant|1.0 / 0.5 s|'
  if line.startswith('|Control inputs|'):line='|Control inputs|Mode selection, manual angle, centering, camera errors and echo checks|Four requested angles in one message|None|'
  if line.startswith('|Telemetry prefix|'):line='|Telemetry format|Labelled acceleration, rate, tilt and requested servo angles|Comma-separated sensor values|Startup message only|'
  if line.startswith('|Python / JavaScript syntax|'):line='|Python / JavaScript syntax|All 10 Python and 5 JavaScript files passed the earlier syntax review|No Arduino compilation or hardware acceptance test.|'
  if line.startswith('|HTTP route|'):line='|Local service|Access type|Purpose|'
  line=line.replace('|GET|','|Read|').replace('|POST|','|Submit|')
  if line.startswith('The live fin animation is also a simulation.'):
   line='The live fin animation is a simulation. Reported pitch moves the Left and Right display fins in opposite directions, and reported roll similarly moves Front and Back. Each displayed error is limited to 30° either way. This preview does not use actual servo-angle telemetry or camera commands. During vision control, physical fins can therefore respond to camera offsets while the animation represents a different signal. [S03, S07, S09]'
  out.append(line)
 text='\n'.join(out)
 assert '"action"' not in text
 assert 'sscanf' not in text and '(int)' not in text and 'atan2(' not in text
 assert 'python -m' not in text and 'sys.exit' not in text
 return text

def sources(doc):
 p=doc.add_paragraph('Source register','Heading 1');p.paragraph_format.page_break_before=True
 doc.add_paragraph('References identify the local project records reviewed for this report. File names are provided so the underlying material can be located; no program listings are reproduced.')
 b.table(doc,[['Reference','Project record','Coverage']]+[[sid,rel,purpose] for sid,rel,purpose in b.FILES],widths=[.65,3.0,2.85])
 doc.add_paragraph('V01  Interface captures','Heading 2')
 doc.add_paragraph('The earlier review captured six views of the supplied interface. The synthetic balloon illustration uses a generated test image passed through the real browser detector. No physical camera or serial device was used for these captures.')
 doc.add_paragraph('V02  File checks','Heading 2')
 doc.add_paragraph('Ten Python files and five JavaScript files passed the earlier syntax checks. The source hashes were checked again when preparing this edition. No board upload, Arduino compilation or physical control test was performed as part of report preparation.')

def glossary(doc):
 doc.add_paragraph('Terms used in the report','Heading 1')
 b.table(doc,[['Term','Meaning in this project'],
  ['Accelerometer','The sensor that measures acceleration, including the gravity component used to estimate tilt while the assembly is sufficiently still.'],
  ['Gyroscope','The sensor that measures angular rate. The firmware uses it to carry orientation forward between gravity corrections.'],
  ['Bias','A measured offset in the stationary gyroscope reading that is subtracted from subsequent rate measurements.'],
  ['Complementary filter','The calculation that combines short-term angular-rate changes with slower gravity-based correction.'],
  ['Neutral','The reference servo request, currently 90°. Physical blade alignment still depends on the horn and linkage.'],
  ['Mixing','Converting pitch and roll errors into coordinated requests for the four fins.'],
  ['Saturation','Limiting a requested angle to the configured minimum or maximum.'],
  ['Telemetry','Information sent back from the Arduino, including sensor values, tilt and requested servo angles.'],
  ['Acknowledgement','A reply showing that the board accepted a compatible command; it does not measure the resulting movement.'],
  ['Centroid','The average position of the accepted pixels. In the browser, separate blue regions can contribute to the same average.'],
  ['Contour','The boundary of an image region used by the desktop detector to identify separate candidates.'],
  ['Morphology','Image-mask cleanup used to remove small features and fill gaps before contour analysis.'],
  ['Optical flow','An estimate of how visible image features move between frames.'],
  ['Field of view','The angular width or height assumed for the camera image when converting pixel displacement into an approximate angle.'],
  ['Stale input','An observation that has become older than the relevant freshness threshold. The dashboard and firmware have different responses to stale information.'],
  ['LIVE and BENCH','The two onboard control modes: automatic error-based mixing and individual manual output control.']
 ],widths=[1.35,5.15])

def build():
 # Reuse the reviewed evidence only if the source files still match it.
 manifest=json.loads((b.BUILD/'source_manifest.json').read_text())
 for item in manifest:
  assert hashlib.sha256((b.ROOT/item['path']).read_bytes()).hexdigest()==item['sha256'],item['path']
 text=explanatory_content();b.CONTENT=text
 doc=Document();b.setup(doc)
 doc.core_properties.title='Fin Lab: Detailed Project Report'
 doc.core_properties.subject='Design, development, operation and current project status'
 doc.core_properties.created=datetime(2026,12,5,tzinfo=timezone.utc)
 doc.core_properties.modified=datetime(2026,12,5,tzinfo=timezone.utc)
 p=doc.add_paragraph('Fin Lab','Title');p.paragraph_format.space_before=Pt(12)
 doc.add_paragraph('Detailed project report','Subtitle')
 doc.add_paragraph('Four-fin assembly, live orientation and balloon tracking')
 b.pic(doc,'01_dashboard.png','The current assembly display and offline dashboard. No live hardware data is shown.',0)
 doc.add_paragraph('Project record as of 5 December 2026')
 doc.add_paragraph('Design, hardware connections, system behavior, calibration, tracking, operating procedures, verification and remaining work.')
 doc.add_paragraph('The report explains the project through prose, diagrams, screenshots and reference tables. Synthetic illustrations are labelled. Local project records are identified in the source register.')
 doc.add_page_break();doc.add_paragraph('Contents','Title')
 b.field(doc.add_paragraph(),'TOC \\o "1-1" \\h \\z \\u')
 chapters,figures=b.add_content(doc)
 # Let the technical explanation flow; only the cover, contents and register need fixed breaks.
 for p in doc.paragraphs:
  if p.style.name=='Heading 1':p.paragraph_format.page_break_before=False
 first=next(p for p in doc.paragraphs if p.text=='1. Project status and scope')
 first.paragraph_format.page_break_before=True
 glossary(doc)
 sources(doc)
 # Ensure this edition contains no program examples or source-listing paragraphs.
 alltext='\n'.join(p.text for p in doc.paragraphs)+'\n'+'\n'.join(c.text for t in doc.tables for r in t.rows for c in r.cells)
 assert not any(p.style.name=='Source Code' for p in doc.paragraphs)
 for forbidden in ['"action"','sscanf','(int)(','def ','#include','const uint8_t','readable source appendix','Readable source appendix','python -m','sys.exit','globalThis','atan2(']:
  assert forbidden not in alltext,forbidden
 doc.save(OUTPUT)
 (b.BUILD/'explanatory_content.txt').write_text(text,encoding='utf-8')
 print(json.dumps({'file':str(OUTPUT),'chapters':chapters,'image_placements':figures+1,'main_words':len(text.split()),'code_listings':0,'code_examples':0}))

if __name__=='__main__':build()
