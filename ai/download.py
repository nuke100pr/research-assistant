"""Download only the two reviewed model artifacts. Never execute model code."""

import hashlib
from pathlib import Path
from urllib.request import urlopen

BASE = "https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/main/"
FILES = {
    "onnx/model_quantized.onnx": (
        "model.onnx",
        "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
    ),
    "tokenizer.json": (
        "tokenizer.json",
        "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
    ),
}
if __name__ == "__main__":
    root = Path(".models")
    root.mkdir(exist_ok=True)
    for key, (name, digest) in FILES.items():
        with urlopen(BASE + key, timeout=90) as response:
            data = response.read(30_000_000)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Unexpected artifact checksum: " + name)
        (root / name).write_bytes(data)
        print("Verified", name)
