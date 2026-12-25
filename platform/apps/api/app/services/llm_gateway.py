"""Zero-DB-Access LLM Gateway — Built-in metered, BYO-LLM (decrypted in memory only), or Local Ollama."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.core.config import Settings
from app.core.state import AppState


@dataclass
class LLMCallResult:
    text: str
    provider: str
    model: str
    mode: str  # builtin | byo_key | local_ollama | offline_heuristic
    input_tokens: int
    output_tokens: int


class LLMGateway:
    """Never receives DB connections, credentials, or unredacted raw customer rows."""

    def __init__(self, state: AppState) -> None:
        self.state = state
        self.settings: Settings = state.settings

    def resolve_workspace_llm(self, workspace_id: str) -> dict:
        cfg = self.state.llm_configs.get(workspace_id)
        if cfg:
            return cfg
        return {
            "mode": "builtin",
            "provider": self.settings.default_llm_provider,
            "model_name": self.settings.default_llm_model,
            "api_key_enc": None,
            "base_url": None,
        }

    def _decrypt_api_key_in_memory(self, cfg: dict, workspace_id: str) -> Optional[str]:
        if cfg["mode"] == "byo_key" and cfg.get("api_key_enc"):
            return self.state.cipher.decrypt(cfg["api_key_enc"], aad=workspace_id)
        if cfg["mode"] == "builtin":
            provider = cfg["provider"]
            return {
                "google": self.settings.google_api_key,
                "openai": self.settings.openai_api_key,
                "anthropic": self.settings.anthropic_api_key,
                "groq": self.settings.groq_api_key,
            }.get(provider) or None
        return None

    async def generate_narration(self, workspace_id: str, prompt: str, fallback_text: str) -> LLMCallResult:
        cfg = self.resolve_workspace_llm(workspace_id)
        mode = cfg["mode"]
        provider = cfg["provider"]
        model = cfg["model_name"]
        est_in = max(1, len(prompt) // 4)

        # Air-gapped local Ollama call
        if mode == "local_ollama":
            import httpx

            base = (cfg.get("base_url") or self.settings.ollama_base_url).rstrip("/")
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(
                        f"{base}/api/generate",
                        json={"model": model, "prompt": prompt, "stream": False},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    txt = str(data.get("response", "")).strip() or fallback_text
                    return LLMCallResult(txt, "ollama", model, "local_ollama", int(data.get("prompt_eval_count", est_in)), int(data.get("eval_count", max(1, len(txt) // 4))))
            except Exception:
                return LLMCallResult(fallback_text, "ollama", model, "offline_heuristic", 0, 0)

        api_key = self._decrypt_api_key_in_memory(cfg, workspace_id)
        if not api_key:
            # Deterministic local narration when no external LLM key is configured
            return LLMCallResult(
                text=fallback_text,
                provider=provider,
                model=model,
                mode="offline_heuristic",
                input_tokens=0,
                output_tokens=0,
            )

        # Real cloud provider calls (keys never logged or persisted in prompts)
        import httpx

        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                if provider == "openai":
                    resp = await client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {api_key}"},
                        json={"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 512},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    txt = data["choices"][0]["message"]["content"]
                    usage = data.get("usage", {})
                    return LLMCallResult(txt, provider, model, mode, int(usage.get("prompt_tokens", est_in)), int(usage.get("completion_tokens", len(txt) // 4)))

                if provider == "groq":
                    resp = await client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {api_key}"},
                        json={"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 512},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    txt = data["choices"][0]["message"]["content"]
                    usage = data.get("usage", {})
                    return LLMCallResult(txt, provider, model, mode, int(usage.get("prompt_tokens", est_in)), int(usage.get("completion_tokens", len(txt) // 4)))

                if provider == "google":
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
                    resp = await client.post(url, json={"contents": [{"parts": [{"text": prompt}]}]})
                    resp.raise_for_status()
                    data = resp.json()
                    txt = data["candidates"][0]["content"]["parts"][0]["text"]
                    usage = data.get("usageMetadata", {})
                    return LLMCallResult(txt, provider, model, mode, int(usage.get("promptTokenCount", est_in)), int(usage.get("candidatesTokenCount", len(txt) // 4)))
        except Exception:
            # Never leak API key or stack trace to user
            return LLMCallResult(fallback_text, provider, model, "offline_heuristic", 0, 0)

        return LLMCallResult(fallback_text, provider, model, "offline_heuristic", 0, 0)
