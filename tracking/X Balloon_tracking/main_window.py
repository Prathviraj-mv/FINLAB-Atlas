from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QSpinBox, QSplitter, QVBoxLayout, QWidget

from balloon_tracker import TrackingResult
from camera import CameraWorker
from config import DEFAULT_CONFIG, with_camera_index
from offset_calculator import OffsetCalculator, OffsetResult


class OffsetPanel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumWidth(420)
        self.result = OffsetResult(False)
        self.status = "STOPPED"

    def set_result(self, result: OffsetResult, status: str) -> None:
        self.result = result
        self.status = status
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0))
        painter.setRenderHint(QPainter.Antialiasing)
        width, height = self.width(), self.height()
        cx, cy = width / 2.0, height / 2.0
        axis_pen = QPen(QColor(70, 105, 130), 1)
        painter.setPen(axis_pen)
        painter.drawLine(0, int(cy), width, int(cy)); painter.drawLine(int(cx), 0, int(cx), height)
        painter.setPen(QPen(QColor(230, 230, 230), 2)); painter.drawEllipse(int(cx - 4), int(cy - 4), 8, 8)
        painter.drawText(18, 32, "OFFSET VISUALIZATION")
        painter.setPen(QPen(QColor(110, 180, 255), 1)); painter.drawText(18, 55, "Angular values are approximate (configured FOV)")
        if self.result.valid:
            scale = min(width, height) / 700.0
            mx = max(24.0, min(width - 24.0, cx + self.result.dx_px * scale))
            my = max(74.0, min(height - 24.0, cy + self.result.dy_px * scale))
            color = QColor(130, 144, 155) if self.status == "HOLDING LAST POSITION" else QColor(133, 200, 255)
            painter.setPen(QPen(color, 1)); painter.drawLine(int(cx), int(cy), int(mx), int(my))
            painter.setPen(QPen(color, 2))
            painter.drawLine(int(mx - 6), int(my), int(mx + 6), int(my))
            painter.drawLine(int(mx), int(my - 6), int(mx), int(my + 6))
        metrics = [
            f"STATUS: {self.status}",
            f"Horizontal: {self.result.dx_px:+.1f} px   {self.result.horizontal_deg:+.2f}°",
            f"Vertical:   {self.result.dy_px:+.1f} px   {self.result.vertical_deg:+.2f}°",
            f"Yaw: {self.result.yaw_deg:+.2f}°   Pitch: {self.result.pitch_deg:+.2f}°",
            f"Separation: {self.result.total_deg:.2f}°",
        ]
        painter.setPen(QPen(QColor(225, 225, 225), 1))
        for index, line in enumerate(metrics):
            painter.drawText(18, height - 110 + index * 20, line)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Sky-Blue Balloon Tracking — Engineering View")
        self.resize(1500, 820)
        self.worker: CameraWorker | None = None
        self.offset_calculator = OffsetCalculator(DEFAULT_CONFIG)
        self.last_center = None
        self.frame_size = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QWidget(); self.setCentralWidget(root)
        layout = QVBoxLayout(root); layout.setContentsMargins(10, 10, 10, 10)
        controls = QHBoxLayout(); layout.addLayout(controls)
        controls.addWidget(QLabel("Camera index:"))
        self.camera_index = QSpinBox(); self.camera_index.setRange(0, 16); self.camera_index.setValue(DEFAULT_CONFIG.camera_index); controls.addWidget(self.camera_index)
        controls.addWidget(QLabel("Resolution:"))
        self.resolution = QComboBox(); self.resolution.addItems(["1280 × 720", "1920 × 1080", "640 × 480"]); controls.addWidget(self.resolution)
        self.start_button = QPushButton("Start tracking"); self.start_button.clicked.connect(self.start_tracking); controls.addWidget(self.start_button)
        self.stop_button = QPushButton("Stop tracking"); self.stop_button.clicked.connect(self.stop_tracking); self.stop_button.setEnabled(False); controls.addWidget(self.stop_button)
        reset = QPushButton("Reset tracking"); reset.clicked.connect(self.reset_tracking); controls.addWidget(reset)
        controls.addStretch()
        self.status_label = QLabel("STATUS: STOPPED"); controls.addWidget(self.status_label)

        splitter = QSplitter(Qt.Horizontal); layout.addWidget(splitter, 1)
        left = QFrame(); left_layout = QVBoxLayout(left); left_layout.setContentsMargins(0, 0, 0, 0)
        self.camera_view = QLabel("Camera stopped"); self.camera_view.setAlignment(Qt.AlignCenter); self.camera_view.setMinimumSize(600, 400); self.camera_view.setStyleSheet("background:#101820;color:#d5e8ff;font-size:18px;")
        self.camera_info = QLabel("Tracking status: STOPPED   |   FPS: 0.0")
        self.camera_info.setStyleSheet("padding:7px;background:#17232d;color:#e7f1f8;")
        left_layout.addWidget(self.camera_view, 1); left_layout.addWidget(self.camera_info)
        self.offset_panel = OffsetPanel()
        splitter.addWidget(left); splitter.addWidget(self.offset_panel); splitter.setSizes([850, 650])

    def start_tracking(self) -> None:
        self.stop_tracking()
        config = with_camera_index(self.camera_index.value())
        selected = self.resolution.currentText().replace(" ", "").split("×")
        config = config.__class__(**{**config.__dict__, "width": int(selected[0]), "height": int(selected[1])})
        self.offset_calculator = OffsetCalculator(config)
        self.worker = CameraWorker(config)
        self.worker.frame_ready.connect(self._render_frame)
        self.worker.status_changed.connect(self._set_status)
        self.worker.camera_error.connect(self._camera_error)
        self.worker.start(); self.start_button.setEnabled(False); self.stop_button.setEnabled(True)

    def stop_tracking(self) -> None:
        if self.worker is not None:
            self.worker.stop(); self.worker = None
        self.reset_tracking()
        self.offset_panel.set_result(OffsetResult(False), "STOPPED")
        self.camera_view.setText("Camera stopped")
        self.camera_info.setText("Tracking stopped")
        self._set_status("STOPPED")
        self.start_button.setEnabled(True); self.stop_button.setEnabled(False)

    def reset_tracking(self) -> None:
        self.last_center = None
        self.frame_size = None
        self.camera_view.setText("Waiting for camera frames")
        self.camera_info.setText("Searching")
        self.offset_panel.set_result(OffsetResult(False), "SEARCHING")

    def _set_status(self, message: str) -> None:
        self.status_label.setText(f"STATUS: {message}")

    def _camera_error(self, message: str) -> None:
        self.stop_tracking()
        self._set_status(message); self.camera_view.setText(message)

    def _render_frame(self, frame: np.ndarray, tracking: TrackingResult, fps: float) -> None:
        if self.sender() is not None and self.sender() is not self.worker:
            return
        if frame.shape[:2] != self.frame_size:
            self.last_center = None
            self.frame_size = frame.shape[:2]
        offset = self.offset_calculator.calculate(frame.shape, tracking)
        if offset.valid:
            self.last_center = tracking.center
        holding = not offset.valid and self.last_center is not None
        if holding:
            offset = self.offset_panel.result
        annotated = frame.copy(); h, w = annotated.shape[:2]; cx, cy = w // 2, h // 2
        cv2.drawMarker(annotated, (cx, cy), (255, 220, 0), cv2.MARKER_CROSS, 28, 2)
        if self.last_center is not None:
            x, y = map(int, self.last_center)
            cv2.drawMarker(annotated, (x, y), (12, 12, 12), cv2.MARKER_CROSS, 16, 4, cv2.LINE_AA)
            color = (255, 200, 133) if tracking.detected else (155, 144, 130)
            cv2.drawMarker(annotated, (x, y), color, cv2.MARKER_CROSS, 16, 2, cv2.LINE_AA)
        if tracking.detected:
            cv2.putText(annotated, f"dx={offset.dx_px:+.0f}px  dy={offset.dy_px:+.0f}px", (18, 34), cv2.FONT_HERSHEY_SIMPLEX, .7, (255, 255, 255), 2)
        status = "Balloon visible" if tracking.detected else "Looking for a sky-blue balloon"
        if holding:
            status = "Holding last seen position"
        self._set_status(status)
        caption = f"{status}  |  {fps:.0f} fps"
        (label_width, label_height), baseline = cv2.getTextSize(caption, cv2.FONT_HERSHEY_SIMPLEX, .7, 2)
        cv2.rectangle(annotated, (8, h - 20 - label_height), (28 + label_width, h - 8 + baseline), (12, 12, 12), -1)
        cv2.putText(annotated, caption, (18, h - 15), cv2.FONT_HERSHEY_SIMPLEX, .7, (255, 255, 255), 2, cv2.LINE_AA)
        rgb = cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB)
        image = QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888).copy()
        pixmap = self.camera_view.size()
        from PySide6.QtGui import QPixmap
        self.camera_view.setPixmap(QPixmap.fromImage(image).scaled(pixmap, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        vx, vy = tracking.velocity_px_s
        self.camera_info.setText(f"Tracking: {tracking.status} ({tracking.motion_source})   |   FPS: {fps:.1f}   |   dx: {offset.dx_px:+.1f}px   dy: {offset.dy_px:+.1f}px   |   yaw: {offset.yaw_deg:+.1f}°   pitch: {offset.pitch_deg:+.1f}°   |   v: {vx:+.0f}, {vy:+.0f}px/s")
        if holding:
            self.camera_info.setText(f"{status}   |   dx: {offset.dx_px:+.1f}px   dy: {offset.dy_px:+.1f}px")
        self.offset_panel.set_result(offset, "HOLDING LAST POSITION" if holding else tracking.status)

    def closeEvent(self, event) -> None:
        self.stop_tracking()
        event.accept()
