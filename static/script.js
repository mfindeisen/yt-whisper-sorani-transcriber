// YouTube Player API
let youtubePlayer = null;
let currentVideoId = null;
let currentSegments = null;
let transcriptionUpdateInterval = null;

// Track if transcription is in progress
let transcriptionInProgress = false;
let transcriptionStartTime = null;
let progressTimerInterval = null;

// Wait for YouTube IFrame API
function onYouTubeIframeAPIReady() {
    console.log("YouTube IFrame API ready");
}

// Initialize YouTube Player
function initYouTubePlayer(videoId) {
    if (youtubePlayer) {
        youtubePlayer.destroy();
    }
    
    currentVideoId = videoId;
    
    youtubePlayer = new YT.Player('youtube-player', {
        height: '390',
        width: '100%',
        videoId: videoId,
        playerVars: {
            'playsinline': 1,
            'enablejsapi': 1,
            'origin': window.location.origin
        },
        events: {
            'onReady': onPlayerReady,
            'onError': onPlayerError
        }
    });
}

function onPlayerReady(event) {
    console.log("YouTube Player ready");
    // Start updating transcription based on video time
    startTranscriptionSync();
}

function onPlayerError(event) {
    console.error("YouTube Player error:", event.data);
    showError("Error loading YouTube video");
}

// Seek to specific time in video
function seekToTime(seconds) {
    if (youtubePlayer && typeof youtubePlayer.seekTo === 'function') {
        youtubePlayer.seekTo(seconds, true);
        youtubePlayer.playVideo();
        // Update transcription immediately after seeking
        setTimeout(() => {
            updateTranscriptionForCurrentTime();
        }, 200);
    }
}

// Start syncing transcription with video playback
function startTranscriptionSync() {
    // Clear any existing interval
    if (transcriptionUpdateInterval) {
        clearInterval(transcriptionUpdateInterval);
    }
    
    // Update transcription every 100ms for smooth real-time display
    transcriptionUpdateInterval = setInterval(() => {
        if (youtubePlayer && currentSegments) {
            updateTranscriptionForCurrentTime();
        }
    }, 100);
}

// Stop syncing transcription
function stopTranscriptionSync() {
    if (transcriptionUpdateInterval) {
        clearInterval(transcriptionUpdateInterval);
        transcriptionUpdateInterval = null;
    }
}

// Update transcription display based on current video time
function updateTranscriptionForCurrentTime() {
    if (!youtubePlayer || !currentSegments || currentSegments.length === 0) {
        return;
    }
    
    try {
        const currentTime = youtubePlayer.getCurrentTime();
        updateTranscriptionDisplay(currentTime);
    } catch (e) {
        // Player might not be ready yet
        console.log("Could not get current time:", e);
    }
}

// Update transcription display to show only current subtitle
function updateTranscriptionDisplay(currentTime) {
    const subtitleElement = document.getElementById('subtitle-text');
    if (!subtitleElement) return;
    
    // Find current segment
    const currentSegment = currentSegments.find(seg => 
        currentTime >= seg.start && currentTime <= seg.end
    );
    
    // Update subtitle text
    if (currentSegment && currentSegment.text) {
        subtitleElement.textContent = currentSegment.text;
        subtitleElement.style.display = 'block';
    } else {
        // No current segment, hide subtitle
        subtitleElement.textContent = '';
        subtitleElement.style.display = 'none';
    }
}

let currentEventSource = null;
let currentJobId = null;

// Switch between progress and terminal view
function switchView(view) {
    const progressView = document.getElementById('progress-view');
    const terminalView = document.getElementById('terminal-view');
    const progressBtn = document.getElementById('progress-view-btn');
    const terminalBtn = document.getElementById('terminal-view-btn');
    
    if (view === 'progress') {
        progressView.classList.remove('d-none');
        terminalView.classList.add('d-none');
        progressBtn.classList.add('active');
        terminalBtn.classList.remove('active');
    } else {
        progressView.classList.add('d-none');
        terminalView.classList.remove('d-none');
        progressBtn.classList.remove('active');
        terminalBtn.classList.add('active');
    }
}

// Copy terminal content to clipboard
function copyTerminal() {
    const terminalContent = document.getElementById('terminal-content');
    const text = terminalContent.innerText;
    navigator.clipboard.writeText(text).then(() => {
        const btn = event.target.closest('button');
        if (btn) {
            const originalHTML = btn.innerHTML;
            btn.innerHTML = '<i class="bi bi-check"></i>';
            setTimeout(() => {
                btn.innerHTML = originalHTML;
            }, 2000);
        }
    });
}

// Update progress
function updateProgress(progress, statusMessage = null) {
    const progressFill = document.getElementById('progress-fill');
    const progressText = document.getElementById('progress-text');
    const progressStatus = document.getElementById('progress-status');
    const etaTime = document.getElementById('eta-time');
    
    if (progressFill && progressText) {
        const roundedProgress = Math.round(progress);
        progressFill.style.width = progress + '%';
        progressFill.setAttribute('aria-valuenow', roundedProgress);
        progressText.textContent = roundedProgress + '%';
    }
    
    // Update status message if provided
    if (progressStatus && statusMessage) {
        progressStatus.textContent = statusMessage;
    }
    
    // Calculate and update remaining time if we have progress and start time
    if (etaTime && transcriptionStartTime && progress > 5) {
        const elapsed = (Date.now() - transcriptionStartTime) / 1000; // seconds
        if (progress > 0) {
            const estimatedTotal = elapsed / (progress / 100);
            const remaining = estimatedTotal - elapsed;
            if (remaining > 0) {
                etaTime.textContent = `Remaining: ${formatTime(remaining)}`;
                etaTime.classList.remove('d-none');
            }
        }
    }
}

// Start progress timer
function startProgressTimer() {
    if (progressTimerInterval) {
        clearInterval(progressTimerInterval);
    }
    
    progressTimerInterval = setInterval(() => {
        if (transcriptionStartTime && transcriptionInProgress) {
            const elapsed = (Date.now() - transcriptionStartTime) / 1000; // seconds
            const elapsedTimeEl = document.getElementById('elapsed-time');
            if (elapsedTimeEl) {
                elapsedTimeEl.textContent = `Elapsed: ${formatTime(elapsed)}`;
            }
        } else {
            clearInterval(progressTimerInterval);
            progressTimerInterval = null;
        }
    }, 1000); // Update every second
}

// Stop progress timer
function stopProgressTimer() {
    if (progressTimerInterval) {
        clearInterval(progressTimerInterval);
        progressTimerInterval = null;
    }
    const elapsedTimeEl = document.getElementById('elapsed-time');
    const etaTimeEl = document.getElementById('eta-time');
    if (elapsedTimeEl) elapsedTimeEl.textContent = 'Elapsed: 00:00';
    if (etaTimeEl) etaTimeEl.classList.add('d-none');
    transcriptionStartTime = null;
}

// Add log to terminal
function addTerminalLog(message, type = 'info') {
    const terminalContent = document.getElementById('terminal-content');
    if (!terminalContent) return;
    
    const logLine = document.createElement('div');
    logLine.className = `terminal-line terminal-${type}`;
    
    const timestamp = new Date().toLocaleTimeString();
    logLine.innerHTML = `<span class="terminal-time">[${timestamp}]</span> ${escapeHtml(message)}`;
    
    terminalContent.appendChild(logLine);
    terminalContent.scrollTop = terminalContent.scrollHeight;
}

// Start transcription
async function startTranscription() {
    const urlInput = document.getElementById('youtube-url');
    const url = urlInput.value.trim();
    
    if (!url) {
        showError('Please enter a YouTube URL');
        return;
    }
    
    // Validate URL roughly
    if (!url.includes('youtube.com') && !url.includes('youtu.be')) {
        showError('Please enter a valid YouTube URL');
        return;
    }
    
    // Reset UI
    hideError();
    hideVideo();
    hideTranscription();
    showLoading();
    
    // Reset views
    switchView('progress');
    updateProgress(0, 'Initializing...');
    document.getElementById('terminal-content').innerHTML = '';
    
    // Reset saved transcription select
    document.getElementById('saved-transcriptions-select').value = '';
    
    // Mark transcription as in progress and start timer
    transcriptionInProgress = true;
    transcriptionStartTime = Date.now();
    startProgressTimer();
    
    // Disable button
    const btn = document.getElementById('transcribe-btn');
    btn.disabled = true;
    btn.innerHTML = '<i class="bi bi-hourglass-split"></i> Processing...';
    
    // Close previous event source if exists
    if (currentEventSource) {
        currentEventSource.close();
    }
    
    try {
        // Start transcription job
        // Get test mode setting
        const testMode = document.getElementById('test-mode').checked;
        
        const response = await fetch('/transcribe', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ 
                url: url,
                test_mode: testMode  // Only transcribe first 1 minute if enabled
            })
        });
        
        const data = await response.json();
        
        if (!response.ok) {
            throw new Error(data.error || 'Unknown error');
        }
        
        if (!data.success || !data.job_id) {
            throw new Error('Failed to start transcription');
        }
        
        currentJobId = data.job_id;
        
        // Connect to SSE stream
        currentEventSource = new EventSource(`/transcribe/stream/${currentJobId}`);
        
        currentEventSource.onmessage = function(event) {
            try {
                const message = JSON.parse(event.data);
                
                if (message.type === 'log') {
                    addTerminalLog(message.message, 'info');
                    if (message.progress !== undefined) {
                        // Extract status from message if it contains chunk info
                        let statusMsg = null;
                        if (message.message.includes('Processing chunk')) {
                            statusMsg = message.message;
                        } else if (message.message.includes('Loading Whisper model')) {
                            statusMsg = 'Loading Whisper model...';
                        } else if (message.message.includes('Model loaded')) {
                            statusMsg = 'Model loaded. Starting transcription...';
                        } else if (message.message.includes('Downloading audio')) {
                            statusMsg = 'Downloading audio track...';
                        } else if (message.message.includes('Audio downloaded')) {
                            statusMsg = 'Audio downloaded. Preparing transcription...';
                        } else if (message.message.includes('Transcription completed')) {
                            statusMsg = 'Transcription completed. Finalizing...';
                        } else if (message.message.includes('Cleaned up')) {
                            statusMsg = 'Cleaning up temporary files...';
                        } else if (message.message.includes('Transcription saved')) {
                            statusMsg = 'Transcription saved. Almost done...';
                        } else if (message.message.includes('Process completed')) {
                            statusMsg = 'Process completed successfully!';
                        }
                        updateProgress(message.progress, statusMsg);
                    }
                } else if (message.type === 'complete') {
                    const result = message.data;
                    if (result.success) {
                        addTerminalLog('✓ Transcription completed successfully!', 'success');
                        updateProgress(100, 'Transcription completed successfully!');
                        
                        // Show video and transcription
                        showVideo(result.video_id);
                        showTranscription(result.segments);
                        
                        // Reload transcriptions list
                        loadTranscriptionsList();
                    } else {
                        throw new Error(result.error || 'Transcription failed');
                    }
                    currentEventSource.close();
                    hideLoading();
                    btn.disabled = false;
                    btn.innerHTML = '<i class="bi bi-mic"></i> Transcribe';
                    transcriptionInProgress = false;
                    stopProgressTimer();
                } else if (message.type === 'error') {
                    addTerminalLog('✗ Error: ' + message.message, 'error');
                    updateProgress(0, 'Error occurred');
                    currentEventSource.close();
                    hideLoading();
                    btn.disabled = false;
                    btn.innerHTML = '<i class="bi bi-mic"></i> Transcribe';
                    transcriptionInProgress = false;
                    stopProgressTimer();
                    throw new Error(message.message);
                }
            } catch (error) {
                console.error('Error parsing SSE message:', error);
            }
        };
        
        currentEventSource.onerror = function(error) {
            console.error('SSE error:', error);
            // Only log error if connection is not closed normally
            if (currentEventSource && currentEventSource.readyState === EventSource.CLOSED) {
                // Connection closed - don't show error if we already got the result
                return;
            }
            // Don't spam error messages
            if (!currentEventSource._errorLogged) {
                addTerminalLog('Connection error', 'error');
                currentEventSource._errorLogged = true;
            }
        };
        
    } catch (error) {
        console.error('Error:', error);
        showError(error.message || 'An error occurred');
        hideVideo();
        hideTranscription();
        hideLoading();
        btn.disabled = false;
        btn.innerHTML = '<i class="bi bi-mic"></i> Transcribe';
        transcriptionInProgress = false;
        stopProgressTimer();
        if (currentEventSource) {
            currentEventSource.close();
            currentEventSource = null;
        }
    }
}

// Warn user before leaving page if transcription is in progress
window.addEventListener('beforeunload', function(e) {
    if (transcriptionInProgress) {
        e.preventDefault();
        e.returnValue = 'A transcription is currently in progress. Are you sure you want to leave?';
        return e.returnValue;
    }
});

// Warn user before leaving page if transcription is in progress
window.addEventListener('beforeunload', function(e) {
    if (transcriptionInProgress) {
        e.preventDefault();
        e.returnValue = 'A transcription is currently in progress. Are you sure you want to leave?';
        return e.returnValue;
    }
});

// Show video
function showVideo(videoId) {
    const section = document.getElementById('video-section');
    section.classList.remove('d-none');
    
    // Initialize player when API is ready
    if (typeof YT !== 'undefined' && YT.Player) {
        initYouTubePlayer(videoId);
    } else {
        // Wait for API
        window.onYouTubeIframeAPIReady = function() {
            initYouTubePlayer(videoId);
        };
    }
}

// Hide video
function hideVideo() {
    const section = document.getElementById('video-section');
    section.classList.add('d-none');
    stopTranscriptionSync();
    if (youtubePlayer) {
        youtubePlayer.destroy();
        youtubePlayer = null;
    }
    currentSegments = null;
}

// Show transcription (both subtitle display and full list)
function showTranscription(segments) {
    const section = document.getElementById('transcription-section');
    const content = document.getElementById('transcription-content');
    
    if (!segments || segments.length === 0) {
        content.innerHTML = '<p class="no-transcription">No transcription available</p>';
        section.classList.remove('d-none');
        currentSegments = null;
        return;
    }
    
    // Store segments for real-time subtitle updates
    currentSegments = segments;
    
    // Show full transcription list
    let html = '<div class="d-flex flex-column gap-3">';
    
    segments.forEach((segment, index) => {
        const startTime = formatTime(segment.start);
        const endTime = formatTime(segment.end);
        const text = segment.text || '';
        
        html += `
            <div class="card border-start border-3 border-primary shadow-sm mb-3" data-start="${segment.start}">
                <div class="card-body">
                    <button class="btn btn-sm btn-outline-primary mb-2" onclick="seekToTime(${segment.start})" title="Jump to ${startTime}">
                        <i class="bi bi-clock me-1"></i>${startTime} - ${endTime}
                    </button>
                    <p class="card-text mb-0 lh-base">${escapeHtml(text)}</p>
                </div>
            </div>
        `;
    });
    
    html += '</div>';
    content.innerHTML = html;
    section.classList.remove('d-none');
    
    // Initial subtitle display - will be updated in real-time by updateTranscriptionDisplay
    updateTranscriptionForCurrentTime();
    
    // Scroll to transcription section
    section.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

// Hide transcription
function hideTranscription() {
    const section = document.getElementById('transcription-section');
    section.classList.add('d-none');
}

// Show loading indicator
function showLoading() {
    const loading = document.getElementById('loading');
    loading.classList.remove('d-none');
}

// Hide loading indicator
function hideLoading() {
    const loading = document.getElementById('loading');
    loading.classList.add('d-none');
}

// Show error message
function showError(message) {
    const errorDiv = document.getElementById('error-message');
    errorDiv.textContent = message;
    errorDiv.classList.remove('d-none');
}

// Hide error message
function hideError() {
    const errorDiv = document.getElementById('error-message');
    errorDiv.classList.add('d-none');
}

// Format time (seconds to MM:SS)
function formatTime(seconds) {
    if (isNaN(seconds) || seconds < 0) {
        return '00:00';
    }
    
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

// Escape HTML
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Load saved transcriptions list
async function loadTranscriptionsList() {
    try {
        const response = await fetch('/list_transcriptions');
        const data = await response.json();
        
        if (data.success && data.transcriptions) {
            const select = document.getElementById('saved-transcriptions-select');
            
            // Clear existing options except the first one
            while (select.options.length > 1) {
                select.remove(1);
            }
            
            // Add transcriptions to select
            data.transcriptions.forEach(trans => {
                const option = document.createElement('option');
                option.value = trans.video_id;
                const title = trans.video_title || trans.video_id;
                const date = trans.created_at ? new Date(trans.created_at).toLocaleDateString() : '';
                option.textContent = `${title}${date ? ' (' + date + ')' : ''}`;
                select.appendChild(option);
            });
        }
    } catch (error) {
        console.error('Error loading transcriptions list:', error);
    }
}

// Load saved transcription
async function loadSavedTranscription() {
    const select = document.getElementById('saved-transcriptions-select');
    const videoId = select.value;
    
    if (!videoId) {
        // Reset to new transcription mode
        hideVideo();
        hideTranscription();
        document.getElementById('youtube-url').value = '';
        return;
    }
    
    hideError();
    showLoading();
    
    try {
        const response = await fetch(`/load_transcription/${videoId}`);
        const data = await response.json();
        
        if (!response.ok) {
            throw new Error(data.error || 'Error loading transcription');
        }
        
        if (data.success) {
            // Set YouTube URL in input
            document.getElementById('youtube-url').value = data.youtube_url || '';
            
            // Show video and transcription
            showVideo(data.video_id);
            showTranscription(data.segments);
        } else {
            throw new Error('Failed to load transcription');
        }
    } catch (error) {
        console.error('Error:', error);
        showError(error.message || 'Error loading transcription');
        hideVideo();
        hideTranscription();
    } finally {
        hideLoading();
    }
}

// Enter key in input field
document.addEventListener('DOMContentLoaded', function() {
    const urlInput = document.getElementById('youtube-url');
    urlInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter') {
            startTranscription();
        }
    });
    
    // Load saved transcriptions list on page load
    loadTranscriptionsList();
    
    // Check if YouTube API is already loaded
    if (typeof YT !== 'undefined' && YT.Player) {
        onYouTubeIframeAPIReady();
    } else {
        // Define global function for YouTube API
        window.onYouTubeIframeAPIReady = onYouTubeIframeAPIReady;
    }
});

