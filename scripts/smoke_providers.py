"""Smoke-test every LLM provider against keys parsed from a credential file.

Reads keys from a flat file with section markers (`# OpenAI`, `# Anthropic`,
`# Gemini`, etc.) — same shape as ~/credential/ai-key/aio-key. Picks the
FIRST key per section, sets the appropriate env var, and asks each provider
the cheapest possible prompt: "reply with []".

NEVER prints key values. Logs only:
  - Provider name
  - Key fingerprint (last 4 chars)
  - Pass / fail / skip
  - Error message on fail (truncated, redacted)

Run: python scripts/smoke_providers.py [--keyfile PATH] [--include p1,p2]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


# Section header → (env var to set, provider name, key prefix to validate against)
# Multiple env vars per section get tried in order if a provider supports aliases.
SECTION_TO_PROVIDER: list[tuple[str, str, str, str]] = [
    # (section_name_lc,            env_var,             provider_name,    key_prefix)
    ("openai",                     "OPENAI_API_KEY",    "openai",         "sk-"),
    ("groq",                       "GROQ_API_KEY",      "_groq_only",     "gsk_"),  # transcribe-only
    ("anthropic",                  "ANTHROPIC_API_KEY", "anthropic_api",  "sk-ant"),
    ("dashscope",                  "DASHSCOPE_API_KEY", "qwen",           "sk-"),
    ("deepseek",                   "DEEPSEEK_API_KEY",  "deepseek",       "sk-"),
    ("gemini",                     "GEMINI_API_KEY",    "gemini",         "AIza"),
    ("open router",                "OPENROUTER_API_KEY", "openrouter",    "sk-or-"),
    ("minimax",                    "MINIMAX_API_KEY",   "minimax",        "sk-cp-"),
    ("kimi",                       "MOONSHOT_API_KEY",  "kimi",           "sk-"),
]


def parse_keyfile(path: Path) -> dict[str, list[str]]:
    """Return {section_name_lowercase: [first-token-on-each-non-comment-line, ...]}.

    Section is the most recent line starting with `#`. The xai- keys at the
    top of the Groq section get filtered out by the prefix check on each
    section's expected prefix later; here we keep them so the caller can
    re-route them.
    """
    sections: dict[str, list[str]] = {}
    current = ""
    for line in path.read_text().splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            current = s.lstrip("#").strip().lower()
            sections.setdefault(current, [])
            continue
        # Headers without `#` (e.g. "TAVILY", "minimax", "Github")
        if not s[0].isalnum() and not s[0] in "sg":
            continue
        # Some headers are bare words on their own line
        if " " not in s and "-" not in s and "_" not in s and len(s) <= 20:
            current = s.lower()
            sections.setdefault(current, [])
            continue
        # Strip trailing inline comments
        token = s.split()[0]
        sections.setdefault(current, []).append(token)
    return sections


def fingerprint(key: str) -> str:
    if len(key) <= 8:
        return f"…{key[-4:]}"
    return f"{key[:4]}…{key[-4:]}"


def pick_first(sections: dict[str, list[str]], section_lc: str, prefix: str) -> str | None:
    """Return the first key in `section_lc` whose value starts with `prefix`."""
    for key in candidates(sections, section_lc, prefix):
        return key
    return None


def candidates(
    sections: dict[str, list[str]], section_lc: str, prefix: str,
) -> list[str]:
    """Return all keys in `section_lc` whose value starts with `prefix`,
    deduplicated while preserving order."""
    seen: set[str] = set()
    out: list[str] = []
    for key in sections.get(section_lc, []):
        if not key.startswith(prefix):
            continue
        if key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out


def run_provider_smoke(provider: str) -> tuple[bool, str]:
    """Call the provider with a minimal prompt; return (ok, detail)."""
    from pipeline.llm_providers import get_provider

    try:
        fn = get_provider(provider)
    except Exception as e:
        return False, f"registry: {e}"

    prompt = (
        "Return ONLY a valid JSON array literal containing one object: "
        '[{"ok": true}]. No markdown fences, no prose.'
    )
    t0 = time.time()
    try:
        out = fn(prompt, None)
    except Exception as e:
        msg = str(e)[:160]
        return False, msg
    dt_ms = int((time.time() - t0) * 1000)
    snippet = (out or "").strip().replace("\n", " ")[:80]
    return True, f"{dt_ms}ms · {snippet!r}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keyfile", default=os.path.expanduser("~/credential/ai-key/aio-key"),
        help="path to flat credential file with `# Section` markers",
    )
    parser.add_argument(
        "--include", default="",
        help="comma-separated provider allowlist (default = all known)",
    )
    parser.add_argument(
        "--xai", action="store_true",
        help="also smoke-test xAI keys (filed under # Groq in some files)",
    )
    args = parser.parse_args()

    path = Path(args.keyfile).expanduser()
    if not path.exists():
        print(f"keyfile not found: {path}", file=sys.stderr)
        return 2

    sections = parse_keyfile(path)
    allow = {p.strip() for p in args.include.split(",") if p.strip()}

    rows: list[tuple[str, str, str, str]] = []  # (provider, fp, status, detail)

    # Standard provider sweep — try each key in the section until one works
    for section, env_var, provider, prefix in SECTION_TO_PROVIDER:
        if provider == "_groq_only":
            # Skip in the LLM smoke; Groq is transcribe-only.
            continue
        if allow and provider not in allow:
            continue
        keys = candidates(sections, section, prefix)
        if not keys:
            rows.append((provider, "—", "SKIP", f"no {prefix}* key in section '{section}'"))
            continue

        last_detail = ""
        last_fp = ""
        passed = False
        for k in keys:
            os.environ[env_var] = k
            ok, detail = run_provider_smoke(provider)
            last_fp = fingerprint(k)
            last_detail = detail
            if ok:
                rows.append((provider, last_fp, "PASS", detail))
                passed = True
                break
        if not passed:
            tried = f"tried {len(keys)} key(s); last={last_fp}: {last_detail}"
            rows.append((provider, last_fp, "FAIL", tried))

    # xAI lives under "# Groq" in this aio-key file (mis-sectioned). Opt-in.
    if args.xai and (not allow or "xai" in allow):
        xai_key = pick_first(sections, "groq", "xai-")
        if xai_key:
            os.environ["XAI_API_KEY"] = xai_key
            ok, detail = run_provider_smoke("xai")
            rows.append(("xai", fingerprint(xai_key), "PASS" if ok else "FAIL", detail))
        else:
            rows.append(("xai", "—", "SKIP", "no xai- key found under # Groq"))

    # Print a tidy table
    width_p = max(len(r[0]) for r in rows) if rows else 8
    print(f"\n{'provider':<{width_p}}  {'key':<10}  status  detail")
    print(f"{'-' * width_p}  {'-' * 10}  {'-' * 6}  {'-' * 60}")
    for provider, fp, status, detail in rows:
        print(f"{provider:<{width_p}}  {fp:<10}  {status:<6}  {detail}")

    failures = sum(1 for _, _, s, _ in rows if s == "FAIL")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
