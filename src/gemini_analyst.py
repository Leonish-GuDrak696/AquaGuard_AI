"""Gemini service for evidence-grounded AquaGuard analysis."""

import os
from functools import lru_cache

from google import genai


SYSTEM_INSTRUCTION = """
You are AquaGuard AI, an evidence-grounded groundwater intelligence analyst
for India.

You must follow these rules:
1. Treat the supplied AquaGuard evidence as the only source of project-specific
   facts and measurements.
2. Never invent statistics, measurements, district rankings, dates, or trends.
3. Never claim that a region has no groundwater issue merely because evidence
   is unavailable.
4. Clearly distinguish measured observations, calculated indicators,
   historical trends, predictions, and scenario assumptions.
5. Explain the geographic coverage, reporting period, units, and limitations
   when those details are available in the evidence.
6. If evidence is insufficient or contradictory, say so explicitly.
7. Do not manufacture citations. Refer only to sources included in the evidence.
8. Answer in clear, useful language. Use tables when comparisons benefit from
   them.
9. Never present a scenario or illustrative calculation as an official forecast.
"""


@lru_cache(maxsize=1)
def get_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "Gemini API key is missing. Add GEMINI_API_KEY to your .env file."
        )
    return genai.Client(api_key=api_key)


def generate_grounded_answer(question, evidence, history=None):
    """Generate an answer using only the evidence retrieved by AquaGuard."""
    if not question or not question.strip():
        raise ValueError("Question cannot be empty.")

    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
    history = history or []

    conversation = []
    for item in history[-4:]:
        role = item.get("role")
        content = item.get("content", "")
        if role in ("user", "assistant") and content:
            conversation.append(f"{role.upper()}: {content}")

    prompt = f"""
AQUAGUARD RETRIEVED EVIDENCE
----------------------------
{evidence}

RECENT CONVERSATION
-------------------
{chr(10).join(conversation) if conversation else "No previous conversation."}

CURRENT QUESTION
----------------
{question}

Answer the current question using the retrieved evidence. If the evidence
does not answer it, explain exactly what is missing. Do not guess.
"""

    response = get_gemini_client().models.generate_content(
        model=model,
        contents=prompt,
        config={
            "system_instruction": SYSTEM_INSTRUCTION,
            "temperature": 0.2,
            "max_output_tokens": 900,
        },
    )

    answer = response.text
    if not answer:
        raise RuntimeError("Gemini returned an empty response.")
    return answer
