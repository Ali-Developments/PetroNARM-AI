"""
PetroNARM AI — Modal On-Demand GPU Inference Service (Prebuilt CUDA llama-server)
Serves two GGUF Q4_K_M models independently on scale-to-zero Nvidia T4 GPUs:
  1. Karnak 6B v1.0 Base (Applied-Innovation-Center/Karnak-6B-v1.0, Apache 2.0)
  2. PetroNARM 6B Pilot (Fine-Tuned QLoRA, private artifact)

Runtime:
  - Uses official prebuilt `ghcr.io/ggml-org/llama.cpp:server-cuda` (zero compile time).
  - Preserves native ChatML template, stop tokens (<|im_end|>, <|endoftext|>),
    and returns real measured prompt_tokens, completion_tokens, predicted_ms,
    predicted_per_second, model_load_ms, and cold_start telemetry.
  - Every endpoint requires `Authorization: Bearer <MODAL_AUTH_TOKEN>` via
    Modal Secret `petronarm-modal-auth`.
"""

import hmac
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import modal

APP_NAME = "petronarm-llm-gpu"
VOLUME_NAME = "petronarm-models"
SECRET_NAME = "petronarm-modal-auth"

KARNAK_GGUF_PATH = "/models/Karnak-6B-v1.0.Q4_K_M.gguf"
PETRONARM_GGUF_PATH = "/models/PetroNarm-6B-Pilot-Q4_K_M.gguf"
PETRONARM_EXPECTED_SHA256 = "1f7801246ee3a4d27ad01d0cbf7cea537cb2336e8a57697355b9dec31f84a9b2"

DEFAULT_SYSTEM_PROMPT = (
    "You are PetroNarm AI, an engineering copilot specialized in produced-water analysis "
    "and treatment. Respond in the user's language, using natural Egyptian Arabic when "
    "requested. Preserve engineering terminology, numerical values, units, module identifiers, "
    "and warnings. Ground your answers in the supplied engineering context. Do not invent "
    "measurements, model outputs, treatment recommendations, or experimental results. "
    "Clearly communicate uncertainty and missing information."
)

app = modal.App(APP_NAME)
models_vol = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)
auth_secret = modal.Secret.from_name(SECRET_NAME)

# Official prebuilt llama-server image (CPU by default so zero credit card is needed on Modal Starter;
# set MODAL_USE_GPU=1 after adding a payment method on Modal to switch to CUDA T4 GPU).
USE_GPU = os.getenv("MODAL_USE_GPU", "0").strip() in ("1", "true", "yes")
BASE_IMAGE_TAG = "ghcr.io/ggml-org/llama.cpp:server-cuda" if USE_GPU else "ghcr.io/ggml-org/llama.cpp:server"
gpu_image = (
    modal.Image.from_registry(BASE_IMAGE_TAG, add_python="3.11")
    .entrypoint([])
    .pip_install(
        "fastapi[standard]>=0.115.0",
        "httpx>=0.27.0",
        "huggingface_hub>=0.25.0",
        "gdown>=5.2.0",
        "psutil>=6.0.0",
    )
)

with gpu_image.imports():
    import httpx
    from fastapi import HTTPException, Request


@app.function(
    image=gpu_image,
    volumes={"/models": models_vol},
    timeout=1800,
)
def download_karnak_base():
    """One-time download of Karnak 6B v1.0 Q4_K_M GGUF into the private Modal Volume."""
    from huggingface_hub import hf_hub_download

    target = Path(KARNAK_GGUF_PATH)
    if target.exists() and target.stat().st_size > 1_000_000_000:
        print(f"Karnak GGUF already cached at {target} ({target.stat().st_size} bytes)")
        return str(target)

    downloaded = hf_hub_download(
        repo_id="mradermacher/Karnak-6B-v1.0-GGUF",
        filename="Karnak-6B-v1.0.Q4_K_M.gguf",
        local_dir="/models",
    )
    models_vol.commit()
    print(f"Downloaded and committed Karnak GGUF: {downloaded}")
    return downloaded


@app.function(
    image=gpu_image,
    volumes={"/models": models_vol},
    timeout=1800,
)
def download_petronarm_from_gdrive(
    file_id: str = "1iQEyhW680IHr0xEGUpUYOddKyNJzWkMa",
    gdrive_access_token: str = "",
):
    """Cloud-to-cloud transfer of private PetroNARM 6B GGUF from Google Drive into private Modal Volume with SHA-256 verification."""
    import hashlib
    import gdown

    target = Path(PETRONARM_GGUF_PATH)
    if target.exists() and target.stat().st_size == 3664677952:
        h = hashlib.sha256()
        with open(target, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        if h.hexdigest() == PETRONARM_EXPECTED_SHA256:
            print(f"PetroNARM GGUF already cached and SHA-256 verified at {target}")
            return {"status": "cached", "sha256": PETRONARM_EXPECTED_SHA256, "bytes": target.stat().st_size}

    tmp_path = "/models/PetroNarm-6B-Pilot-Q4_K_M.gguf.part"
    if Path(tmp_path).exists():
        Path(tmp_path).unlink()

    if gdrive_access_token.strip():
        url = f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media"
        headers = {"Authorization": f"Bearer {gdrive_access_token.strip()}"}
        with httpx.Client(timeout=1800.0, follow_redirects=True) as client:
            with client.stream("GET", url, headers=headers) as resp:
                resp.raise_for_status()
                with open(tmp_path, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=4 * 1024 * 1024):
                        f.write(chunk)
    else:
        out = gdown.download(id=file_id, output=tmp_path, quiet=False)
        if not out or not Path(tmp_path).is_file():
            raise RuntimeError(
                "Google Drive download did not produce a file. Pass an authorized OAuth access token via --gdrive-access-token."
            )

    size = Path(tmp_path).stat().st_size
    if size < 1_000_000_000:
        preview = Path(tmp_path).read_bytes()[:300]
        Path(tmp_path).unlink(missing_ok=True)
        raise RuntimeError(
            f"Google Drive returned a small file ({size} bytes), likely an auth/HTML gate instead of the GGUF. Preview: {preview!r}"
        )

    h = hashlib.sha256()
    with open(tmp_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    digest = h.hexdigest()
    if digest != PETRONARM_EXPECTED_SHA256:
        Path(tmp_path).unlink(missing_ok=True)
        raise RuntimeError(f"SHA-256 verification FAILED! Expected {PETRONARM_EXPECTED_SHA256}, got {digest}")

    Path(tmp_path).rename(target)
    models_vol.commit()
    print(f"Cloud-to-cloud transfer succeeded! Verified SHA-256={digest}, bytes={size}")
    return {"status": "downloaded", "sha256": digest, "bytes": size}


@app.function(
    image=gpu_image,
    volumes={"/models": models_vol},
    timeout=1800,
)
def download_petronarm_from_hf(repo_id: str, hf_token: str = ""):
    """One-time datacenter-speed download of private PetroNARM 6B GGUF from HF into Modal Volume."""
    import hashlib
    from huggingface_hub import hf_hub_download

    target = Path(PETRONARM_GGUF_PATH)
    if target.exists() and target.stat().st_size == 3664677952:
        print(f"PetroNARM GGUF already cached at {target}")
        return str(target)

    downloaded = hf_hub_download(
        repo_id=repo_id,
        filename="PetroNarm-6B-Pilot-Q4_K_M.gguf",
        local_dir="/models",
        token=hf_token or None,
    )
    h = hashlib.sha256()
    with open(downloaded, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    digest = h.hexdigest()
    assert digest == PETRONARM_EXPECTED_SHA256, f"SHA-256 mismatch: {digest}"
    models_vol.commit()
    print(f"Downloaded, verified SHA-256, and committed PetroNARM GGUF: {downloaded}")
    return downloaded


def _verify_bearer(auth_header: Optional[str]) -> bool:
    expected = os.getenv("MODAL_AUTH_TOKEN", "").strip()
    if not expected:
        return False
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return False
    provided = auth_header[7:].strip()
    return hmac.compare_digest(provided, expected)


def _start_llama_server(model_path: str, port: int = 8081) -> tuple[subprocess.Popen, float]:
    if not Path(model_path).is_file():
        raise FileNotFoundError(f"Model GGUF not found in Modal Volume at {model_path}")

    t0 = time.perf_counter()
    ngl = "99" if USE_GPU else "0"
    cmd = [
        "/app/llama-server",
        "-m", model_path,
        "--host", "127.0.0.1",
        "--port", str(port),
        "-ngl", ngl,
        "-c", "4096",
        "--chat-template", "chatml",
    ]
    if not USE_GPU:
        cmd.extend(["-t", "4"])
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    deadline = time.time() + 120
    while time.time() < deadline:
        if proc.poll() is not None:
            out = proc.stdout.read().decode("utf-8", errors="replace") if proc.stdout else ""
            raise RuntimeError(f"llama-server exited early ({proc.returncode}): {out[-600:]}")
        try:
            r = httpx.get(f"http://127.0.0.1:{port}/health", timeout=2.0)
            if r.status_code == 200:
                return proc, (time.perf_counter() - t0) * 1000.0
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError("llama-server did not become healthy within 120s")


def _proxy_chat(port: int, model_id: str, body: Dict[str, Any], model_load_ms: float, was_cold: bool) -> Dict[str, Any]:
    messages: List[Dict[str, str]] = body.get("messages") or []
    if not messages or messages[0].get("role") != "system":
        messages = [{"role": "system", "content": DEFAULT_SYSTEM_PROMPT}] + messages

    payload = {
        "model": model_id,
        "messages": messages,
        "temperature": float(body.get("temperature", 0.2)),
        "max_tokens": min(int(body.get("max_tokens", 1024)), 2048),
        "stop": body.get("stop") or ["<|im_end|>", "<|endoftext|>"],
    }
    t0 = time.perf_counter()
    resp = httpx.post(f"http://127.0.0.1:{port}/v1/chat/completions", json=payload, timeout=180.0)
    resp.raise_for_status()
    data = resp.json()
    wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    timings = data.get("timings") or {}
    usage = data.get("usage") or {}
    completion_tokens = int(usage.get("completion_tokens") or timings.get("predicted_n") or 0)
    predicted_ms = float(timings.get("predicted_ms") or wall_ms)
    tps = float(timings.get("predicted_per_second") or (round(completion_tokens / (predicted_ms / 1000.0), 2) if predicted_ms > 0 else 0.0))

    import psutil
    proc_rss_mb = 0.0
    try:
        for proc in psutil.process_iter(["name", "memory_info"]):
            if "llama-server" in (proc.info.get("name") or "").lower():
                proc_rss_mb += proc.info["memory_info"].rss / (1024 * 1024)
        proc_rss_mb += psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    except Exception:
        pass

    data["model"] = model_id
    data["timings"] = {
        "predicted_ms": round(predicted_ms, 2),
        "predicted_per_second": round(tps, 2),
        "model_load_ms": round(model_load_ms, 2),
        "cold_start": was_cold,
        "container_rss_mb": round(proc_rss_mb, 1),
    }
    return data


@app.cls(
    gpu="T4" if USE_GPU else None,
    cpu=4.0,
    memory=6144,
    image=gpu_image,
    volumes={"/models": models_vol},
    secrets=[auth_secret],
    scaledown_window=120,
    max_containers=1,
    timeout=300,
)
class KarnakWorker:
    @modal.enter()
    def load_model(self):
        self.proc, self.model_load_ms = _start_llama_server(KARNAK_GGUF_PATH, port=8081)
        self.first_request = True

    @modal.exit()
    def stop_model(self):
        if getattr(self, "proc", None):
            self.proc.terminate()

    @modal.fastapi_endpoint(method="POST", docs=False)
    def chat(self, body: Dict[str, Any], request: "Request"):
        if not _verify_bearer(request.headers.get("authorization")):
            raise HTTPException(status_code=401, detail="Unauthorized Modal GPU access.")
        cold = self.first_request
        self.first_request = False
        return _proxy_chat(8081, "karnak-6b", body, self.model_load_ms, cold)


@app.cls(
    gpu="T4" if USE_GPU else None,
    cpu=4.0,
    memory=6144,
    image=gpu_image,
    volumes={"/models": models_vol},
    secrets=[auth_secret],
    scaledown_window=120,
    max_containers=1,
    timeout=300,
)
class PetroNarmWorker:
    @modal.enter()
    def load_model(self):
        self.proc, self.model_load_ms = _start_llama_server(PETRONARM_GGUF_PATH, port=8082)
        self.first_request = True

    @modal.exit()
    def stop_model(self):
        if getattr(self, "proc", None):
            self.proc.terminate()

    @modal.fastapi_endpoint(method="POST", docs=False)
    def chat(self, body: Dict[str, Any], request: "Request"):
        if not _verify_bearer(request.headers.get("authorization")):
            raise HTTPException(status_code=401, detail="Unauthorized Modal GPU access.")
        cold = self.first_request
        self.first_request = False
        return _proxy_chat(8082, "petronarm:pilot", body, self.model_load_ms, cold)
