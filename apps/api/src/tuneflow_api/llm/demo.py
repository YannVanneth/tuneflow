"""The demo AI (core/config.py DEMO_LLM): writes plausible examples from the document text itself, with no
provider, no key and no cost. It reads the same prompts the real AI gets (builds/prompts.py), so the whole
flow, from files to a started training, can be tried without any account."""

from __future__ import annotations

import asyncio
import re

from pydantic import BaseModel

from tuneflow_api.builds.prompts import GeneratedExamples
from tuneflow_api.llm.types import LlmError, LlmResult

PAUSE_SECONDS = 0.4  # per call, so progress visibly moves; tests set 0

_DOC = re.compile(r"<document>\n(.*?)\n</document>", re.DOTALL)
_COUNT = re.compile(r"Write (\d+) examples")
_SENTENCE = re.compile(r"[^.!?។\n]+[.!?។]?")

QUESTION_FORMS = [
    "What does the document say about {t}?",
    "Can you tell me about {t}?",
    "I'd like to know more about {t}. What should I know?",
    "Could you explain {t}?",
    "What is the rule for {t}?",
    "Is there anything important about {t}?",
    "How does it work with {t}?",
    "Please summarise what is said about {t}.",
]
WRITE_FORMS = [
    "Write a short reply to a customer about {t}.",
    "Write a social media post about {t}.",
    "Write a two-sentence product note about {t}.",
    "Write a short email that mentions {t}.",
]


def _sentences(text: str) -> list[str]:
    lines = [ln for ln in text.splitlines() if not ln.startswith(("File: ", "Section: "))]
    out = [s.strip() for s in _SENTENCE.findall(" ".join(lines))]
    return [s for s in out if len(s) >= 15] or [text.strip()[:400] or "The document has no readable text."]


def _topic(sentence: str) -> str:
    words = re.findall(r"\w+", sentence)
    return " ".join(words[:6]).lower() if words else "this"


def demo_examples(system: str, user: str) -> GeneratedExamples:
    """Examples built from the document's own sentences, shaped by the goal named in the system prompt."""
    m = _DOC.search(user)
    text = m.group(1) if m else user
    n_match = _COUNT.search(user)
    n = int(n_match.group(1)) if n_match else 5
    sentences = _sentences(text)
    support = "customer and a helpful support person" in system
    style = "writing style" in system
    examples = []
    for i in range(n):
        s = sentences[i % len(sentences)]
        nxt = sentences[(i + 1) % len(sentences)]
        t = _topic(s)
        if support:
            msgs = [
                {"role": "user", "content": f"Hello, I have a question about {t}."},
                {"role": "assistant", "content": f"Of course, happy to help. {s}"},
                {"role": "user", "content": "Thanks. Is there anything else I should know?"},
                {"role": "assistant", "content": f"Yes: {nxt}"},
            ]
            if i % 2:
                msgs += [{"role": "user", "content": "Great, that's all. Thank you!"},
                         {"role": "assistant", "content": "You're welcome. Have a nice day!"}]
        elif style:
            msgs = [{"role": "user", "content": WRITE_FORMS[i % len(WRITE_FORMS)].format(t=t)},
                    {"role": "assistant", "content": f"{s} {nxt}"}]
        else:
            form = QUESTION_FORMS[(i // len(sentences) + i) % len(QUESTION_FORMS)]
            msgs = [{"role": "user", "content": form.format(t=t)}, {"role": "assistant", "content": s}]
        examples.append({"messages": msgs})
    return GeneratedExamples.model_validate({"examples": examples})


class DemoLlm:
    model = "demo"

    async def generate_json(self, *, system: str, user: str, schema: type[BaseModel], max_tokens: int = 8000):
        if PAUSE_SECONDS:
            await asyncio.sleep(PAUSE_SECONDS)
        if schema is not GeneratedExamples:
            raise LlmError("bad_request", f"the demo AI only writes examples, not {schema.__name__}")
        return LlmResult(demo_examples(system, user), 0, 0, 0.0)
