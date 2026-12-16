"""Isolated Python 3.10 UniMERNet ONNX worker."""

import hashlib
import json
import sys
from pathlib import Path

p = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(p.parent / "ocr_runtime"))
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps
from tokenizers import Tokenizer

for name, meta in json.loads((p / "manifest.json").read_text())["files"].items():
    if hashlib.sha256((p / name).read_bytes()).hexdigest() != meta["sha256"]:
        raise ValueError(name)


def session(name):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    return ort.InferenceSession(
        str(p / (name + "_model_quantized.onnx")),
        opts,
        providers=["CPUExecutionProvider"],
    )


encoder = session("encoder")
first = session("decoder")
next_token = session("decoder_with_past")
tok = Tokenizer.from_file(str(p / "tokenizer.json"))


def predict(path):
    im = ImageOps.pad(Image.open(path).convert("RGB"), (672, 192), color="white")
    x = np.asarray(im, dtype=np.float32) / 255
    x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    hidden = encoder.run(
        None, {"pixel_values": x.transpose(2, 0, 1)[None].astype("float32")}
    )[0]
    cache = {}
    ids = []
    token = 0
    for step in range(150):
        model = next_token if step else first
        feed = {"input_ids": np.array([[token]], dtype=np.int64)}
        if not step:
            feed["encoder_hidden_states"] = hidden
        else:
            feed.update(cache)
        results = model.run(None, feed)
        for node, arr in zip(model.get_outputs()[1:], results[1:]):
            cache[node.name.replace("present.", "past_key_values.")] = arr
        token = int(results[0][0, -1].argmax())
        if token == 2:
            break
        ids.append(token)
    else:
        raise ValueError("OCR exceeded token budget")
    return tok.decode(ids)


if sys.argv[2] == "--batch":
    for filename in sys.stdin:
        try:
            result = {"tex": predict(filename.strip())}
        except (OSError, ValueError) as exc:
            result = {"error": str(exc)}
        print(json.dumps(result), flush=True)
else:
    print(json.dumps(predict(sys.argv[2])))
