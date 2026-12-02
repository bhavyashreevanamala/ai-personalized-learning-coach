import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pydantic import ValidationError
from coach import Plan, Quiz

def generate(schema, instruction, context):
    headers = {"Content-Type": "application/json"}
    key = os.getenv("LLM_API_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {
        "model": os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
        "stream": False,
        "format": schema.model_json_schema(),
        "options": {"num_ctx": 8192, "num_predict": 6000},
        "messages": [
            {"role": "system", "content": "You are a study coach. Return JSON matching the schema. " + instruction},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ],
    }
    url = os.getenv("OLLAMA_CHAT_URL", "http://127.0.0.1:11434/api/chat")
    try:
        request = Request(url, data=json.dumps(payload).encode(), headers=headers)
        with urlopen(request, timeout=300) as response:
            content = json.load(response)["message"]["content"]
        return schema.model_validate_json(content)
    except HTTPError as exc:
        raise ValueError(f"Model service returned HTTP {exc.code}. Check the model name, endpoint and access, then retry.") from exc
    except (URLError, OSError) as exc:
        raise ValueError("Could not reach the model in time. Open Ollama, check the endpoint, then retry.") from exc
    except (KeyError, TypeError, ValidationError, ValueError) as exc:
        raise ValueError("The model returned an invalid response. Check the configuration and try generating again.") from exc

def create_plan(profile):
    plan = generate(Plan, "Write one lesson per day, in order. Match the subject, level and goal. "
                    "Stay within the daily minutes. Give each lesson a measurable objective and practical exercise.",
                    profile.model_dump())
    plan.check_schedule(profile)
    return plan

def create_quiz(profile, lesson, previous):
    return generate(Quiz, "Create five distinct multiple-choice questions on this lesson, each with four options and "
                    "one unambiguous answer. correct_index counts from zero. Vary the correct answer position. "
                    "Explain each answer and suggest a concrete follow-up exercise. Use fresh questions. "
                    "Revisit missed concepts from the previous attempt. Increase difficulty after a strong score.",
                    {"learner": profile.model_dump(), "lesson": lesson.model_dump(), "previous_attempt": previous})
