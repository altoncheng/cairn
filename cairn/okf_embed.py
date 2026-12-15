"""Turns text into vectors with a small local model, for optional vector search.

    from okf_embed import Embedder
    vecs = Embedder().embed(["how to assess a vendor"])   # float32 array, one row of 384 per text

The model is all-MiniLM-L6-v2 in ONNX form (Apache 2.0). Its folder comes from config
`search.vector_model` (default <data dir>/models/all-MiniLM-L6-v2) and must hold
`model.onnx` and `tokenizer.json` with the SHA-256 hashes below; docs/vectors.md says how
to fetch them once. This module never downloads anything and opens no network connection.

Optional: needs numpy, onnxruntime and tokenizers (Python 3.8+). Everything else in Cairn
works without them; `missing()` says what's absent so callers can fall back.
"""
import hashlib
import json
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

from okf_common import DATA_DIR  # noqa: E402
try:  # noqa: E402
    from okf_common import cfg
except ImportError:  # an older okf_common without config: every key takes its default
    def cfg(*keys):
        raise KeyError(keys[0])

MODEL_NAME = "all-MiniLM-L6-v2"
DIM = 384
MAX_TOKENS = 256
FILE_SHA256 = {
    "model.onnx": "4f148ba8ae9c2c7fbee4af2b132db8d06c6a6545b47fc83bbb98c3d22b8393e6",
    "tokenizer.json": "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
}
LIBRARIES = ("numpy", "onnxruntime", "tokenizers")
# Hashing a 90 MB model on every search would add a noticeable pause, so a check that
# passed is remembered by file size and modified time.
VERIFIED_FILE = os.path.join(DATA_DIR, "okf_model_verified.json")


class EmbedError(Exception):
    pass


def model_dir():
    try:
        configured = cfg("search", "vector_model")
    except (KeyError, TypeError):
        configured = ""
    return os.path.expanduser(configured) if configured else os.path.join(DATA_DIR, "models", MODEL_NAME)


def missing_libraries():
    out = []
    for name in LIBRARIES:
        try:
            __import__(name)
        except ImportError:
            out.append(name)
    return out


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _load_verified(verified_file):
    try:
        with open(verified_file) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def check_model(folder=None, verified_file=None):
    """Raise EmbedError naming what's wrong with the model folder; return the folder if fine."""
    folder = folder or model_dir()
    verified_file = verified_file or VERIFIED_FILE
    if not os.path.isdir(folder):
        raise EmbedError("no model folder at %s (see docs/vectors.md)" % folder)
    seen = _load_verified(verified_file)
    changed = False
    for name, want in sorted(FILE_SHA256.items()):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            raise EmbedError("model file missing: %s" % path)
        st = os.stat(path)
        stamp = "%d:%d" % (st.st_size, int(st.st_mtime))
        if seen.get(path) == [stamp, want]:
            continue
        got = _sha256(path)
        if got != want:
            raise EmbedError("model file %s has SHA-256 %s, expected %s" % (path, got, want))
        seen[path] = [stamp, want]
        changed = True
    if changed:
        try:
            os.makedirs(os.path.dirname(verified_file), exist_ok=True)
            with open(verified_file, "w") as f:
                json.dump(seen, f)
        except OSError:
            pass  # only a cache: the next run hashes again
    return folder


def missing(folder=None):
    """Why vectors can't run here, or "" if they can."""
    libs = missing_libraries()
    if libs:
        return "missing " + ", ".join(libs)
    try:
        check_model(folder)
    except EmbedError as e:
        return str(e)
    return ""


class Embedder(object):
    def __init__(self, folder=None):
        libs = missing_libraries()
        if libs:
            raise EmbedError("vector search needs %s (pip install %s)" % (", ".join(libs), " ".join(libs)))
        folder = check_model(folder)
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.np = np
        self.tokenizer = Tokenizer.from_file(os.path.join(folder, "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=MAX_TOKENS)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(os.path.join(folder, "model.onnx"), opts,
                                            providers=["CPUExecutionProvider"])

    def embed(self, texts, batch=32):
        np = self.np
        out = []
        for i in range(0, len(texts), batch):
            enc = self.tokenizer.encode_batch([t or " " for t in texts[i:i + batch]])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            hidden = self.session.run(None, {"input_ids": ids, "attention_mask": mask,
                                             "token_type_ids": np.zeros_like(ids)})[0]
            m = mask[:, :, None].astype(np.float32)
            pooled = (hidden * m).sum(1) / np.clip(m.sum(1), 1e-9, None)
            pooled /= np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)
            out.append(pooled.astype(np.float32))
        if not out:
            return np.zeros((0, DIM), dtype=np.float32)
        return np.concatenate(out)
