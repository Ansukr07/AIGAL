"""Runtime configuration for Groq-hosted chat models."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time

from crewai import LLM

GROQ_QWEN_MODEL = "groq/qwen/qwen3.8-27b"
GROQ_GPT_OSS_MODEL = "groq/openai/gpt-oss-120b"

# The Drafting crew keeps GPT-OSS 120B; every other agent runs on Qwen 3.8.
DRAFTING_AGENT = "drafting"

logger = logging.getLogger("aigal.llm")


def agent_model(agent: str | None = None) -> str:
    """Model id for one agent.

    Drafting defaults to GPT-OSS 120B; every other agent defaults to Qwen 3.8.
    Override with ``LEGAL_AI_DRAFTING_MODEL`` and ``LEGAL_AI_MODEL``.
    """
    if (agent or "").strip().lower() == DRAFTING_AGENT:
        return os.environ.get("LEGAL_AI_DRAFTING_MODEL", GROQ_GPT_OSS_MODEL)
    return os.environ.get("LEGAL_AI_MODEL", GROQ_QWEN_MODEL)


_RATE_LIMIT_MARKERS = (
    "rate limit",
    "ratelimit",
    "429",
    "too many requests",
    "tokens per minute",
    "token per minute",
    "otpm",
    "tpm",
)


def _patch_litellm_cache_breakpoint() -> None:
    """Workaround for a CrewAI 1.15 bug; remove once fixed upstream.

    CrewAI marks stable prompt prefixes with an internal ``cache_breakpoint``
    flag. The native adapters strip it before sending, but the litellm-backed
    ``LLM._format_messages_for_provider`` does not, so providers such as Groq
    receive the unknown property and reject the request with a 400
    ("property 'cache_breakpoint' is unsupported").
    """
    from crewai.llm import LLM as CrewaiLLM
    from crewai.llms.cache import CACHE_BREAKPOINT_KEY

    if getattr(CrewaiLLM, "_aigal_cache_patch", False):
        return

    original = CrewaiLLM._format_messages_for_provider

    def patched(self, messages):  # type: ignore[no-untyped-def]
        cleaned = [
            {k: v for k, v in msg.items() if k != CACHE_BREAKPOINT_KEY}
            if isinstance(msg, dict)
            else msg
            for msg in (messages or [])
        ]
        return original(self, cleaned)  # type: ignore[no-any-return]

    CrewaiLLM._format_messages_for_provider = patched  # type: ignore[method-assign]
    CrewaiLLM._aigal_cache_patch = True  # type: ignore[attr-defined]


def _is_rate_limit_error(error: BaseException) -> bool:
    message = f"{type(error).__name__}: {error}".lower()
    return any(marker in message for marker in _RATE_LIMIT_MARKERS)


def _retry_delay_seconds(error: BaseException, attempt: int) -> float:
    """Honour the provider's ``try again in Ns`` hint, else back off."""
    match = re.search(r"try again in ([\d.]+)\s*s", str(error), re.IGNORECASE)
    if match:
        return min(float(match.group(1)) + 1.0, 90.0)
    return min(5.0 * (2 ** (attempt - 1)), 60.0)


def _install_rate_limit_retry() -> None:
    """Retry Groq's per-minute token limits instead of failing a crew.

    CrewAI 1.15's litellm-backed ``LLM`` is not covered by the base retry
    helper, so a 429 aborts the whole crew. Free-tier Groq models allow only
    8k tokens/minute and a four-role crew routinely crosses that mid-run.
    """
    from crewai import LLM

    if getattr(LLM, "_aigal_rate_limit_retry", False):
        return

    attempts = max(1, int(os.environ.get("AIGAL_LLM_RETRIES", "6")))
    original_call = LLM.call
    original_acall = LLM.acall

    def call_with_retry(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        for attempt in range(1, attempts + 1):
            try:
                return original_call(self, *args, **kwargs)
            except Exception as error:  # noqa: BLE001 - re-raised when not throttled
                if attempt == attempts or not _is_rate_limit_error(error):
                    raise
                delay = _retry_delay_seconds(error, attempt)
                logger.warning(
                    "Groq rate limit hit (attempt %s/%s); retrying in %.1fs",
                    attempt, attempts, delay,
                )
                time.sleep(delay)
        raise RuntimeError("rate-limit retry loop completed without a result")

    async def acall_with_retry(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        for attempt in range(1, attempts + 1):
            try:
                return await original_acall(self, *args, **kwargs)
            except Exception as error:  # noqa: BLE001 - re-raised when not throttled
                if attempt == attempts or not _is_rate_limit_error(error):
                    raise
                delay = _retry_delay_seconds(error, attempt)
                logger.warning(
                    "Groq rate limit hit (attempt %s/%s); retrying in %.1fs",
                    attempt, attempts, delay,
                )
                await asyncio.sleep(delay)
        raise RuntimeError("rate-limit retry loop completed without a result")

    LLM.call = call_with_retry  # type: ignore[method-assign]
    LLM.acall = acall_with_retry  # type: ignore[method-assign]
    LLM._aigal_rate_limit_retry = True  # type: ignore[attr-defined]


def _use_system_certificate_store() -> None:
    """Trust the Windows/system certificate store for outbound HTTPS.

    On managed machines a TLS-intercepting proxy presents a self-signed
    certificate that certifi's bundle does not trust, so every LLM request
    fails with CERTIFICATE_VERIFY_FAILED. ``truststore`` delegates trust to
    the operating system store, which already contains the corporate CA.
    Degrades to the default behaviour when truststore is not installed.
    """
    try:
        import truststore

        truststore.inject_into_ssl()
    except ImportError:
        pass


def lawyer_llm(agent: str | None = None) -> LLM:
    """Create the CrewAI LLM adapter; requires `GROQ_API_KEY` in the environment.

    ``agent`` selects the model (see :func:`agent_model`): pass ``"drafting"``
    for the Drafting crew, leave it empty for every other agent.
    """
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("Set GROQ_API_KEY before running a lawyer-side crew.")
    _patch_litellm_cache_breakpoint()
    _install_rate_limit_retry()
    _use_system_certificate_store()
    return LLM(
        model=agent_model(agent),
        api_key=api_key,
        # Groq's free tier allows ~8k tokens/minute. Keep the output request
        # small enough that prompt + completion fits the window; the retry
        # wrapper above waits out the remainder when a crew crosses it.
        temperature=1.0,
        max_tokens=int(os.environ.get("AIGAL_MAX_TOKENS", "1200")),
        timeout=300,
        max_retries=3,
        # "high" makes reasoning models spend the whole output budget on
        # thinking and return empty content; these are small tool-backed tasks.
        reasoning_effort="low",
        reasoning_format="hidden",
    )
