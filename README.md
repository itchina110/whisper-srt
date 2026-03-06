# WhisperSRT

WhisperSRT is an offline desktop tool for turning local video audio into `SRT` subtitles. It is built for macOS first and supports Chinese, English, and mixed Chinese-English speech.

WhisperSRT 是一个离线桌面字幕工具，可以把本地视频中的音频转换成 `SRT` 字幕。项目优先面向 macOS，支持中文、英文和中英混合语音。

## Highlights | 功能特点

- Offline subtitle generation from local video files
- Generate standard `SRT` subtitle files with timestamps
- Desktop GUI built with `PySide6`
- Supports Chinese, English, and mixed Chinese-English audio
- Uses `faster-whisper` for local speech recognition
- Can be packaged as a standalone macOS app

- 离线处理本地视频并生成字幕
- 输出标准 `SRT` 时间轴字幕文件
- 使用 `PySide6` 构建桌面 GUI
- 支持中文、英文和中英混合语音
- 基于 `faster-whisper` 进行本地识别
- 可以打包成独立的 macOS App

## Tech Stack | 技术栈

- `PySide6` for the desktop GUI
- `ffmpeg` for audio extraction
- `faster-whisper` for transcription
- `PyInstaller` for macOS packaging

- `PySide6`：桌面图形界面
- `ffmpeg`：视频音频提取
- `faster-whisper`：本地语音识别
- `PyInstaller`：macOS App 打包

## Requirements | 环境要求

- macOS
- Python `3.11` or `3.12`
- `ffmpeg` installed and available on the system

- macOS 系统
- Python `3.11` 或 `3.12`
- 本机已安装 `ffmpeg`，并且命令可直接调用

Install `ffmpeg` with Homebrew:

使用 Homebrew 安装 `ffmpeg`：

```bash
brew install ffmpeg
```

## Quick Start | 快速开始

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

## Usage | 使用方法

1. Open the app.
2. Click `Select Video` and choose a local video file.
3. Choose a model size.
4. Choose `cpu` or `cuda` as the device.
5. Click `Start` to generate subtitles.
6. The generated subtitle file will be saved as an `SRT` file.

1. 打开应用。
2. 点击 `Select Video` 选择本地视频文件。
3. 选择模型大小。
4. 选择运行设备，`cpu` 或 `cuda`。
5. 点击 `Start` 开始生成字幕。
6. 结果会保存为 `SRT` 文件。

## Build macOS App | 打包 macOS App

```bash
PY_BIN=python3.11 ./build_mac.sh
```

The packaged app will be generated at:

打包产物位置：

```bash
dist/WhisperSRT.app
```

## Notes | 注意事项

- `Python 3.13` is not recommended because the `av` dependency may fail to build.
- The packaged app still depends on a local `ffmpeg` installation.
- On first run, the speech model may be downloaded and cached locally.
- Fully air-gapped use requires preparing the model cache in advance.

- 不建议使用 `Python 3.13`，因为 `av` 依赖可能无法成功编译。
- 打包后的 App 仍然依赖本机安装的 `ffmpeg`。
- 首次运行时，语音模型可能会自动下载并缓存到本地。
- 如果需要完全离线使用，需要提前准备模型缓存。

## Project Files | 项目文件

- `app.py`: main GUI and transcription workflow
- `build_mac.sh`: macOS packaging script
- `WhisperSRT.spec`: PyInstaller spec file
- `requirements.txt`: Python dependencies

- `app.py`：主界面和转写流程
- `build_mac.sh`：macOS 打包脚本
- `WhisperSRT.spec`：PyInstaller 配置文件
- `requirements.txt`：Python 依赖列表

## License | 开源协议

This project is released under the `MIT` License. See `LICENSE`.

本项目采用 `MIT` License，详见 `LICENSE`。
