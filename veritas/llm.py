"""Gemini wrapper: shared rate limiter, retries, automatic model fallback, thinking control, timeouts."""
import random
import re
import threading
import time

CTX = threading.local()  # per-thread counters used by the agent log

# Gemini 3.x/4 models think by default. Thinking tokens count against max_output_tokens, so a
# "medium" default can eat the whole budget and return empty/truncated text (and is slow).
# Writing does not need deep reasoning, so use "low". Lite models already default to "minimal".
THINKING = {"gemini-4-argon": "low", "gemini-3.8-flash": "low", "gemini-3.6-flash": "low"}


class DailyQuotaError(Exception):
    pass


class EmptyResponse(Exception):
    pass


class RateLimiter:
    """Shared by all threads: spaces requests so we stay under N per minute.
    Slows itself down after a 429 and speeds up again after successes."""

    def __init__(self, rpm):
        self.base = 60.0 / max(1, rpm)
        self.interval = self.base
        self.lock = threading.Lock()
        self.next_time = 0.0

    def wait(self):
        with self.lock:
            now = time.monotonic()
            start_at = max(now, self.next_time)
            self.next_time = start_at + self.interval
            delay = start_at - now
        if delay > 0:
            time.sleep(delay)

    def slow_down(self):
        with self.lock:
            self.interval = min(self.interval * 1.5, 20.0)

    def recover(self):
        with self.lock:
            self.interval = max(self.base, self.interval * 0.9)


def is_rate_limit(err):
    m = str(err)
    return "429" in m or "RESOURCE_EXHAUSTED" in m


def is_temporary(err):
    m = str(err)
    return isinstance(err, EmptyResponse) or any(
        k in m for k in ("503", "500", "UNAVAILABLE", "DEADLINE_EXCEEDED", "overloaded", "timed out",
                         "Timeout", "ReadError", "ConnectError", "RemoteProtocolError", "Connection"))


def is_daily_quota(err):
    m = str(err).lower()
    return "perday" in m or "per day" in m or "daily" in m


def is_thinking_error(err):
    m = str(err).lower()
    return "thinking" in m and ("400" in m or "invalid_argument" in m or "not supported" in m)


def server_retry_delay(err):
    m = str(err)
    r = re.search(r"retry in ([\d.]+)\s*s", m, re.I) or re.search(
        r"retryDelay['\"]?\s*:\s*['\"](\d+(?:\.\d+)?)s", m)
    return float(r.group(1)) if r else None


def note_mode(mode):
    s = getattr(CTX, "stats", None)
    if s is not None:
        s["mode"] = mode


def note_warning(text):
    s = getattr(CTX, "stats", None)
    if s is not None:
        s["warn"] = text[:1500]


class LLM:
    def __init__(self, api_key, model, rpm=12, fallbacks=None, timeout=100):
        from google import genai
        try:
            from google.genai import types
            self.client = genai.Client(api_key=api_key,
                                       http_options=types.HttpOptions(timeout=int(timeout * 1000)))
        except Exception:  # older SDK without HttpOptions timeout
            self.client = genai.Client(api_key=api_key)
        self.model = model
        if fallbacks is None:
            from .config import settings
            fallbacks = settings.fallback_models
        self.fallbacks = [m for m in fallbacks if m and m != model]
        self.limiter = RateLimiter(rpm)
        self.cool = {}          # model -> monotonic time until which we avoid it
        self.no_think = set()   # models that rejected our thinking setting
        self.lock = threading.Lock()

    # ---- model selection with cool-downs (each model has its own quota) ----
    def _cool(self, model, seconds):
        with self.lock:
            self.cool[model] = max(self.cool.get(model, 0), time.monotonic() + seconds)

    def _pick_model(self):
        chain = [self.model] + self.fallbacks
        while True:
            now = time.monotonic()
            with self.lock:
                for m in chain:
                    if self.cool.get(m, 0) <= now:
                        return m
                soonest = min(self.cool.get(m, 0) for m in chain)
            wait = soonest - now
            if wait > 90:
                raise DailyQuotaError("The daily Gemini quota is finished for all configured models. "
                                      "Try again tomorrow, or enable billing.")
            time.sleep(max(1.0, wait))

    def _generate(self, model, prompt, json_mode, temperature, max_tokens, thinking):
        from google.genai import types
        cfg = types.GenerateContentConfig(temperature=temperature, max_output_tokens=max_tokens)
        if json_mode:
            cfg.response_mime_type = "application/json"
        level = thinking or THINKING.get(model)
        if level and model not in self.no_think:
            try:
                cfg.thinking_config = types.ThinkingConfig(thinking_level=level)
            except Exception:  # SDK too old for thinking_level
                self.no_think.add(model)
        resp = self.client.models.generate_content(model=model, contents=prompt, config=cfg)
        text = (resp.text or "").strip()
        if not text:
            raise EmptyResponse(f"{model} returned empty text (output budget used up or blocked)")
        return text

    def ask(self, prompt, json_mode=False, temperature=0.4, max_tokens=8000, thinking=None):
        stats = getattr(CTX, "stats", None)
        if stats is not None:
            stats["calls"] += 1
        last = None
        for attempt in range(7):
            model = self._pick_model()
            self.limiter.wait()
            if stats is not None:
                stats["requests"] += 1
            try:
                text = self._generate(model, prompt, json_mode, temperature, max_tokens, thinking)
                self.limiter.recover()
                if model != self.model:
                    note_warning(f"Used backup model {model} because {self.model} was busy or out of quota.")
                return text
            except Exception as e:
                last = e
                if is_rate_limit(e):
                    if is_daily_quota(e):
                        self._cool(model, 6 * 3600)      # this model is finished for today
                        continue
                    self.limiter.slow_down()
                    delay = min((server_retry_delay(e) or 15) + 1, 45)
                    self._cool(model, delay)             # other threads/models move on meanwhile
                    time.sleep(random.uniform(0, 1.5))
                    continue
                if is_thinking_error(e) and model not in self.no_think:
                    self.no_think.add(model)             # retry once without our thinking setting
                    continue
                if is_temporary(e):
                    if isinstance(e, EmptyResponse):
                        max_tokens = min(int(max_tokens * 1.6), 32000)
                        thinking = thinking or "low"
                    if attempt >= 1:
                        self._cool(model, 20)            # try a backup model next
                    time.sleep(min(2 + attempt * 2, 10) + random.uniform(0, 1.5))
                    continue
                raise
        if last is not None and is_rate_limit(last):
            raise DailyQuotaError("Gemini is rate-limiting every configured model. Wait a minute and "
                                  "try again, or lower the requests-per-minute setting.") from last
        raise last
