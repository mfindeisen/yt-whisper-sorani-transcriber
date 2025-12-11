from flask import Flask, render_template, request, jsonify, Response, stream_with_context
import os
import json
import traceback
import threading
import queue
import time
from datetime import datetime
from pathlib import Path
from youtube_downloader import download_audio, extract_video_id
from whisper_transcriber import get_transcriber


def format_time(seconds):
    """Format seconds into HH:MM:SS or MM:SS format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    else:
        return f"{minutes:02d}:{secs:02d}"


app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max request size

TRANSCRIPTIONS_DIR = "transcriptions"

# Store for active transcription jobs
active_jobs = {}


@app.route('/')
def index():
    """Homepage."""
    return render_template('index.html')


def log_message(job_id, message, progress=None):
    """Send log message to job queue."""
    if job_id in active_jobs:
        try:
            active_jobs[job_id]['queue'].put({
                'type': 'log',
                'message': message,
                'progress': progress
            })
        except Exception:
            # Queue might be closed or job removed
            pass


def process_transcription(job_id, youtube_url, test_mode=False):
    """Process transcription in background thread.
    
    Args:
        job_id: Unique job identifier
        youtube_url: YouTube video URL to transcribe
        test_mode: If True, only transcribe first 5 minutes
    """
    start_time = time.time()
    try:
        if test_mode:
            log_message(job_id, f"Starting transcription (TEST MODE - first 1 minute only) for: {youtube_url}", 0)
        else:
            log_message(job_id, f"Starting transcription for: {youtube_url}", 0)
        
        # Validate and extract video ID
        try:
            video_id = extract_video_id(youtube_url)
            log_message(job_id, f"Extracted video ID: {video_id}", 5)
        except ValueError as e:
            if job_id in active_jobs:
                active_jobs[job_id]['result'] = {'error': f'Invalid YouTube URL: {str(e)}'}
                active_jobs[job_id]['queue'].put({'type': 'error', 'message': str(e)})
            return
        
        # Download audio
        try:
            log_message(job_id, "Downloading audio track...", 10)
            audio_path, video_title = download_audio(youtube_url)
            log_message(job_id, f"Audio downloaded: {audio_path}", 30)
            log_message(job_id, f"Video title: {video_title}", 32)
        except Exception as e:
            if job_id in active_jobs:
                active_jobs[job_id]['result'] = {'error': f'Download error: {str(e)}'}
                active_jobs[job_id]['queue'].put({'type': 'error', 'message': str(e)})
            return
        
        # Transcribe
        try:
            log_message(job_id, "Loading Whisper model...", 40)
            log_message(job_id, f"Model: roshna-omer/whisper-small-Kurdish-Sorani", 42)
            transcriber = get_transcriber()
            device_info = f"Device: {transcriber.device}"
            if transcriber.device == "cuda":
                try:
                    import torch
                    device_info += f" (GPU: {torch.cuda.get_device_name(0)})"
                except:
                    pass
            log_message(job_id, f"Model loaded successfully. {device_info}", 45)
            log_message(job_id, "Starting audio transcription...", 50)
            
            # Progress callback for chunk updates with timing
            def progress_callback(chunk_num, total_chunks, progress_percent):
                elapsed_time = time.time() - start_time
                if progress_percent > 50:  # Only estimate after we have some progress
                    estimated_total = elapsed_time / (progress_percent / 100)
                    estimated_remaining = estimated_total - elapsed_time
                    elapsed_str = format_time(elapsed_time)
                    remaining_str = format_time(estimated_remaining)
                    log_message(job_id, f"Processing chunk {chunk_num}/{total_chunks} ({progress_percent}%) - Elapsed: {elapsed_str}, Remaining: ~{remaining_str}", progress_percent)
                else:
                    elapsed_str = format_time(elapsed_time)
                    log_message(job_id, f"Processing chunk {chunk_num}/{total_chunks} ({progress_percent}%) - Elapsed: {elapsed_str}", progress_percent)
            
            segments = transcriber.transcribe(audio_path, return_timestamps=True, progress_callback=progress_callback, max_duration=60 if test_mode else None)
            log_message(job_id, f"Transcription completed: {len(segments)} segments generated", 90)
        except Exception as e:
            # Clean up audio file even on transcription error
            if os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except:
                    pass
            if job_id in active_jobs:
                active_jobs[job_id]['result'] = {'error': f'Transcription error: {str(e)}'}
                active_jobs[job_id]['queue'].put({'type': 'error', 'message': str(e)})
            return
        
        # Clean up temporary audio file
        try:
            if os.path.exists(audio_path):
                os.remove(audio_path)
            log_message(job_id, "Cleaned up temporary files", 95)
        except Exception as e:
            log_message(job_id, f"Warning: Could not delete audio file: {e}", 95)
        
        # Save transcription
        try:
            save_transcription(video_id, youtube_url, segments, video_title)
            log_message(job_id, "Transcription saved", 98)
        except Exception as e:
            log_message(job_id, f"Warning: Could not save transcription: {e}", 98)
        
        log_message(job_id, "Process completed successfully", 100)
        # Check if job still exists before accessing it
        if job_id in active_jobs:
            active_jobs[job_id]['result'] = {
                'success': True,
                'video_id': video_id,
                'video_title': video_title,
                'segments': segments
            }
            active_jobs[job_id]['queue'].put({'type': 'complete'})
        else:
            print(f"Warning: Job {job_id} was removed before completion")
        
    except Exception as e:
        error_msg = str(e)
        traceback.print_exc()
        # Check if job still exists before accessing it
        if job_id in active_jobs:
            active_jobs[job_id]['result'] = {'error': f'Unexpected error: {error_msg}'}
            active_jobs[job_id]['queue'].put({'type': 'error', 'message': error_msg})
        else:
            print(f"Warning: Job {job_id} was removed before error handling")


@app.route('/transcribe', methods=['POST'])
def transcribe():
    """Starts transcription and returns job ID."""
    try:
        data = request.get_json()
        youtube_url = data.get('url', '').strip()
        test_mode = data.get('test_mode', False)  # Test mode: only first 1 minute
        
        if not youtube_url:
            return jsonify({'error': 'No URL provided'}), 400
        
        # Clean up old jobs (older than 1 hour) before creating new one
        current_time = time.time()
        jobs_to_remove = []
        for jid, job_data in active_jobs.items():
            # Remove jobs older than 1 hour
            if 'created_at' in job_data:
                if current_time - job_data['created_at'] > 3600:
                    jobs_to_remove.append(jid)
        for jid in jobs_to_remove:
            del active_jobs[jid]
        
        # Create job
        job_id = f"job_{int(time.time() * 1000)}"
        active_jobs[job_id] = {
            'queue': queue.Queue(),
            'result': None,
            'youtube_url': youtube_url,
            'created_at': current_time
        }
        
        # Start background thread
        thread = threading.Thread(target=process_transcription, args=(job_id, youtube_url, test_mode))
        thread.daemon = True
        thread.start()
        
        return jsonify({
            'success': True,
            'job_id': job_id
        })
        
    except Exception as e:
        error_msg = str(e)
        traceback.print_exc()
        return jsonify({'error': f'Unexpected error: {error_msg}'}), 500


@app.route('/transcribe/stream/<job_id>')
def stream_transcription(job_id):
    """Stream transcription logs via SSE."""
    def generate():
        if job_id not in active_jobs:
            yield f"data: {json.dumps({'type': 'error', 'message': 'Job not found'})}\n\n"
            return
        
        job_queue = active_jobs[job_id]['queue']
        # No timeout - let it run as long as needed
        connection_start_time = time.time()
        
        while True:
            try:
                # Send heartbeat every 30 seconds to keep connection alive
                # No timeout - transcription can take a long time
                
                # Get message from queue with timeout
                try:
                    message = job_queue.get(timeout=5)
                except queue.Empty:
                    # Check if job is still running
                    if job_id not in active_jobs:
                        yield f"data: {json.dumps({'type': 'error', 'message': 'Job was removed'})}\n\n"
                        break
                    # Send heartbeat to keep connection alive
                    elapsed = time.time() - connection_start_time
                    yield f"data: {json.dumps({'type': 'heartbeat', 'elapsed': elapsed})}\n\n"
                    continue
                
                if message['type'] == 'complete':
                    # Send final result
                    if job_id in active_jobs:
                        result = active_jobs[job_id]['result']
                        yield f"data: {json.dumps({'type': 'complete', 'data': result})}\n\n"
                    break
                elif message['type'] == 'error':
                    yield f"data: {json.dumps(message)}\n\n"
                    break
                else:
                    yield f"data: {json.dumps(message)}\n\n"
                    
            except GeneratorExit:
                # Client disconnected - don't remove job yet, transcription might still be running
                break
            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
                break
        
        # Schedule job cleanup after a delay (30 seconds) to allow transcription to complete
        # This prevents KeyError when transcription completes after SSE connection closes
        def delayed_cleanup():
            time.sleep(30)  # Wait 30 seconds
            if job_id in active_jobs:
                # Only remove if result is set (transcription completed or errored)
                if active_jobs[job_id]['result'] is not None:
                    del active_jobs[job_id]
        
        cleanup_thread = threading.Thread(target=delayed_cleanup, daemon=True)
        cleanup_thread.start()
    
    return Response(stream_with_context(generate()), mimetype='text/event-stream')


def save_transcription(video_id: str, youtube_url: str, segments: list, video_title: str = None):
    """
    Saves a transcription to a JSON file.
    
    Args:
        video_id: YouTube video ID
        youtube_url: Original YouTube URL
        segments: List of transcription segments
        video_title: Video title
    """
    os.makedirs(TRANSCRIPTIONS_DIR, exist_ok=True)
    
    transcription_data = {
        'video_id': video_id,
        'youtube_url': youtube_url,
        'video_title': video_title or f'Video {video_id}',
        'segments': segments,
        'created_at': datetime.now().isoformat()
    }
    
    file_path = os.path.join(TRANSCRIPTIONS_DIR, f"{video_id}.json")
    with open(file_path, 'w', encoding='utf-8') as f:
        json.dump(transcription_data, f, ensure_ascii=False, indent=2)


@app.route('/list_transcriptions', methods=['GET'])
def list_transcriptions():
    """Returns a list of all saved transcriptions."""
    try:
        os.makedirs(TRANSCRIPTIONS_DIR, exist_ok=True)
        
        transcriptions = []
        for file in os.listdir(TRANSCRIPTIONS_DIR):
            if file.endswith('.json'):
                file_path = os.path.join(TRANSCRIPTIONS_DIR, file)
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        transcriptions.append({
                            'video_id': data.get('video_id', ''),
                            'youtube_url': data.get('youtube_url', ''),
                            'video_title': data.get('video_title', f"Video {data.get('video_id', '')}"),
                            'created_at': data.get('created_at', '')
                        })
                except Exception as e:
                    print(f"Error reading transcription file {file}: {e}")
        
        # Sort by creation date (newest first)
        transcriptions.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        
        return jsonify({
            'success': True,
            'transcriptions': transcriptions
        })
    except Exception as e:
        return jsonify({'error': f'Error listing transcriptions: {str(e)}'}), 500


@app.route('/load_transcription/<video_id>', methods=['GET'])
def load_transcription(video_id: str):
    """Loads a saved transcription by video ID."""
    try:
        file_path = os.path.join(TRANSCRIPTIONS_DIR, f"{video_id}.json")
        
        if not os.path.exists(file_path):
            return jsonify({'error': 'Transcription not found'}), 404
        
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        return jsonify({
            'success': True,
            'video_id': data.get('video_id'),
            'youtube_url': data.get('youtube_url'),
            'video_title': data.get('video_title'),
            'segments': data.get('segments', [])
        })
    except Exception as e:
        return jsonify({'error': f'Error loading transcription: {str(e)}'}), 500


if __name__ == '__main__':
    # Create necessary directories
    os.makedirs('downloads', exist_ok=True)
    os.makedirs(TRANSCRIPTIONS_DIR, exist_ok=True)
    
    print("=" * 50)
    print("YouTube Whisper Sorani/Central Kurdish (ckb) Transcription")
    print("=" * 50)
    print("Server starting on http://localhost:5000")
    print("=" * 50)
    
    app.run(debug=True, host='0.0.0.0', port=5000)

