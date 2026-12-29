"""
Draft exam questions with Google Gemini. Nothing is saved here: the examiner reviews
the drafts first, and only the approved ones are stored.
"""
import json
import logging
import random
import time
from typing import List, Optional

import httpx
from fastapi import HTTPException, status
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.question import QuestionCreate

logger = logging.getLogger(__name__)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEMINI_API_REVISION = "2026-05-20"
# Render closes a request after 100 seconds
GEMINI_TIMEOUT_SECONDS = 90
BUSY_RETRY_SECONDS = 3

SUBJECTS = {
    "aptitude": "quantitative aptitude (arithmetic, percentages, ratios, time and work, averages, probability)",
    "reasoning": "logical reasoning (series, analogies, coding-decoding, blood relations, directions, syllogisms)",
    "technical": "computer science fundamentals (data structures, algorithms, operating systems, databases, networks, OOP)",
    "coding": "programming problems",
}

MCQ_SCHEMA = {
    "type": "object",
    "properties": {
        "question_text": {"type": "string"},
        "correct_answer": {"type": "string"},
        "wrong_answers": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3},
        "explanation": {"type": "string", "description": "Short working that proves the correct answer"},
    },
    "required": ["question_text", "explanation", "correct_answer", "wrong_answers"],
}

CODING_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "problem_statement": {"type": "string"},
        "constraints": {"type": "string"},
        "test_cases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "input": {"type": "string"},
                    "expected_output": {"type": "string"},
                },
                "required": ["input", "expected_output"],
            },
        },
        "explanation": {"type": "string", "description": "Short outline of the solution"},
    },
    "required": ["title", "problem_statement", "constraints", "test_cases", "explanation"],
}


def _build_prompt(kind: str, count: int, difficulty: str, topic: Optional[str]) -> str:
    lines = [
        f"Write {count} different {difficulty} difficulty exam questions on {SUBJECTS[kind]}.",
        "They are for college students in a placement test. Use plain text only, without Markdown or LaTeX.",
    ]
    if topic:
        lines.append(f"Stay within this topic: {topic}")
    if kind == "coding":
        lines += [
            "Each program reads its input from standard input and prints only the answer to standard output.",
            "State the exact input and output format in the problem statement.",
            "Give 4 to 6 small test cases, including edge cases, and work out every expected output carefully.",
        ]
    else:
        lines += [
            "Each question has exactly one correct answer and three believable wrong answers, all different.",
            "Solve each question step by step before giving the answer, and never refer to options by letter.",
        ]
    return "\n".join(lines)


def _call_gemini(prompt: str, schema: dict) -> dict:
    if not settings.GEMINI_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI questions are not set up yet. Add GEMINI_API_KEY to the server settings.",
        )
    try:
        for attempt in range(2):
            response = httpx.post(
                GEMINI_URL,
                headers={"x-goog-api-key": settings.GEMINI_API_KEY.strip(), "Api-Revision": GEMINI_API_REVISION},
                json={
                    "model": settings.GEMINI_MODEL,
                    "input": prompt,
                    "store": False,
                    "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
                },
                timeout=GEMINI_TIMEOUT_SECONDS,
            )
            if response.status_code != 503 or attempt:
                break
            time.sleep(BUSY_RETRY_SECONDS)  # short spikes in demand are common on the free tier
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The AI took too long. Try again with fewer questions.",
        )
    except httpx.HTTPError as e:
        logger.error(f"Failed to reach Gemini: {type(e).__name__}")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="The AI service could not be reached.")

    if not response.is_success:
        logger.error(f"Gemini refused the request (HTTP {response.status_code}): {response.text[:300]}")
        if response.status_code == 429:
            code, detail = 429, "The free AI limit is reached. Wait a few minutes, or try again tomorrow."
        elif response.status_code in (401, 403) or "API_KEY_INVALID" in response.text:
            code, detail = 502, "Google did not accept the Gemini key. Check GEMINI_API_KEY in the server settings."
        elif response.status_code == 503:
            code, detail = 503, "Google's AI is busy right now. Wait a minute and try again."
        else:
            code, detail = 502, "The AI service returned an error. Try again in a moment."
        raise HTTPException(status_code=code, detail=detail)

    try:
        body = response.json()
        text = "".join(
            part.get("text", "")
            for step in body.get("steps", []) if step.get("type") == "model_output"
            for part in step.get("content", []) if part.get("type") == "text"
        )
        return json.loads(text)
    except (ValueError, AttributeError, TypeError):
        logger.error("Gemini returned an answer that could not be read")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The AI answer was incomplete. Try again with fewer questions.",
        )


def _to_draft(kind: str, item: dict, difficulty: str, topic: Optional[str]) -> dict:
    """Turn one AI item into a question payload. Raises an error when it is not usable."""
    base = {"category": kind, "topic": topic, "difficulty": difficulty, "marks": 1}
    if kind == "coding":
        draft = {
            **base,
            "question_type": "coding",
            "question_text": item["title"],
            "problem_statement": item["problem_statement"],
            "constraints": item.get("constraints") or None,
            "test_cases": [
                {
                    "input": case["input"],
                    "expected_output": case["expected_output"],
                    "is_sample": number == 0,
                    "is_hidden": number != 0,
                }
                for number, case in enumerate(item["test_cases"])
            ],
        }
        if not draft["test_cases"]:
            raise ValueError("no test cases")
    else:
        answers = [str(a).strip() for a in [item["correct_answer"], *item["wrong_answers"]]]
        if len(answers) != 4 or len({a.lower() for a in answers}) != 4:
            raise ValueError("options are not four different answers")
        options = [{"option_text": a, "is_correct": i == 0} for i, a in enumerate(answers)]
        random.shuffle(options)
        draft = {**base, "question_type": "mcq", "question_text": item["question_text"], "options": options}

    QuestionCreate.model_validate(draft)
    return {**draft, "explanation": item.get("explanation") or ""}


def generate_drafts(kind: str, count: int, difficulty: str, topic: Optional[str] = None) -> List[dict]:
    topic = (topic or "").strip() or None
    item_schema = CODING_SCHEMA if kind == "coding" else MCQ_SCHEMA
    # The count is only in the prompt: Gemini refuses schemas with large fixed-size nested lists
    schema = {
        "type": "object",
        "properties": {
            "questions": {"type": "array", "items": item_schema},
        },
        "required": ["questions"],
    }
    answer = _call_gemini(_build_prompt(kind, count, difficulty, topic), schema)

    drafts, seen = [], set()
    items = answer.get("questions") if isinstance(answer, dict) else None
    for item in items if isinstance(items, list) else []:
        try:
            draft = _to_draft(kind, item, difficulty, topic)
        except (KeyError, TypeError, ValueError, ValidationError) as e:
            logger.warning(f"Skipped an unusable AI question: {type(e).__name__}")
            continue
        text = draft["question_text"].strip().lower()
        if text not in seen:
            seen.add(text)
            drafts.append(draft)

    if not drafts:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The AI did not return usable questions. Try again.",
        )
    return drafts[:count]
