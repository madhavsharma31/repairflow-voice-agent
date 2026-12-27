import subprocess
import io
import base64


def decode_recording(audio):
    """Decode the WAV before Whisper to avoid incompatible PyAV options."""
    import av
    import numpy as np

    converter = av.AudioResampler(format="fltp", layout="mono", rate=16000)
    with av.open(io.BytesIO(audio), mode="r") as source:
        chunks = [out.to_ndarray().reshape(-1) for frame in source.decode(audio=0)
                  for out in converter.resample(frame)]
        chunks.extend(out.to_ndarray().reshape(-1) for out in converter.resample(None))
    if not chunks:
        raise ValueError("Empty recording")
    return np.concatenate(chunks)


def transcribe(model, audio, language):
    segments, _ = model.transcribe(decode_recording(audio), language=language, beam_size=2)
    return " ".join(segment.text.strip() for segment in segments).strip()


def speak(text):
    # Only the static script is executable. Text travels through stdin.
    script = """
    $ErrorActionPreference='Stop'
    Add-Type -AssemblyName System.Speech
    $voice=New-Object System.Speech.Synthesis.SpeechSynthesizer
    $wav=New-Object System.IO.MemoryStream
    $voice.SetOutputToWaveStream($wav)
    $voice.Speak([Console]::In.ReadToEnd())
    $voice.SetOutputToNull()
    [Console]::Write([Convert]::ToBase64String($wav.ToArray()))
    $voice.Dispose()
    """
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        input=text.encode("ascii", "replace"), capture_output=True, check=True,
        timeout=25, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return base64.b64decode(result.stdout, validate=True)
