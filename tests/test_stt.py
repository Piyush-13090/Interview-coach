"""Audio decoding, including the recovery path for malformed browser uploads."""
import os
import subprocess

import pytest

from src import stt


def test_describe_reports_size_and_magic_bytes(tmp_path):
    path = tmp_path / "clip.webm"
    path.write_bytes(b"\x1a\x45\xdf\xa3" + b"\x00" * 100)
    description = stt._describe(str(path))
    assert "104 bytes" in description
    assert "1a 45 df a3" in description


def test_describe_survives_a_missing_file():
    assert "unreadable" in stt._describe("/nope/does-not-exist.webm")


def test_missing_file_is_reported_not_raised():
    result = stt.transcribe_audio_file("/nope/missing.webm")
    assert result["error"] == "audio file not found"
    assert result["transcript"] == ""


def test_unloadable_model_is_reported_not_raised(monkeypatch):
    monkeypatch.setattr(stt, "get_model", lambda: None)
    result = stt.transcribe_audio_file(__file__)
    assert result["error"] == "speech model unavailable"


def test_undecodable_audio_falls_back_to_ffmpeg(tmp_path, monkeypatch):
    """A browser blob PyAV rejects must be retried through ffmpeg rather than
    failing the answer outright."""
    source = tmp_path / "answer.webm"
    source.write_bytes(b"\x1a\x45\xdf\xa3" + b"\x00" * 2000)
    converted_marker = {}

    def fake_run(model, path, language):
        if path == str(source):
            raise RuntimeError("[Errno 1094995529] Invalid data found when processing input")
        converted_marker["path"] = path
        segment = type("S", (), {"text": " recovered ", "words": []})()
        info = type("I", (), {"duration": 3.0, "language": "en"})()
        return [segment], info

    def fake_transcode(path):
        destination = f"{path}.converted.wav"
        with open(destination, "wb") as handle:
            handle.write(b"RIFF" + b"\x00" * 1024)
        return destination

    monkeypatch.setattr(stt, "_run", fake_run)
    monkeypatch.setattr(stt, "_transcode_to_wav", fake_transcode)
    monkeypatch.setattr(stt, "get_model", lambda: object())

    result = stt.transcribe_audio_file(str(source))

    assert result["error"] is None
    assert result["transcript"] == "recovered"
    assert converted_marker["path"].endswith(".converted.wav")
    # The temporary conversion must not be left behind.
    assert not os.path.exists(converted_marker["path"])


def test_unrecoverable_audio_gives_an_actionable_message(tmp_path, monkeypatch):
    source = tmp_path / "answer.webm"
    source.write_bytes(b"garbage" * 200)

    def fake_run(model, path, language):
        raise RuntimeError("Invalid data found when processing input")

    monkeypatch.setattr(stt, "_run", fake_run)
    monkeypatch.setattr(stt, "_transcode_to_wav", lambda path: None)
    monkeypatch.setattr(stt, "get_model", lambda: object())

    result = stt.transcribe_audio_file(str(source))
    assert "could not be decoded" in result["error"]
    assert "ffmpeg" in result["error"]


def test_transcode_reports_missing_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(stt.shutil, "which", lambda name: None)
    assert stt._transcode_to_wav(str(tmp_path / "x.webm")) is None


@pytest.mark.skipif(not stt.shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_ffmpeg_transcode_produces_16k_mono_wav(tmp_path):
    """End-to-end check of the real fallback against a real container."""
    source = tmp_path / "tone.webm"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
         "-c:a", "libopus", "-f", "webm", "-y", str(source)],
        check=True, capture_output=True,
    )
    converted = stt._transcode_to_wav(str(source))
    assert converted and os.path.getsize(converted) > 1000

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels",
         "-of", "csv=p=0", converted],
        capture_output=True, text=True,
    )
    assert "16000" in probe.stdout and probe.stdout.strip().endswith("1")
    stt._safe_remove(converted)
