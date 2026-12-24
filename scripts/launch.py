"""Start the local demo with the selected isolated interpreter."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.request import urlopen
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]


def ensure_packages(structured=False):
    if sys.version_info[:2] != (3, 11) or sys.prefix == sys.base_prefix:
        raise SystemExit("Hãy dùng môi trường ảo Python 3.11.")
    files = ["requirements.txt", "requirements-catalog.txt", "constraints-demo.txt"]
    if structured:
        files.append("requirements-structured.txt")
    key = hashlib.sha256(b"".join(Path(name).read_bytes() for name in files)).hexdigest()
    marker = Path(sys.prefix) / ".dr-installed"
    if not marker.exists() or marker.read_text() != key:
        install = [sys.executable, "-m", "pip", "install"]
        subprocess.run(install + ["torch==2.15.0+cpu", "--index-url", "https://download.pytorch.org/whl/cpu"], check=True)
        subprocess.run(install + ["-r", files[-1] if structured else files[0], "-c", files[2]], check=True)
        subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
        marker.write_text(key)


def models():
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=4) as response:
        return {item["name"] for item in json.load(response)["models"]}


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--structured", action="store_true", help="Bật tab Nghiên cứu và dịch vụ Docker")
    parser.add_argument("--port", type=int, default=8501)
    args = parser.parse_args()
    ensure_packages(args.structured)
    if args.structured:
        if not Path(".env").is_file():
            raise SystemExit("Chưa cấu hình kho nghiên cứu. Xem docs/STRUCTURED_SEARCH.md.")
        os.environ["RETRIEVAL_MODE"] = "structured"
        subprocess.run(["docker", "compose", "up", "-d", "--wait", "postgres"], check=True)
        for service in ("qdrant","neo4j"):
            if subprocess.call(["docker","compose","up","-d","--wait",service]):
                print(f"{service} chưa sẵn sàng. Ứng dụng sẽ dùng các nguồn còn lại.")
        sys.path.insert(0, str(ROOT))
        from src.structured.api import health
        print("Trạng thái kho", health())
    ollama = shutil.which("ollama")
    if not ollama:
        raise SystemExit("Cài Ollama rồi mở lại terminal.")
    try:
        available = models()
    except URLError:
        subprocess.Popen([ollama, "serve"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(30):
            time.sleep(1)
            try:
                available = models()
                break
            except URLError:
                continue
        else:
            raise SystemExit("Không kết nối được Ollama trên máy.")
    if "qwen3.5:4b" not in available:
        subprocess.run([ollama, "pull", "qwen3.5:4b"], check=True)
    from huggingface_hub import snapshot_download
    model = "intfloat/multilingual-e5-small"
    rev = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
    try:
        path = Path(snapshot_download(model, local_files_only=True))
    except OSError:
        path = None
    if not path or path.name != rev or not (path / "model.safetensors").exists():
        snapshot_download(model, allow_patterns=["*.json", "*.safetensors", "*.model", "*.txt"])
        if Path(snapshot_download(model, local_files_only=True)).name != rev:
            raise SystemExit("Phiên bản E5 đã thay đổi. Kiểm tra snapshot trước khi dùng chỉ mục.")
    for name in ("data/catalog/v1/catalog.sqlite", "data/corpus/index/v1/search.sqlite"):
        if not Path(name).is_file():
            print(f"Thiếu {name}. Xem docs/RUNBOOK.md để khôi phục kho. Vẫn có thể dùng Hỏi PDF.")
    print("Ollama và E5 đã sẵn sàng.", flush=True)
    if not args.check:
        raise SystemExit(subprocess.call([sys.executable, "-m", "streamlit", "run", "app.py",
                         "--server.address", "127.0.0.1", "--server.port", str(args.port)]))


if __name__ == "__main__":
    main()
