# Offline Subtitle Generator

离线 GUI 视频字幕识别工具。选择本地视频，提取音频并生成 `SRT` 字幕，适合中文、英文和中英混合内容。

## 功能
- GUI 选择视频与输出路径
- 离线语音识别（faster-whisper）
- 自动生成 SRT
- 支持 macOS 打包为独立 App

## 依赖
- Python 3.11/3.12 推荐
- ffmpeg 已安装且在 PATH 中

## 安装
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 运行
```bash
python app.py
```

## 打包为 macOS App
需要联网安装 `pyinstaller` 后再打包。
```bash
./build_mac.sh
```
产物在 `dist/OfflineSubtitleGenerator.app`。

> 提示：`faster-whisper` 依赖的 `av` 在 Python 3.13 上可能没有预编译轮子，建议使用 Python 3.11/3.12。
> 若已安装 `python3.11`，脚本会自动优先使用它；也可手动指定：
> `PY_BIN=python3.11 ./build_mac.sh`

> 注意：打包后仍依赖系统安装的 `ffmpeg`（请确保在 PATH 中）。

## 使用说明
1. 点击 `Select Video` 选择视频
2. 选择模型大小（越大越准但越慢）
3. 选择设备（有 CUDA 就选 `cuda`，否则选 `cpu`）
4. 点击 `Start` 开始生成字幕

## 备注
- 首次运行会自动下载模型文件（从官方镜像），之后会缓存到本地。
- 纯离线环境下可手动下载模型并放到缓存目录。

## 技术栈
- `PySide6`：桌面 GUI
- `ffmpeg`：音频抽取
- `faster-whisper`：本地语音识别
- `PyInstaller`：macOS App 打包

## 开源协议
本项目使用 `MIT` License，见 `LICENSE`。
