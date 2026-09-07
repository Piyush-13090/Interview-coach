"""Speech-to-text via faster-whisper.

Two changes that matter versus the earlier version:
  * The model is loaded lazily behind a lock instead of at import time, so the
    API starts instantly and a missing model does not break the whole process.
  * Word-level timestamps are returned, which is what makes real pace and pause
    analysis possible (wall-clock recording length counts thinking as speech).
"""
import logging
import os
import shutil
import subprocess
import threading
from typing import Any, Dict, List, Optional

from . import config

log = logging.getLogger("careerpilot.stt")

_model = None
_model_lock = threading.Lock()
_load_failed = False


def get_model():
    """Load the Whisper model once, on first use."""
    global _model, _load_failed
    if _model is not None or _load_failed:
        return _model
    with _model_lock:
        if _model is not None or _load_failed:
            return _model
        try:
            from faster_whisper import WhisperModel

            log.info(
                "Loading Whisper model '%s' (%s/%s)...",
                config.WHISPER_MODEL, config.WHISPER_DEVICE, config.WHISPER_COMPUTE,
            )
            _model = WhisperModel(
                config.WHISPER_MODEL,
                device=config.WHISPER_DEVICE,
                compute_type=config.WHISPER_COMPUTE,
            )
            log.info("Whisper model ready.")
        except Exception as exc:  # noqa: BLE001
            log.error("Failed to load Whisper model: %s", exc)
            _load_failed = True
    return _model


def _describe(filepath: str) -> str:
    """Size and magic bytes, so a decode failure is diagnosable from the log."""
    try:
        size = os.path.getsize(filepath)
        with open(filepath, "rb") as handle:
            head = handle.read(16)
        return f"{size} bytes, starts with {head.hex(' ')!r}"
    except OSError as exc:
        return f"unreadable ({exc})"


def _transcode_to_wav(filepath: str) -> Optional[str]:
    """Re-decode the upload to 16 kHz mono WAV using the ffmpeg CLI.

    Browser MediaRecorder output is written as a live stream: no duration in the
    header, no cues, and a final cluster that can be cut short when the tab stops
    the track. PyAV's demuxer rejects some of those files outright, while the
    ffmpeg CLI recovers them. This is the fallback path for exactly that case.
    """
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        log.error(
            "ffmpeg is not installed, so the malformed-audio fallback is unavailable. "
            "Install it with: brew install ffmpeg  (macOS) / apt install ffmpeg (Debian)"
        )
        return None

    destination = f"{filepath}.converted.wav"
    try:
        result = subprocess.run(
            [
                ffmpeg, "-nostdin", "-hide_banner", "-v", "error",
                "-err_detect", "ignore_err", "-fflags", "+discardcorrupt+genpts",
                "-i", filepath,
                "-vn", "-ac", "1", "-ar", "16000", "-f", "wav",
                "-y", destination,
            ],
            capture_output=True,
            timeout=180,
            check=False,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        log.error("ffmpeg fallback failed to run: %s", exc)
        return None

    if not os.path.exists(destination) or os.path.getsize(destination) < 512:
        stderr = result.stderr.decode("utf-8", "replace").strip()[:300]
        log.error("ffmpeg fallback produced no usable audio: %s", stderr or "(no output)")
        _safe_remove(destination)
        return None

    return destination


def _safe_remove(path: Optional[str]) -> None:
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def transcribe_audio_file(filepath: str, language: Optional[str] = None) -> Dict[str, Any]:
    """Transcribe a file and return the text plus word timings.

    Returns {"transcript": str, "words": [{word, start, end}], "duration": float,
             "language": str, "error": str|None}.
    """
    empty: Dict[str, Any] = {
        "transcript": "", "words": [], "duration": 0.0, "language": "", "error": None,
    }

    if not os.path.exists(filepath):
        empty["error"] = "audio file not found"
        return empty

    model = get_model()
    if model is None:
        empty["error"] = "speech model unavailable"
        return empty

    converted: Optional[str] = None
    try:
        source = filepath
        try:
            segments, info = _run(model, source, language)
        except Exception as exc:  # noqa: BLE001 - container problems land here
            log.warning(
                "Direct decode of %s failed (%s: %s); retrying via ffmpeg. File: %s",
                os.path.basename(filepath), type(exc).__name__, exc, _describe(filepath),
            )
            converted = _transcode_to_wav(filepath)
            if converted is None:
                empty["error"] = (
                    "The audio could not be decoded. If this keeps happening, install "
                    "ffmpeg (brew install ffmpeg) and restart the API."
                )
                return empty
            segments, info = _run(model, converted, language)
            log.info("ffmpeg fallback recovered %s", os.path.basename(filepath))

        parts: List[str] = []
        words: List[Dict[str, Any]] = []
        for segment in segments:
            text = segment.text.strip()
            if text:
                parts.append(text)
            for word in (segment.words or []):
                token = (word.word or "").strip()
                if token:
                    words.append({
                        "word": token,
                        "start": round(float(word.start), 3),
                        "end": round(float(word.end), 3),
                        "probability": round(float(getattr(word, "probability", 1.0)), 3),
                    })

        return {
            "transcript": " ".join(parts).strip(),
            "words": words,
            "duration": round(float(getattr(info, "duration", 0.0)), 2),
            "language": getattr(info, "language", "") or "",
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001
        log.error("Transcription failed for %s (%s): %s", filepath, _describe(filepath), exc)
        empty["error"] = str(exc)
        return empty
    finally:
        _safe_remove(converted)


def _run(model, path: str, language: Optional[str]):
    """Whisper's transcribe() is lazy, so force the generator here -- otherwise a
    demuxing error surfaces later, outside the fallback's reach."""
    segments, info = model.transcribe(
            path,
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,  # drops leading/trailing silence before it skews timings
            vad_parameters={"min_silence_duration_ms": 700},
            language=language,
        )
    return list(segments), info


def transcribe(wav_path: str) -> str:
    """Legacy string-only interface."""
    return transcribe_audio_file(wav_path)["transcript"]
