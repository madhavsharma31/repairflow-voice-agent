"""Download the optional, verified multilingual E5 ONNX assets on request."""
import argparse
import hashlib
import json
from .embeddings import model_directory, file_state, READY_FILE, MODEL_FILE, TOKENIZER_FILE

REPO = "Xenova/multilingual-e5-small"
FILES = {
    MODEL_FILE: "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    TOKENIZER_FILE: "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}


def verify_assets(directory):
    for filename, digest in FILES.items():
        with (directory / filename).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != digest:
                raise ValueError(f"Checksum mismatch for {filename}. Check the model files before use.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    directory = model_directory()
    if not args.verify_only:
        from huggingface_hub import hf_hub_download
        for filename in FILES:
            hf_hub_download(REPO, filename, local_dir=directory)
    verify_assets(directory)
    from .rag import answer_with_evidence, allowed_topics, semantic_candidate, semantic_rank
    semantic_count = 0
    for question, expected in [
        ("Which hours are available for a technician visit?", "arrival"),
        ("What is the initial assessment charge?", "inspection"),
        ("Can I move my existing booking to another time?", "reschedule"),
        ("How long is the workmanship guarantee?", "warranty"),
        ("जांच का शुल्क कितना है?", "inspection"),
    ]:
        ranked = semantic_rank(question)
        allowed = allowed_topics(question)
        candidate = semantic_candidate(question, allowed)
        print(f"{expected} -> {ranked[0][0]} ({'semantic' if candidate else 'below acceptance threshold'}) | {ranked[:2]}")
        if expected not in allowed or ranked[0][0] != expected:
            raise RuntimeError(f"Embedding smoke test failed for {expected}")
        semantic_count += candidate is not None and candidate.metadata["id"] == expected
    _, topic, _ = answer_with_evidence("How much will the repair cost?")
    if topic is not None or semantic_count == 0:
        raise RuntimeError("Refusal check or semantic acceptance check failed.")
    (directory / READY_FILE).write_text(json.dumps({"source": REPO, "files": file_state(directory)}, indent=2),
                                        encoding="utf-8")
    print(f"Verified model assets, local inference and {semantic_count} semantic answers.")


if __name__ == "__main__":
    main()
