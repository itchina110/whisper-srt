import os
import sys
import tempfile
import subprocess
from dataclasses import dataclass
from typing import List, Optional
import shutil
import multiprocessing as mp

from PySide6.QtCore import Qt, QThread, Signal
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


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Offline Subtitle Generator")
        self.resize(720, 460)

        self.video_path = ""

        self.path_input = QLineEdit()
        self.path_input.setReadOnly(True)
        self.browse_btn = QPushButton("Select Video")
        self.browse_btn.clicked.connect(self.select_video)

        self.model_box = QComboBox()
        self.model_box.addItems(["tiny", "base", "small", "medium"])
        self.device_box = QComboBox()
        self.device_box.addItems(["cpu", "cuda"])

        self.output_input = QLineEdit()
        self.output_btn = QPushButton("Save SRT As")
        self.output_btn.clicked.connect(self.select_output)

        self.start_btn = QPushButton("Start")
        self.start_btn.clicked.connect(self.start_transcribe)
        self.start_btn.setEnabled(False)

        self.progress = QProgressBar()
        self.progress.setValue(0)

        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)

        top = QHBoxLayout()
        top.addWidget(self.path_input)
        top.addWidget(self.browse_btn)

        mid = QHBoxLayout()
        mid.addWidget(QLabel("Model"))
        mid.addWidget(self.model_box)
        mid.addWidget(QLabel("Device"))
        mid.addWidget(self.device_box)

        out = QHBoxLayout()
        out.addWidget(self.output_input)
        out.addWidget(self.output_btn)

        layout = QVBoxLayout()
        layout.addLayout(top)
        layout.addLayout(mid)
        layout.addLayout(out)
        layout.addWidget(self.start_btn)
        layout.addWidget(self.progress)
        layout.addWidget(self.log_view)

        self.setLayout(layout)
        self.worker: Optional[TranscribeWorker] = None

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
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
