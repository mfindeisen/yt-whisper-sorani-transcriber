# YouTube Whisper Sorani/Central Kurdish (ckb) Transcription

A Flask web application that downloads YouTube videos, transcribes the audio track with Whisper (Sorani/Central Kurdish, ckb), and displays the text with clickable timestamps.

![Screenshot](Screenshot.png)

## Features

- Enter YouTube video URL
- Automatic audio track download
- Transcription with Whisper Sorani/Central Kurdish (ckb) model (roshna-omer/whisper-small-Kurdish-Sorani)
- Display transcription with clickable timestamps
- Embedded YouTube video for synchronized viewing

## Requirements

- Python 3.8-3.12 (Python 3.13 is not yet fully supported by tokenizers)
- CUDA-capable GPU (optional, for faster processing)
- ffmpeg (for audio conversion)

## Installation

1. Install dependencies:
```bash
pip install -r requirements.txt
```
This will automatically install PyTorch with CUDA 11.8 support (compatible with GTX 1070 Ti) via the extra index URL. If you have a different GPU or CUDA version, you may need to adjust the CUDA version in `requirements.txt` accordingly.

3. Install ffmpeg (if not already installed):
```bash
# Ubuntu/Debian
sudo apt-get install ffmpeg

# Arch Linux
sudo pacman -S ffmpeg
```

## Usage

1. Start the server:
```bash
python app.py
```

2. Open browser: http://localhost:5000

3. Enter YouTube URL and click "Transcribe"

## GPU Support

The project automatically uses CUDA if available. For NVIDIA GeForce GTX 1070 Ti, PyTorch with CUDA support is required.

## Technology Stack

- Flask (Web Framework)
- Bootstrap 5 (UI Framework)
- transformers (Whisper Model)
- yt-dlp (YouTube Download)
- torch (GPU Support with CUDA 11.8)
