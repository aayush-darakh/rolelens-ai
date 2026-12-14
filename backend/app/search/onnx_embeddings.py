from collections.abc import Sequence
from pathlib import Path
from shutil import copyfile

from app.core.config import EMBEDDING_CACHE_DIR, EMBEDDING_MODEL_ID, EMBEDDING_MODEL_REVISION


def _model_file(filename: str) -> str:
    from huggingface_hub import hf_hub_download

    return hf_hub_download(
        EMBEDDING_MODEL_ID, filename, revision=EMBEDDING_MODEL_REVISION,
        cache_dir=EMBEDDING_CACHE_DIR, token=False,
    )


def _session_options():
    from onnxruntime import SessionOptions

    options = SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    return options


def prepare_onnx_artifacts(directory: Path) -> None:
    """Build the portable CPU execution graph before deployment."""
    from onnxruntime import GraphOptimizationLevel, InferenceSession

    directory.mkdir(parents=True, exist_ok=True)
    copyfile(_model_file("tokenizer.json"), directory / "tokenizer.json")
    options = _session_options()
    # Extended optimizations avoid the hardware-dependent layout optimizations.
    options.graph_optimization_level = GraphOptimizationLevel.ORT_ENABLE_EXTENDED
    options.optimized_model_filepath = str(directory / "model.ort")
    InferenceSession(_model_file("onnx/model.onnx"), options, providers=["CPUExecutionProvider"])


class OnnxMiniLM:
    """Use the full-precision export of the pinned Sentence Transformers encoder."""

    def __init__(self, artifact_dir: Path | None = None) -> None:
        from onnxruntime import GraphOptimizationLevel, InferenceSession
        from tokenizers import Tokenizer

        options = _session_options()
        if artifact_dir is None:
            tokenizer_path = _model_file("tokenizer.json")
            model_path = _model_file("onnx/model.onnx")
        else:
            tokenizer_path = str(artifact_dir / "tokenizer.json")
            model_path = str(artifact_dir / "model.ort")
            options.graph_optimization_level = GraphOptimizationLevel.ORT_DISABLE_ALL

        self.tokenizer = Tokenizer.from_file(tokenizer_path)
        # The pinned MiniLM Sentence Transformers configuration truncates to 256 tokens.
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self.session = InferenceSession(model_path, options, providers=["CPUExecutionProvider"])
        self.inputs = {item.name for item in self.session.get_inputs()}

    def encode(self, texts: Sequence[str], batch_size: int):
        import numpy as np

        batches = []
        for start in range(0, len(texts), batch_size):
            tokens = self.tokenizer.encode_batch(list(texts[start:start + batch_size]))
            data = {
                "input_ids": np.asarray([item.ids for item in tokens], dtype=np.int64),
                "attention_mask": np.asarray([item.attention_mask for item in tokens], dtype=np.int64),
                "token_type_ids": np.asarray([item.type_ids for item in tokens], dtype=np.int64),
            }
            [hidden] = self.session.run(["last_hidden_state"], {key: data[key] for key in self.inputs})
            mask = data["attention_mask"][..., None].astype(np.float32)
            pooled = (hidden * mask).sum(axis=1) / mask.sum(axis=1).clip(min=1)
            batches.append(pooled / np.linalg.norm(pooled, axis=1, keepdims=True))
        return np.concatenate(batches)
