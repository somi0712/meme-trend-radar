"""탐색에 쓰는 한국어 문장 임베딩 모델 후보. 실행할 때마다 문서를 다시 인코딩한다(캐시 없음)."""
import gc

import numpy as np

EMBEDDERS = {
    "ko-sroberta": ("jhgan/ko-sroberta-multitask", ""),
    "KR-SBERT": ("snunlp/KR-SBERT-V40K-klueNLI-augSTS", ""),
    "KoSimCSE": ("BM-K/KoSimCSE-roberta-multitask", ""),
    "e5-base": ("intfloat/multilingual-e5-base", "query: "),
    "bge-m3": ("BAAI/bge-m3", ""),
}
BASE = "ko-sroberta"      # 과제#2 기준선 모델


def load(name, device=None):
    import torch
    from sentence_transformers import SentenceTransformer
    model_id, prefix = EMBEDDERS[name]
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    model = SentenceTransformer(model_id, device=device)
    model.max_seq_length = min(model.max_seq_length or 256, 256)
    return model, prefix


def encode(name, texts, model=None, batch_size=128):
    own = model is None
    if own:
        model = load(name)
    st, prefix = model
    out = st.encode([prefix + t for t in texts], batch_size=batch_size, normalize_embeddings=True,
                    show_progress_bar=False).astype("float32")
    if own:
        free(st)
    return out


def free(*objects):
    import torch
    del objects
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
