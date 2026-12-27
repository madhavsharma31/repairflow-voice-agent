import subprocess
import io
import base64


def transcribe(model, audio, language):
    segments, _ = model.transcribe(io.BytesIO(audio), language=language, beam_size=2)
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
