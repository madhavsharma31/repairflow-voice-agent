from types import SimpleNamespace
from repair_agent.voice import transcribe


import pytest


@pytest.fixture
def fake_decoder(monkeypatch):
    monkeypatch.setattr("repair_agent.voice.decode_recording", lambda data: data)


def test_hindi_audio_adapter(fake_decoder):
    class Recognizer:
        def transcribe(self, stream, language, beam_size):
            assert stream == b"fixture"
            assert language == "hi" and beam_size == 2
            return iter([SimpleNamespace(text=" नीला "), SimpleNamespace(text=" गेट ")]), None

    assert transcribe(Recognizer(), b"fixture", "hi") == "नीला गेट"


def test_empty_audio_result(fake_decoder):
    model = SimpleNamespace(transcribe=lambda *args, **kwargs: (iter([]), None))
    assert transcribe(model, b"fixture", "en") == ""

def test_pcm_recording_resampled():
    import io
    import wave
    pytest.importorskip("av")
    from repair_agent.voice import decode_recording
    wav = io.BytesIO()
    with wave.open(wav, "wb") as out:
        out.setparams((1, 2, 22050, 0, "NONE", "NONE"))
        out.writeframes(bytes(44100))
    samples = decode_recording(wav.getvalue())
    assert samples.shape == (16000,)
    assert samples.dtype.name == "float32"
