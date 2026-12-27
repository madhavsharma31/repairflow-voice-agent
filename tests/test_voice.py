from types import SimpleNamespace
from repair_agent.voice import transcribe


def test_hindi_audio_adapter():
    class Recognizer:
        def transcribe(self, stream, language, beam_size):
            assert stream.read() == b"fixture"
            assert language == "hi" and beam_size == 2
            return iter([SimpleNamespace(text=" नीला "), SimpleNamespace(text=" गेट ")]), None

    assert transcribe(Recognizer(), b"fixture", "hi") == "नीला गेट"


def test_empty_audio_result():
    model = SimpleNamespace(transcribe=lambda *args, **kwargs: (iter([]), None))
    assert transcribe(model, b"fixture", "en") == ""
