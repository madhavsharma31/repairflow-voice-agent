"""Optional CPU-only multilingual E5 embeddings. No network at inference time."""
from pathlib import Path
import os
import json

ROOT = Path(__file__).resolve().parent.parent
MODEL_FILE = "onnx/model_quantized.onnx"
TOKENIZER_FILE = "tokenizer.json"
READY_FILE = ".verified.json"


def model_directory():
    return Path(os.getenv("REPAIRFLOW_EMBEDDINGS_DIR", str(ROOT / "models" / "e5-small"))).resolve()


def model_available():
    root = model_directory()
    return all((root / filename).is_file() for filename in (MODEL_FILE, TOKENIZER_FILE))


def file_state(directory):
    result = {}
    for filename in (MODEL_FILE, TOKENIZER_FILE):
        info = (Path(directory) / filename).stat()
        result[filename] = {"size": info.st_size, "mtime_ns": info.st_mtime_ns}
    return result


def model_ready():
    try:
        directory = model_directory()
        marker = json.loads((directory / READY_FILE).read_text(encoding="utf-8"))
        return marker["files"] == file_state(directory)
    except (OSError, KeyError, ValueError, TypeError):
        return False


class LocalE5:
    def __init__(self, directory):
        from tokenizers import Tokenizer
        import onnxruntime as ort
        directory = Path(directory)
        self.tokenizer = Tokenizer.from_file(str(directory / TOKENIZER_FILE))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>"), pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(directory / MODEL_FILE), sess_options=options,
                                           providers=["CPUExecutionProvider"])

    def encode(self, texts, *, prefix):
        import numpy as np
        tokens = self.tokenizer.encode_batch([f"{prefix}: {text}" for text in texts])
        ids = np.asarray([item.ids for item in tokens], dtype=np.int64)
        mask = np.asarray([item.attention_mask for item in tokens], dtype=np.int64)
        candidates = {"input_ids": ids, "attention_mask": mask,
                      "token_type_ids": np.asarray([item.type_ids for item in tokens], dtype=np.int64)}
        inputs = {meta.name: candidates[meta.name].astype(np.int32 if meta.type == "tensor(int32)" else np.int64)
                  for meta in self.session.get_inputs()}
        features = self.session.run(None, inputs)
        hidden = next((value for value in features if value.ndim == 3), None)
        if hidden is None:
            raise ValueError("Expected token-level embeddings from the local E5 model")
        pooled = (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        if not np.isfinite(pooled).all() or (norms <= 0).any():
            raise ValueError("Invalid local embedding")
        return (pooled / norms).astype(np.float32)
