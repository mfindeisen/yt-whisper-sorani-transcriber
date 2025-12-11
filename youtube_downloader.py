import os
import yt_dlp
import tempfile
from pathlib import Path


def download_audio(youtube_url: str, output_dir: str = "downloads") -> tuple:
    """
    Downloads the audio track of a YouTube video and extracts video info.
    
    Args:
        youtube_url: The YouTube URL
        output_dir: Directory for temporary files
        
    Returns:
        Tuple of (audio_file_path, video_title)
    """
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
    # Create temporary file
    temp_file = tempfile.NamedTemporaryFile(
        dir=output_dir,
        suffix='.wav',
        delete=False
    )
    temp_file.close()
    output_path = temp_file.name
    
    # yt-dlp options - convert directly to WAV with 16kHz mono for Whisper
    base_path = output_path.replace('.wav', '')
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': base_path + '.%(ext)s',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'wav',
            'preferredquality': '192',
        }],
        'quiet': True,
        'no_warnings': True,
    }
    
    video_title = None
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            # Extract video info first
            info = ydl.extract_info(youtube_url, download=False)
            video_title = info.get('title', 'Unknown Video')
            # Now download
            ydl.download([youtube_url])
        
        # Search for the created file (can have different formats)
        wav_path = None
        possible_paths = [
            base_path + '.wav',
            base_path + '.m4a',
            base_path + '.webm',
            base_path + '.mp3',
            base_path + '.opus',
        ]
        
        # Find the actually created file
        downloaded_file = None
        for path in possible_paths:
            if os.path.exists(path):
                downloaded_file = path
                break
        
        if not downloaded_file:
            raise FileNotFoundError(f"Audio file could not be created")
        
        # Convert to WAV 16kHz mono if necessary
        final_wav_path = base_path + '.wav'
        if downloaded_file != final_wav_path:
            import subprocess
            result = subprocess.run([
                'ffmpeg', '-i', downloaded_file,
                '-acodec', 'pcm_s16le',
                '-ar', '16000',  # 16kHz for Whisper
                '-ac', '1',      # Mono
                final_wav_path,
                '-y'
            ], capture_output=True, text=True)
            
            if result.returncode != 0:
                raise Exception(f"FFmpeg conversion failed: {result.stderr}")
            
            # Delete original file
            try:
                os.remove(downloaded_file)
            except:
                pass
        
        if not os.path.exists(final_wav_path):
            raise FileNotFoundError(f"WAV file could not be created: {final_wav_path}")
        
        return final_wav_path, video_title
        
    except Exception as e:
        # Clean up on error
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
            except:
                pass
        raise Exception(f"Error during download: {str(e)}")


def extract_video_id(youtube_url: str) -> str:
    """
    Extracts the video ID from a YouTube URL.
    
    Args:
        youtube_url: The YouTube URL
        
    Returns:
        The video ID
    """
    import re
    
    patterns = [
        r'(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([^&\n?#]+)',
        r'youtube\.com\/watch\?.*v=([^&\n?#]+)',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, youtube_url)
        if match:
            return match.group(1)
    
    raise ValueError("Invalid YouTube URL")

