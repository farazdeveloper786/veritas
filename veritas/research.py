"""Backend service layer. The research-only policy is enforced HERE, so calling the
service directly (or from another UI/API) cannot skip it."""
from dataclasses import dataclass

from . import policy
from .config import settings
from .llm import LLM
from .report import build_report
from . import agents


@dataclass
class GenerateOutcome:
    ok: bool
    message: str = ""
    report: dict | None = None
    declined: bool = False


def _get_llm(llm, model, rpm):
    if llm is not None:
        return llm, None
    if not settings.gemini_key:
        return None, GenerateOutcome(False, "GEMINI_API_KEY is not configured on the server.")
    return LLM(settings.gemini_key, model, rpm), None


def _declined(msg=None):
    return GenerateOutcome(False, (msg or policy.DECLINE_MESSAGE) + "\n\n" + policy.REPHRASE_HELP,
                           declined=True)


def _policy_gate(topic, llm, model, rpm):
    """Returns (outcome_or_None, llm). Local rules first; unclear topics go to the classifier,
    and if the classifier is unavailable the request is declined (fail closed)."""
    d = policy.evaluate(topic)
    if not d.allowed:
        return _declined(d.message if d.reason == "too_long" else None), llm
    if d.needs_llm:
        llm, err = _get_llm(llm, model, rpm)
        if err:
            return _declined(), llm
        try:
            ok = agents.is_research_topic(llm, topic)
        except Exception:
            ok = False
        if not ok:
            return _declined(), llm
    return None, llm


def generate(user, topic, cfg, model, on_progress=lambda f: None, on_status=lambda m: None, llm=None,
             store=None):
    """user must be a logged-in user dict; topic is checked before any model call."""
    if not user or not user.get("id"):
        return GenerateOutcome(False, "Please log in first.")
    topic = (topic or "").strip()
    blocked, llm = _policy_gate(topic, llm, model, cfg.get("rpm", 12))
    if blocked:
        return blocked
    if store is not None and store.count_projects_since(user["id"], 24) >= settings.daily_report_limit:
        return GenerateOutcome(False, f"Daily limit reached ({settings.daily_report_limit} reports per "
                                      "24 hours). Please try again later.")
    llm, err = _get_llm(llm, model, cfg.get("rpm", 12))
    if err:
        return err
    return GenerateOutcome(True, report=build_report(llm, topic, cfg, on_progress, on_status))


def refine(user, topic, model, llm=None):
    if not user or not user.get("id"):
        return GenerateOutcome(False, "Please log in first.")
    blocked, llm = _policy_gate((topic or "").strip(), llm, model, 12)
    if blocked:
        return blocked
    llm, err = _get_llm(llm, model, 12)
    if err:
        return err
    return GenerateOutcome(True, report={"questions": agents.refine_topic(llm, topic.strip())})