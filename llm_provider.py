"""
llm_provider.py — select a nodus-llm provider from the environment.

Returns (chat, label): chat(system, user) -> str, and a "provider:model" label.
Returns (None, None) when no provider is configured, or nodus-llm or the provider's
SDK is missing, so the caller falls back to its deterministic mock.

Env (first match wins):
    ANTHROPIC_API_KEY -> anthropic   (pip install "nodus-llm[anthropic]>=0.3.0")
    OPENAI_API_KEY    -> openai      (pip install "nodus-llm[openai]")
    LLM_BASE_URL      -> compat      (local / OpenAI-compatible endpoint)
Optional: LLM_MODEL overrides the model id.
"""

import os
import sys


def get_chat():
    prov = key = model = base = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        prov, key, model = "anthropic", os.environ["ANTHROPIC_API_KEY"], os.environ.get("LLM_MODEL", "claude-opus-4-8")
    elif os.environ.get("OPENAI_API_KEY"):
        prov, key, model = "openai", os.environ["OPENAI_API_KEY"], os.environ.get("LLM_MODEL", "gpt-4o")
    elif os.environ.get("LLM_BASE_URL"):
        prov, key, model, base = "compat", os.environ.get("LLM_KEY", "not-needed"), os.environ.get("LLM_MODEL", "local-model"), os.environ["LLM_BASE_URL"]
    else:
        return None, None

    try:
        from nodus_llm.profile import CredentialProfile

        if prov == "anthropic":
            from nodus_llm.providers.anthropic import AnthropicProvider as P
        elif prov == "openai":
            from nodus_llm.providers.openai import OpenAIProvider as P
        else:
            from nodus_llm.providers.compat import OpenAICompatProvider as P
        provider = P(CredentialProfile(id="primary", provider=prov, api_key=key,
                                       model=model, base_url=base))
    except ImportError as exc:
        print(f"[llm] nodus-llm or provider SDK missing -> using mock: {exc}", file=sys.stderr)
        return None, None

    def chat(system: str, user: str) -> str:
        return provider.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            max_tokens=2048,
        )

    return chat, f"{prov}:{model}"
