import os
import sys
import tempfile
import subprocess
from dataclasses import dataclass
from typing import List, Optional
import shutil
import multiprocessing as mp

from PySide6.QtCore import (
    Qt,
    QThread,
    Signal,
    QPropertyAnimation,
    QEasingCurve,
    QParallelAnimationGroup,
)
from PySide6.QtGui import QIcon, QImage, QPainter, QPalette, QColor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QComboBox,
    QProgressBar,
    QTextEdit,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
    QFrame,
    QSizePolicy,
    QCheckBox,
    QListView,
)

from faster_whisper import WhisperModel


@dataclass
class Segment:
    start: float
    end: float
    text: str


def seconds_to_srt_time(t: float) -> str:
    hours = int(t // 3600)
    minutes = int((t % 3600) // 60)
    seconds = int(t % 60)
    millis = int((t - int(t)) * 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def write_srt(segments: List[Segment], output_path: str) -> None:
    with open(output_path, "w", encoding="utf-8") as f:
        for idx, seg in enumerate(segments, 1):
            f.write(f"{idx}\n")
            f.write(f"{seconds_to_srt_time(seg.start)} --> {seconds_to_srt_time(seg.end)}\n")
            f.write(seg.text.strip() + "\n\n")


def resolve_ffmpeg_path() -> str:
    # Prefer PATH, then common Homebrew locations on macOS.
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    for candidate in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if os.path.exists(candidate):
            return candidate
    return "ffmpeg"


def extract_audio(input_path: str, output_wav: str) -> None:
    cmd = [
        resolve_ffmpeg_path(),
        "-y",
        "-i",
        input_path,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "wav",
        output_wav,
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + result.stderr.strip())


class TranscribeWorker(QThread):
    progress = Signal(int)
    log = Signal(str)
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, video_path: str, output_path: str, model_size: str, device: str, parent=None):
        super().__init__(parent)
        self.video_path = video_path
        self.output_path = output_path
        self.model_size = model_size
        self.device = device

    def run(self) -> None:
        try:
            self.log.emit("Extracting audio with ffmpeg...")
            with tempfile.TemporaryDirectory() as tmp:
                wav_path = os.path.join(tmp, "audio.wav")
                extract_audio(self.video_path, wav_path)

                self.log.emit("Loading model...")
                model = WhisperModel(self.model_size, device=self.device, compute_type="int8")

                self.log.emit("Transcribing...")
                segments_out = []
                segments, info = model.transcribe(
                    wav_path,
                    language=None,
                    beam_size=5,
                    vad_filter=True,
                )

                segments_list = list(segments)
                total = len(segments_list)
                if total == 0:
                    raise RuntimeError("No speech detected.")

                idx = 0
                for seg in segments_list:
                    idx += 1
                    segments_out.append(Segment(seg.start, seg.end, seg.text))
                    self.progress.emit(int(idx / total * 100))

                write_srt(segments_out, self.output_path)

            self.progress.emit(100)
            self.finished.emit(self.output_path)
        except Exception as e:
            self.failed.emit(str(e))


class DropLineEdit(QLineEdit):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            if path:
                if hasattr(self.parent(), "on_video_dropped"):
                    self.parent().on_video_dropped(path)
        event.acceptProposedAction()


class MainWindow(QWidget):
    _keepalive_windows = []
    _keepalive_anims = []

    def __init__(self, is_light_theme: bool = False) -> None:
        super().__init__()
        self.setWindowTitle("WhisperSRT")
        self.resize(960, 620)
        self.setObjectName("Root")

        self.video_path = ""
        self.is_light_theme = is_light_theme

        assets_dir = os.path.join(os.path.dirname(__file__), "assets")
        icon_svg = os.path.join(assets_dir, "icon.svg")
        icon_png = os.path.join(assets_dir, "icon.png")
        if os.path.exists(icon_svg) and not os.path.exists(icon_png):
            self.render_svg_icon(icon_svg, icon_png)
        if os.path.exists(icon_png):
            icon = QIcon(icon_png)
            self.setWindowIcon(icon)
            app = QApplication.instance()
            if app:
                app.setWindowIcon(icon)

        self.worker: Optional[TranscribeWorker] = None
        self.build_ui(initial=True)

    def apply_theme(self) -> None:
        app = QApplication.instance()
        if not app:
            return
        app.setStyle("Fusion")

        if self.is_light_theme:
            palette = QPalette()
            palette.setColor(QPalette.Window, QColor("#f6f7fb"))
            palette.setColor(QPalette.WindowText, QColor("#1b2230"))
            palette.setColor(QPalette.Base, QColor("#ffffff"))
            palette.setColor(QPalette.AlternateBase, QColor("#f1f4fb"))
            palette.setColor(QPalette.ToolTipBase, QColor("#ffffff"))
            palette.setColor(QPalette.ToolTipText, QColor("#1b2230"))
            palette.setColor(QPalette.Text, QColor("#1b2230"))
            palette.setColor(QPalette.Button, QColor("#ffffff"))
            palette.setColor(QPalette.ButtonText, QColor("#1b2230"))
            palette.setColor(QPalette.BrightText, QColor("#2f6bff"))
            palette.setColor(QPalette.Highlight, QColor("#2f6bff"))
            palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
            app.setPalette(palette)
            self.setPalette(palette)
            style = """
                QWidget#Root {
                    background-color: #f6f7fb;
                }
                QWidget {
                    color: #1b2230;
                    font-size: 13px;
                    font-family: "Avenir Next", "SF Pro Text", "PingFang SC", sans-serif;
                }
                QLabel, QCheckBox {
                    background: transparent;
                }
                QLabel#Title {
                    font-size: 24px;
                    font-weight: 700;
                    color: #111827;
                }
                QLabel#Subtitle {
                    color: #58657a;
                }
            QLabel#Logo {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2f6bff, stop:1 #69a2ff);
                color: white;
                font-weight: 700;
                border-radius: 12px;
            }
                QFrame#Card {
                    background-color: #ffffff;
                    border: 1px solid #e2e6ef;
                    border-radius: 12px;
                }
                QLineEdit, QComboBox, QTextEdit {
                    background-color: #f9fafc;
                    border: 1px solid #d7dde8;
                    border-radius: 8px;
                    padding: 8px 10px;
                    selection-background-color: #2f6bff;
                }
                QLineEdit:focus, QComboBox:focus, QTextEdit:focus {
                    border: 1px solid #2f6bff;
                }
                QComboBox::drop-down {
                    border: 0px;
                    padding-right: 6px;
                }
                QPushButton {
                    background-color: #ffffff;
                    border: 1px solid #d3d9e6;
                    border-radius: 8px;
                    padding: 8px 12px;
                }
                QPushButton:hover {
                    background-color: #f1f4fb;
                }
                QPushButton:disabled {
                    background-color: #f4f6fb;
                    color: #9aa4b2;
                    border: 1px solid #e1e6f0;
                }
                QPushButton#Primary {
                    background-color: #2f6bff;
                    border: 1px solid #2f6bff;
                    color: white;
                    font-weight: 600;
                    padding: 10px 14px;
                }
                QPushButton#Primary:hover {
                    background-color: #3a75ff;
                }
                QProgressBar {
                    background-color: #f9fafc;
                    border: 1px solid #d7dde8;
                    border-radius: 8px;
                    text-align: center;
                }
                QProgressBar::chunk {
                    background-color: #2f6bff;
                    border-radius: 8px;
                }
                QCheckBox {
                    spacing: 6px;
                }
                QCheckBox::indicator {
                    width: 16px;
                    height: 16px;
                }
                QCheckBox::indicator:unchecked {
                    border: 1px solid #c6cedb;
                    background: #ffffff;
                    border-radius: 4px;
                }
                QCheckBox::indicator:checked {
                    border: 1px solid #2f6bff;
                    background-color: #2f6bff;
                    border-radius: 4px;
                }
                QComboBox QAbstractItemView {
                    background-color: #ffffff;
                    color: #1b2230;
                    border: 1px solid #d7dde8;
                    padding: 4px;
                    outline: 0px;
                    selection-background-color: #2f6bff;
                    selection-color: #ffffff;
                }
                QComboBox QAbstractItemView#ComboView::item:selected {
                    background-color: #2f6bff;
                    color: #ffffff;
                }
                QComboBox QAbstractItemView#ComboView::item:hover {
                    background-color: #e7efff;
                }
                QComboBox QAbstractItemView#ComboView::item:selected:hover {
                    background-color: #2f6bff;
                    color: #ffffff;
                }
                QComboBox QAbstractItemView::item {
                    padding: 6px 10px;
                    border-radius: 6px;
                }
                QComboBox QAbstractItemView#ComboView {
                    min-width: 180px;
                }
                """
        else:
            palette = QPalette()
            palette.setColor(QPalette.Window, QColor("#0e0f14"))
            palette.setColor(QPalette.WindowText, QColor("#e9edf2"))
            palette.setColor(QPalette.Base, QColor("#0f121b"))
            palette.setColor(QPalette.AlternateBase, QColor("#151823"))
            palette.setColor(QPalette.ToolTipBase, QColor("#151823"))
            palette.setColor(QPalette.ToolTipText, QColor("#e9edf2"))
            palette.setColor(QPalette.Text, QColor("#e9edf2"))
            palette.setColor(QPalette.Button, QColor("#1c2231"))
            palette.setColor(QPalette.ButtonText, QColor("#e9edf2"))
            palette.setColor(QPalette.BrightText, QColor("#4c7dff"))
            palette.setColor(QPalette.Highlight, QColor("#4c7dff"))
            palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
            app.setPalette(palette)
            self.setPalette(palette)
            style = """
            QWidget#Root {
                background-color: #0e0f14;
            }
            QWidget {
                color: #e9edf2;
                font-size: 13px;
                font-family: "Avenir Next", "SF Pro Text", "PingFang SC", sans-serif;
            }
            QLabel, QCheckBox {
                background: transparent;
            }
            QLabel#Title {
                font-size: 24px;
                font-weight: 700;
                color: #f4f7fb;
            }
            QLabel#Subtitle {
                color: #9aa7b7;
            }
            QLabel#Logo {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4c7dff, stop:1 #8aa6ff);
                color: white;
                font-weight: 700;
                border-radius: 12px;
            }
            QFrame#Card {
                background-color: #151823;
                border: 1px solid #1f2432;
                border-radius: 12px;
            }
            QLineEdit, QComboBox, QTextEdit {
                background-color: #0f121b;
                border: 1px solid #262c3d;
                border-radius: 8px;
                padding: 8px 10px;
                selection-background-color: #4c7dff;
            }
            QLineEdit:focus, QComboBox:focus, QTextEdit:focus {
                border: 1px solid #4c7dff;
            }
            QComboBox::drop-down {
                border: 0px;
                padding-right: 6px;
            }
            QPushButton {
                background-color: #1c2231;
                border: 1px solid #2a3245;
                border-radius: 8px;
                padding: 8px 12px;
            }
            QPushButton:hover {
                background-color: #242c3f;
            }
            QPushButton:disabled {
                background-color: #141927;
                color: #6d7788;
                border: 1px solid #1e2434;
            }
            QPushButton#Primary {
                background-color: #4c7dff;
                border: 1px solid #4c7dff;
                color: white;
                font-weight: 600;
                padding: 10px 14px;
            }
            QPushButton#Primary:hover {
                background-color: #5a88ff;
            }
            QProgressBar {
                background-color: #0f121b;
                border: 1px solid #262c3d;
                border-radius: 8px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #4c7dff;
                border-radius: 8px;
            }
            QCheckBox {
                spacing: 6px;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
            }
            QCheckBox::indicator:unchecked {
                border: 1px solid #2a3245;
                background: #0f121b;
                border-radius: 4px;
            }
            QCheckBox::indicator:checked {
                border: 1px solid #4c7dff;
                background-color: #4c7dff;
                border-radius: 4px;
            }
            QComboBox QAbstractItemView {
                background-color: #101521;
                color: #e9edf2;
                border: 1px solid #2a3245;
                padding: 4px;
                outline: 0px;
                selection-background-color: #4c7dff;
                selection-color: #ffffff;
            }
            QComboBox QAbstractItemView#ComboView::item:selected {
                background-color: #4c7dff;
                color: #ffffff;
            }
            QComboBox QAbstractItemView#ComboView::item:hover {
                background-color: #1a2133;
            }
            QComboBox QAbstractItemView#ComboView::item:selected:hover {
                background-color: #4c7dff;
                color: #ffffff;
            }
            QComboBox QAbstractItemView::item {
                padding: 6px 10px;
                border-radius: 6px;
            }
            QComboBox QAbstractItemView#ComboView {
                min-width: 180px;
            }
            """

        app.setStyleSheet("")
        self.setStyleSheet("")
        for w in self.findChildren(QWidget):
            w.setPalette(palette)
            w.setAutoFillBackground(True)
        app.setStyleSheet(style)
        self.setStyleSheet(style)

        for w in self.findChildren(QWidget):
            w.style().unpolish(w)
            w.style().polish(w)
            w.update()
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()
        app.processEvents()

    def make_header(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QHBoxLayout()
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        logo = QLabel("WS")
        logo.setObjectName("Logo")
        logo.setAlignment(Qt.AlignCenter)
        logo.setFixedSize(48, 48)

        title = QLabel("WhisperSRT")
        title.setObjectName("Title")
        subtitle = QLabel("Offline video-to-subtitle generator for Chinese and English.")
        subtitle.setObjectName("Subtitle")

        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(6)
        brand_text.addWidget(title)
        brand_text.addWidget(subtitle)
        brand_text.setAlignment(Qt.AlignVCenter)

        left = QHBoxLayout()
        left.setSpacing(12)
        left.addWidget(logo)
        left.addLayout(brand_text)
        left.addStretch(1)

        self.theme_toggle = QCheckBox("Light mode")
        self.theme_toggle.setChecked(self.is_light_theme)
        self.theme_toggle.toggled.connect(self.toggle_theme)
        layout.addLayout(left, 1)
        layout.addWidget(self.theme_toggle, alignment=Qt.AlignRight | Qt.AlignTop)

        frame.setLayout(layout)
        return frame

    def make_source_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        label = QLabel("Video Source")
        hint = QLabel("Tip: drag and drop a video file into the field below.")
        hint.setObjectName("Subtitle")
        row = QHBoxLayout()
        row.addWidget(self.path_input)
        row.addWidget(self.browse_btn)

        layout.addWidget(label)
        layout.addWidget(hint)
        layout.addLayout(row)
        frame.setLayout(layout)
        return frame

    def make_options_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        label = QLabel("Transcription Options")
        row = QHBoxLayout()

        model_col = QVBoxLayout()
        model_col.setSpacing(6)
        model_col.addWidget(QLabel("Model Size"))
        self.model_box.setView(self.create_combo_view())
        self.model_box.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        model_col.addWidget(self.model_box)

        device_col = QVBoxLayout()
        device_col.setSpacing(6)
        device_col.addWidget(QLabel("Device"))
        self.device_box.setView(self.create_combo_view())
        self.device_box.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        device_col.addWidget(self.device_box)

        row.addLayout(model_col)
        row.addLayout(device_col)
        row.addStretch(1)

        layout.addWidget(label)
        layout.addLayout(row)
        frame.setLayout(layout)
        return frame

    def make_output_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        label = QLabel("Subtitle Output")
        row = QHBoxLayout()
        row.addWidget(self.output_input)
        row.addWidget(self.output_btn)

        layout.addWidget(label)
        layout.addLayout(row)
        frame.setLayout(layout)
        return frame

    def make_action_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QHBoxLayout()
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)

        self.start_btn.setObjectName("Primary")
        self.start_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        layout.addWidget(self.start_btn)
        layout.addWidget(self.progress, 1)
        frame.setLayout(layout)
        return frame

    def make_log_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        label = QLabel("Activity Log")
        self.log_view.setMinimumHeight(140)
        layout.addWidget(label)
        layout.addWidget(self.log_view)
        frame.setLayout(layout)
        return frame

    def toggle_theme(self, checked) -> None:
        # Switching themes via QSS on macOS can be sticky; rebuilding the window
        # is the most reliable approach and keeps UX simple.
        if self.worker is not None and self.worker.isRunning():
            self.log("Theme switching is disabled while transcribing.")
            self.theme_toggle.blockSignals(True)
            self.theme_toggle.setChecked(self.is_light_theme)
            self.theme_toggle.blockSignals(False)
            return

        # Use the widget state (and coerce to bool) to avoid enum/int quirks.
        next_is_light = bool(checked) if checked is not None else self.theme_toggle.isChecked()
        if next_is_light == self.is_light_theme:
            return

        state_snapshot = self.capture_state()
        new_window = MainWindow(is_light_theme=next_is_light)
        new_window.restore_state(state_snapshot)
        # Keep position/size stable so the switch doesn't feel jumpy.
        new_window.setGeometry(self.geometry())
        new_window.setWindowOpacity(0.0)
        new_window.show()
        new_window.raise_()
        new_window.activateWindow()

        fade_in = QPropertyAnimation(new_window, b"windowOpacity")
        fade_in.setDuration(180)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.InOutQuad)

        fade_out = QPropertyAnimation(self, b"windowOpacity")
        fade_out.setDuration(180)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)
        fade_out.setEasingCurve(QEasingCurve.InOutQuad)

        group = QParallelAnimationGroup(self)
        group.addAnimation(fade_in)
        group.addAnimation(fade_out)

        MainWindow._keepalive_windows.append(new_window)
        MainWindow._keepalive_windows.append(self)
        MainWindow._keepalive_anims.append(group)

        def _finish():
            try:
                self.close()
            finally:
                # Best-effort cleanup of keepalive lists.
                MainWindow._keepalive_anims[:] = [a for a in MainWindow._keepalive_anims if a is not group]
                MainWindow._keepalive_windows[:] = [w for w in MainWindow._keepalive_windows if w is not self]

        group.finished.connect(_finish)
        group.start()

    def on_video_dropped(self, path: str) -> None:
        self.video_path = path
        self.path_input.setText(path)
        self.ensure_output_path()
        self.start_btn.setEnabled(True)

    def create_combo_view(self):
        view = QListView()
        view.setObjectName("ComboView")
        view.setUniformItemSizes(True)
        view.setSpacing(4)
        view.setMouseTracking(True)
        return view

    def render_svg_icon(self, svg_path: str, png_path: str) -> None:
        renderer = QSvgRenderer(svg_path)
        if not renderer.isValid():
            return
        image = QImage(1024, 1024, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        image.save(png_path)

    def build_ui(self, initial: bool = False) -> None:
        state = {}
        if not initial and hasattr(self, "path_input"):
            state = {
                "video_path": self.video_path,
                "output_path": self.output_input.text(),
                "model_index": self.model_box.currentIndex(),
                "device_index": self.device_box.currentIndex(),
                "log_text": self.log_view.toPlainText(),
                "progress": self.progress.value(),
                "start_enabled": self.start_btn.isEnabled(),
            }

        old_layout = self.layout()

        if old_layout is not None:
            old_layout.setEnabled(False)
            old_layout.setContentsMargins(0, 0, 0, 0)
            old_layout.setSpacing(0)
            old_layout.invalidate()

        if self.layout() is not None:
            layout = self.layout()
            while layout.count():
                item = layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
            layout.deleteLater()

        self.path_input = DropLineEdit(self)
        self.path_input.setReadOnly(True)
        self.path_input.setPlaceholderText("Choose a video file to transcribe")
        self.browse_btn = QPushButton("Select Video")
        self.browse_btn.clicked.connect(self.select_video)

        self.model_box = QComboBox()
        self.model_box.setMinimumWidth(180)
        self.model_box.addItems(["tiny", "base", "small", "medium"])
        self.device_box = QComboBox()
        self.device_box.addItems(["cpu", "cuda"])

        self.output_input = QLineEdit()
        self.output_input.setPlaceholderText("SRT output path")
        self.output_btn = QPushButton("Save SRT As")
        self.output_btn.clicked.connect(self.select_output)

        self.start_btn = QPushButton("Start Transcription")
        self.start_btn.clicked.connect(self.start_transcribe)
        self.start_btn.setEnabled(False)

        self.progress = QProgressBar()
        self.progress.setValue(0)

        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)

        self.apply_theme()

        header = self.make_header()
        source_card = self.make_source_card()
        options_card = self.make_options_card()
        output_card = self.make_output_card()
        action_card = self.make_action_card()
        log_card = self.make_log_card()

        layout = QVBoxLayout()
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(14)
        layout.addWidget(header)
        layout.addWidget(source_card)
        layout.addWidget(options_card)
        layout.addWidget(output_card)
        layout.addWidget(action_card)
        layout.addWidget(log_card)
        self.setLayout(layout)
        self.layout().activate()
        self.update()
        self.repaint()
        QApplication.processEvents()

        if state:
            self.video_path = state.get("video_path", "")
            if self.video_path:
                self.path_input.setText(self.video_path)
            self.output_input.setText(state.get("output_path", ""))
            self.model_box.setCurrentIndex(state.get("model_index", 0))
            self.device_box.setCurrentIndex(state.get("device_index", 0))
            self.log_view.setPlainText(state.get("log_text", ""))
            self.progress.setValue(state.get("progress", 0))
            self.start_btn.setEnabled(state.get("start_enabled", False))

    def capture_state(self) -> dict:
        return {
            "video_path": self.video_path,
            "output_path": self.output_input.text(),
            "model_index": self.model_box.currentIndex(),
            "device_index": self.device_box.currentIndex(),
            "log_text": self.log_view.toPlainText(),
            "progress": self.progress.value(),
            "start_enabled": self.start_btn.isEnabled(),
        }

    def restore_state(self, state: dict) -> None:
        self.video_path = state.get("video_path", "")
        if self.video_path:
            self.path_input.setText(self.video_path)
        self.output_input.setText(state.get("output_path", ""))
        self.model_box.setCurrentIndex(state.get("model_index", 0))
        self.device_box.setCurrentIndex(state.get("device_index", 0))
        self.log_view.setPlainText(state.get("log_text", ""))
        self.progress.setValue(state.get("progress", 0))
        self.start_btn.setEnabled(state.get("start_enabled", False))

    def select_video(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Video", "", "Video Files (*.mp4 *.mkv *.mov *.avi)")
        if path:
            self.video_path = path
            self.path_input.setText(path)
            self.ensure_output_path()
            self.start_btn.setEnabled(True)

    def select_output(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save SRT", "", "SRT Files (*.srt)")
        if path:
            if not path.lower().endswith(".srt"):
                path += ".srt"
            self.output_input.setText(path)

    def ensure_output_path(self) -> None:
        if not self.video_path:
            return
        base = os.path.splitext(os.path.basename(self.video_path))[0]
        default_path = os.path.join(os.path.dirname(self.video_path), base + ".srt")
        self.output_input.setText(default_path)

    def start_transcribe(self) -> None:
        if not self.video_path:
            return
        output_path = self.output_input.text().strip()
        if not output_path:
            self.log("Please select output path.")
            return

        self.start_btn.setEnabled(False)
        self.progress.setValue(0)
        self.log_view.clear()

        model_size = self.model_box.currentText()
        device = self.device_box.currentText()

        self.worker = TranscribeWorker(self.video_path, output_path, model_size, device)
        self.worker.progress.connect(self.progress.setValue)
        self.worker.log.connect(self.log)
        self.worker.finished.connect(self.on_finished)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

    def log(self, msg: str) -> None:
        self.log_view.append(msg)

    def on_finished(self, output_path: str) -> None:
        self.log(f"Done: {output_path}")
        self.start_btn.setEnabled(True)

    def on_failed(self, err: str) -> None:
        self.log(f"Error: {err}")
        self.start_btn.setEnabled(True)


def main() -> None:
    mp.freeze_support()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
