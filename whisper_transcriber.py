import torch
from transformers import WhisperProcessor, WhisperForConditionalGeneration, pipeline
import librosa
import os


class WhisperTranscriber:
    """Class for Whisper-based transcription with Sorani/Central Kurdish (ckb) model."""
    
    def __init__(self, model_name: str = "roshna-omer/whisper-small-Kurdish-Sorani"):
        """
        Initializes the Whisper transcriber.
        
        Args:
            model_name: Name of the HuggingFace model
        """
        self.model_name = model_name
        # Check if CUDA is available and compatible
        if torch.cuda.is_available():
            try:
                # Try to create a tensor on GPU to check compatibility
                test_tensor = torch.tensor([1.0]).cuda()
                # Check if we can actually use the GPU
                _ = test_tensor * 2
                self.device = "cuda"
                del test_tensor
                torch.cuda.empty_cache()
            except (RuntimeError, Exception) as e:
                # CUDA not compatible, fallback to CPU
                print(f"Warning: CUDA is available but not compatible ({str(e)}). Falling back to CPU.")
                self.device = "cpu"
        else:
            self.device = "cpu"
        self.processor = None
        self.model = None
        self.pipe = None
        self._model_loaded = False
    
    def _load_model(self):
        """Loads the Whisper model and pipeline (lazy loading)."""
        if self._model_loaded:
            return
        
        print(f"Loading Whisper model: {self.model_name}")
        print(f"Using device: {self.device}")
        
        try:
            self.processor = WhisperProcessor.from_pretrained(self.model_name)
            self.model = WhisperForConditionalGeneration.from_pretrained(
                self.model_name
            ).to(self.device)
            
            # Set model to evaluation mode
            self.model.eval()
            
            # Create pipeline for automatic long-form transcription
            print("Initializing Whisper pipeline...")
            self.pipe = pipeline(
                "automatic-speech-recognition",
                model=self.model,
                tokenizer=self.processor.tokenizer,
                feature_extractor=self.processor.feature_extractor,
                device=0 if self.device == "cuda" else -1,
                return_timestamps=True
            )
            
            self._model_loaded = True
            print("Model and pipeline loaded successfully!")
            
        except Exception as e:
            raise Exception(f"Error loading model: {str(e)}")
    
    def transcribe(self, audio_path: str, return_timestamps: bool = True, progress_callback=None, max_duration=None):
        """
        Transcribes an audio file.
        
        Args:
            audio_path: Path to the audio file
            return_timestamps: Whether to return timestamps
            progress_callback: Optional callback function(chunk_num, total_chunks, progress_percent)
            max_duration: Optional maximum duration in seconds (for test mode). If set, only first N seconds are transcribed.
            
        Note:
            Uses Whisper pipeline API which automatically handles chunking and merging.
            
        Returns:
            List of segments with start, end and text
        """
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        
        # Load model if not already loaded
        self._load_model()
        
        # Load audio
        print(f"Loading audio: {audio_path}")
        try:
            if max_duration:
                # Load only first N seconds for test mode
                audio, sr = librosa.load(audio_path, sr=16000, duration=max_duration)
                audio_duration = len(audio) / sr
                print(f"Test mode: Loaded only first {max_duration} seconds (actual: {audio_duration:.2f} seconds)")
                # Ensure we don't process more than max_duration
                if audio_duration > max_duration:
                    # Trim audio to exact max_duration
                    max_samples = int(max_duration * sr)
                    audio = audio[:max_samples]
                    audio_duration = len(audio) / sr
                    print(f"Trimmed audio to exactly {audio_duration:.2f} seconds")
            else:
                audio, sr = librosa.load(audio_path, sr=16000)
                audio_duration = len(audio) / sr
                print(f"Audio loaded: {audio_duration:.2f} seconds")
        except Exception as e:
            raise Exception(f"Error loading audio file: {str(e)}")
        
        # Use Whisper pipeline for automatic long-form transcription
        print("Starting transcription with Whisper pipeline...")
        if progress_callback:
            progress_callback(1, 1, 60)  # Indicate transcription started
        
        # Clear CUDA cache before transcription to free up memory
        if self.device == "cuda":
            torch.cuda.empty_cache()
        
        try:
            # Use pipeline with chunk_length_s for long audio
            # The pipeline automatically handles chunking and merging
            # Using smaller chunks and batch size to reduce memory usage
            result = self.pipe(
                audio,
                chunk_length_s=15,  # Process in 15s chunks (reduced from 30s for memory efficiency)
                stride_length_s=3,  # 3s overlap between chunks (reduced from 5s)
                return_timestamps="word" if return_timestamps else False,
                batch_size=1,  # Reduced from 16 to minimize memory usage
                language=None,  # Let model auto-detect (it's fine-tuned for Sorani/Central Kurdish, ckb)
                task="transcribe",
                ignore_warning=True  # Suppress experimental chunk_length_s warning
            )
            
            if progress_callback:
                progress_callback(1, 1, 90)  # Transcription complete
            
            # Process results
            if return_timestamps and "chunks" in result:
                # Convert word-level timestamps to segments
                segments = self._convert_word_timestamps_to_segments(result["chunks"], audio_duration)
            elif return_timestamps and "text" in result:
                # Fallback: if no chunks, create single segment
                segments = [{"start": 0.0, "end": audio_duration, "text": result["text"]}]
            else:
                # No timestamps requested
                segments = [{"start": 0.0, "end": audio_duration, "text": result.get("text", "")}]
            
            print(f"Transcription completed: {len(segments)} segments")
            
            # Clear CUDA cache after transcription
            if self.device == "cuda":
                torch.cuda.empty_cache()
            
            return segments
            
        except torch.cuda.OutOfMemoryError as e:
            # Clear cache and try to provide helpful error message
            if self.device == "cuda":
                torch.cuda.empty_cache()
            print(f"CUDA Out of Memory error: {e}")
            print("Consider using CPU mode or reducing audio length.")
            import traceback
            traceback.print_exc()
            raise Exception(f"Transcription failed due to GPU memory shortage: {str(e)}")
        except Exception as e:
            print(f"Error during transcription: {e}")
            # Clear cache on any error
            if self.device == "cuda":
                torch.cuda.empty_cache()
            import traceback
            traceback.print_exc()
            raise Exception(f"Transcription failed: {str(e)}")
    
    def _convert_word_timestamps_to_segments(self, chunks, audio_duration):
        """
        Converts word-level timestamps from Whisper pipeline to segment format.
        
        Args:
            chunks: List of chunks from pipeline, each containing words with timestamps
            audio_duration: Total audio duration
            
        Returns:
            List of segments with start, end, and text
        """
        segments = []
        
        for chunk in chunks:
            if "timestamp" in chunk and "text" in chunk:
                # Chunk has timestamp range
                start = chunk["timestamp"][0] if isinstance(chunk["timestamp"], (list, tuple)) else chunk.get("start", 0.0)
                end = chunk["timestamp"][1] if isinstance(chunk["timestamp"], (list, tuple)) else chunk.get("end", audio_duration)
                text = chunk["text"].strip()
                
                if text:
                    segments.append({
                        "start": round(start, 2),
                        "end": round(end, 2),
                        "text": text
                    })
            elif "words" in chunk:
                # Chunk has word-level timestamps - group into segments (3-5 seconds each)
                words = chunk["words"]
                if not words:
                    continue
                
                # Group words into segments (3-5 seconds each)
                current_segment_words = []
                current_start = None
                target_duration = 4.0  # Target 4 seconds per segment
                
                for word_info in words:
                    word = word_info.get("word", "").strip()
                    word_start = word_info.get("start", 0.0)
                    word_end = word_info.get("end", word_start + 0.5)
                    
                    if not word:
                        continue
                    
                    if current_start is None:
                        current_start = word_start
                    
                    current_segment_words.append(word)
                    
                    # Check if we should create a segment
                    segment_duration = word_end - current_start
                    if segment_duration >= target_duration or word_end >= audio_duration:
                        # Create segment
                        segment_text = " ".join(current_segment_words)
                        if segment_text.strip():
                            segments.append({
                                "start": round(current_start, 2),
                                "end": round(word_end, 2),
                                "text": segment_text
                            })
                        current_segment_words = []
                        current_start = None
                
                # Add remaining words as final segment
                if current_segment_words and current_start is not None:
                    segment_text = " ".join(current_segment_words)
                    if segment_text.strip():
                        segments.append({
                            "start": round(current_start, 2),
                            "end": round(audio_duration, 2),
                            "text": segment_text
                        })
        
        # Ensure segments are sequential and don't overlap
        if segments:
            segments = sorted(segments, key=lambda x: x["start"])
            # Remove any remaining overlaps
            final_segments = []
            for seg in segments:
                if final_segments:
                    prev = final_segments[-1]
                    if seg["start"] < prev["end"]:
                        # Adjust start to end of previous
                        seg["start"] = prev["end"]
                    if seg["end"] <= seg["start"]:
                        seg["end"] = seg["start"] + 0.5  # Minimum 0.5s duration
                final_segments.append(seg)
            return final_segments
        
        return [{"start": 0.0, "end": audio_duration, "text": ""}]
    


# Global instance for reuse
_transcriber_instance = None


def get_transcriber():
    """Returns the global transcriber instance (Singleton)."""
    global _transcriber_instance
    if _transcriber_instance is None:
        _transcriber_instance = WhisperTranscriber()
    return _transcriber_instance

