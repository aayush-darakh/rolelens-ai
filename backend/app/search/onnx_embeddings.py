from collections.abc import Sequence

from app.core.config import EMBEDDING_CACHE_DIR, EMBEDDING_MODEL_ID, EMBEDDING_MODEL_REVISION


class OnnxMiniLM:
    """Use the full-precision export of the pinned Sentence Transformers encoder."""

    def __init__(self) -> None:
        from huggingface_hub import hf_hub_download
        from onnxruntime import InferenceSession, SessionOptions
        from tokenizers import Tokenizer

        def model_file(filename: str) -> str:
            return hf_hub_download(
                EMBEDDING_MODEL_ID, filename, revision=EMBEDDING_MODEL_REVISION,
                cache_dir=EMBEDDING_CACHE_DIR, token=False,
            )

        self.tokenizer = Tokenizer.from_file(model_file("tokenizer.json"))
        # The pinned MiniLM Sentence Transformers configuration truncates to 256 tokens.
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        options = SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        self.session = InferenceSession(model_file("onnx/model.onnx"), options, providers=["CPUExecutionProvider"])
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
