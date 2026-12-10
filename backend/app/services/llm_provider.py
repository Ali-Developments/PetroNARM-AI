import contextlib
import contextvars
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_REQ_BYOK_API_KEY: contextvars.ContextVar[str] = contextvars.ContextVar("petronarm_req_byok_key", default="")
_REQ_KEY_MODE: contextvars.ContextVar[str] = contextvars.ContextVar("petronarm_req_key_mode", default="default")


@contextlib.contextmanager
def use_request_provider_credentials(api_key: Optional[str] = None, key_mode: Optional[str] = None):
    """
    Request-scoped ephemeral BYOK credential context.
    Never persists, logs, or leaks user-supplied API keys across requests or into LangSmith.
    """
    clean_mode = (key_mode or "default").strip().lower()
    if clean_mode not in ("default", "byok"):
        clean_mode = "default"
    clean_key = (api_key or "").strip() if clean_mode == "byok" else ""
    t_key = _REQ_BYOK_API_KEY.set(clean_key)
    t_mode = _REQ_KEY_MODE.set(clean_mode)
    try:
        yield
    finally:
        _REQ_BYOK_API_KEY.reset(t_key)
        _REQ_KEY_MODE.reset(t_mode)

from dotenv import load_dotenv
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult

SUPPORTED_PROVIDERS = {"groq", "openrouter", "karnak", "petronarm", "ollama", "default"}

DEFAULT_MODELS = {
    "groq": "openai/gpt-oss-120b",
    "openrouter": "meta-llama/llama-3.3-70b-instruct",
    "karnak": os.getenv("KARNAK_MODEL", "karnak-6b"),
    "petronarm": os.getenv("PETRONARM_MODEL", "petronarm:pilot"),
    "ollama": os.getenv("KARNAK_MODEL", "karnak-6b"),
}


class ModalChatModel(BaseChatModel):
    """
    Lightweight LangChain BaseChatModel adapter for authenticated Modal GPU
    inference endpoints serving GGUF models (Karnak 6B Base / PetroNARM 6B Pilot).

    Preserves native chat templates on the GPU worker and surfaces real measured
    telemetry (prompt_tokens, completion_tokens, eval_duration, model_load_ms, cold_start).
    """

    endpoint_url: str
    model_name: str
    auth_token: str = ""
    temperature: float = 0.2
    max_tokens: int = 1024
    timeout_seconds: float = 180.0

    @property
    def _llm_type(self) -> str:
        return "modal-gpu-chat"

    def _convert_messages(self, messages: List[BaseMessage]) -> List[Dict[str, str]]:
        converted: List[Dict[str, str]] = []
        for msg in messages:
            if isinstance(msg, SystemMessage):
                role = "system"
            elif isinstance(msg, AIMessage):
                role = "assistant"
            elif isinstance(msg, HumanMessage):
                role = "user"
            else:
                role = "user"
            content = msg.content if isinstance(msg.content, str) else str(msg.content)
            converted.append({"role": role, "content": content})
        return converted

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        import httpx

        url = self.endpoint_url.rstrip("/")
        if "modal.run" not in url and not url.endswith("/v1/chat/completions") and not url.endswith("/chat"):
            url = f"{url}/v1/chat/completions"

        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"

        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": self._convert_messages(messages),
            "temperature": kwargs.get("temperature", self.temperature),
            "max_tokens": kwargs.get("max_tokens", self.max_tokens),
        }
        if stop:
            payload["stop"] = stop

        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"Modal GPU inference timed out after {int(self.timeout_seconds)}s for model '{self.model_name}'."
            ) from exc
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"Modal GPU endpoint unreachable for model '{self.model_name}': {str(exc)}"
            ) from exc

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        if resp.status_code == 401 or resp.status_code == 403:
            raise RuntimeError(
                f"Modal GPU endpoint rejected authentication (HTTP {resp.status_code}) for '{self.model_name}'. "
                "Verify MODAL_AUTH_TOKEN on the backend."
            )
        if resp.status_code >= 400:
            detail = resp.text[:300]
            raise RuntimeError(
                f"Modal GPU endpoint error (HTTP {resp.status_code}) for '{self.model_name}': {detail}"
            )

        data = resp.json()
        choices = data.get("choices") or []
        content = ""
        if choices and isinstance(choices[0], dict):
            msg_obj = choices[0].get("message") or {}
            content = msg_obj.get("content", "")
        elif "content" in data:
            content = str(data.get("content", ""))

        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        timings = data.get("timings") or {}

        eval_ms = timings.get("predicted_ms")
        eval_duration_ns = int(eval_ms * 1_000_000) if isinstance(eval_ms, (int, float)) and eval_ms > 0 else None

        response_metadata: Dict[str, Any] = {
            "model_name": data.get("model") or self.model_name,
            "provider_transport": "modal_gpu",
            "end_to_end_ms": elapsed_ms,
            "eval_count": completion_tokens,
            "prompt_eval_count": prompt_tokens,
            "model_load_ms": timings.get("model_load_ms"),
            "cold_start": timings.get("cold_start"),
            "tokens_per_second": timings.get("predicted_per_second"),
        }
        if eval_duration_ns is not None:
            response_metadata["eval_duration"] = eval_duration_ns

        usage_metadata = {
            "input_tokens": prompt_tokens,
            "output_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        }

        ai_msg = AIMessage(
            content=content,
            response_metadata=response_metadata,
            usage_metadata=usage_metadata,
        )
        return ChatResult(generations=[ChatGeneration(message=ai_msg)])


def _ensure_env():
    """Ensure environment variables from backend .env are loaded without OS-specific paths."""
    if not os.getenv("GROQ_API_KEY") and not os.getenv("OPENROUTER_API_KEY"):
        backend_env = Path(__file__).resolve().parents[2] / ".env"
        if backend_env.is_file():
            load_dotenv(dotenv_path=backend_env, override=False)
            return
        current = Path(__file__).resolve().parent
        for _ in range(6):
            candidate = current / "Coding" / ".env"
            if candidate.is_file():
                load_dotenv(dotenv_path=candidate, override=False)
                return
            current = current.parent


def normalize_provider(provider: Optional[str]) -> Optional[str]:
    """Normalize and validate provider name."""
    if not provider:
        return None
    p = provider.strip().lower()
    if p in ("", "default", "none"):
        return None
    if p not in ("groq", "openrouter", "karnak", "petronarm", "ollama"):
        raise ValueError(
            f"Unsupported LLM provider '{provider}'. Supported providers are: 'groq', 'openrouter', 'karnak', 'petronarm', 'ollama', 'default'."
        )
    return p


def get_llm(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.2,
) -> Tuple[Optional[BaseChatModel], Optional[str], Optional[str]]:
    """
    Factory function to instantiate and return the requested chat model.

    Returns:
        Tuple of (llm_instance_or_none, normalized_provider, resolved_model_name)
    """
    norm_provider = normalize_provider(provider)
    if not norm_provider:
        return None, "default", "deterministic-rules"

    _ensure_env()

    if norm_provider == "groq":
        key_mode = _REQ_KEY_MODE.get()
        if key_mode == "byok":
            api_key = _REQ_BYOK_API_KEY.get()
            if not api_key:
                raise ValueError(
                    "Personal API key mode (BYOK) is selected for Groq, but no API key was provided. "
                    "Enter your Groq API key in AI Provider Settings or switch to Default Provider Key."
                )
        else:
            api_key = os.getenv("GROQ_API_KEY")
            if not api_key or not api_key.strip():
                raise ValueError(
                    "Default GROQ_API_KEY is not configured on the server. "
                    "You can supply your own Groq API key in AI Provider Settings."
                )
        model_name = model.strip() if model and model.strip() else DEFAULT_MODELS["groq"]
        try:
            from langchain_groq import ChatGroq

            llm = ChatGroq(
                model=model_name,
                api_key=api_key.strip().strip('"').strip("'"),
                temperature=temperature,
                max_tokens=int(os.getenv("MAX_OUTPUT_TOKENS", "1024")),
            )
            return llm, "groq", model_name
        except Exception as e:
            raise RuntimeError(f"Failed to initialize Groq model '{model_name}': {str(e)}")

    elif norm_provider == "openrouter":
        key_mode = _REQ_KEY_MODE.get()
        if key_mode == "byok":
            api_key = _REQ_BYOK_API_KEY.get()
            if not api_key:
                raise ValueError(
                    "Personal API key mode (BYOK) is selected for OpenRouter, but no API key was provided. "
                    "Enter your OpenRouter API key in AI Provider Settings or switch to Default Provider Key."
                )
        else:
            api_key = os.getenv("OPENROUTER_API_KEY")
            if not api_key or not api_key.strip():
                raise ValueError(
                    "Default OPENROUTER_API_KEY is not configured on the server. "
                    "You can supply your own OpenRouter API key in AI Provider Settings."
                )
        model_name = model.strip() if model and model.strip() else DEFAULT_MODELS["openrouter"]
        try:
            from langchain_openrouter import ChatOpenRouter

            llm = ChatOpenRouter(
                model=model_name,
                api_key=api_key.strip().strip('"').strip("'"),
                temperature=temperature,
                max_tokens=int(os.getenv("MAX_OUTPUT_TOKENS", "1024")),
            )
            return llm, "openrouter", model_name
        except Exception as e:
            raise RuntimeError(f"Failed to initialize OpenRouter model '{model_name}': {str(e)}")

    elif norm_provider in ("karnak", "petronarm", "ollama"):
        if norm_provider == "petronarm":
            env_default = os.getenv("PETRONARM_MODEL", "petronarm:pilot").strip()
            modal_url = os.getenv("PETRONARM_INFERENCE_URL", "").strip()
        else:
            env_default = os.getenv("KARNAK_MODEL", "karnak-6b").strip()
            modal_url = os.getenv("KARNAK_INFERENCE_URL", "").strip()

        model_name = model.strip() if model and model.strip() else env_default

        # Cloud GPU path (Modal) when configured
        if modal_url:
            modal_token = os.getenv("MODAL_AUTH_TOKEN", "").strip()
            llm = ModalChatModel(
                endpoint_url=modal_url,
                model_name=model_name,
                auth_token=modal_token,
                temperature=temperature,
            )
            return llm, norm_provider, model_name

        # In production without Modal URL, fail clearly instead of probing localhost
        deployment_env = os.getenv("DEPLOYMENT_ENV", "development").strip().lower()
        if deployment_env == "production":
            env_var = "PETRONARM_INFERENCE_URL" if norm_provider == "petronarm" else "KARNAK_INFERENCE_URL"
            raise RuntimeError(
                f"Cloud GPU inference endpoint ({env_var}) is not configured for '{norm_provider}'. "
                "Deploy the Modal GPU service and set the backend environment variable."
            )

        # Local development path (Ollama)
        base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
        try:
            import httpx

            resp = httpx.get(f"{base_url}/api/tags", timeout=3.0)
            resp.raise_for_status()
            available_models = [m.get("name", "") for m in resp.json().get("models", [])]
            if not any(m == model_name or m.split(":")[0] == model_name for m in available_models):
                raise RuntimeError(
                    f"Local model '{model_name}' is not installed in Ollama ({base_url}). "
                    f"Available models: {', '.join(available_models) if available_models else 'none'}"
                )
        except httpx.HTTPError as e:
            raise RuntimeError(
                f"Local Ollama inference server is unreachable at {base_url}: {str(e)}. "
                "Start Ollama locally or configure cloud GPU inference."
            )
        try:
            from langchain_ollama import ChatOllama

            llm = ChatOllama(
                model=model_name,
                base_url=base_url,
                temperature=temperature,
            )
            return llm, norm_provider, model_name
        except Exception as e:
            raise RuntimeError(f"Failed to initialize local Karnak/Ollama model '{model_name}': {str(e)}")

    return None, "default", "deterministic-rules"
