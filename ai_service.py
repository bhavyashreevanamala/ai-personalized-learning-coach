import ast
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from typing import Annotated

from pydantic import Field, ValidationError
from coach import Plan, Question, Quiz, Record
from python_practice import backup_quiz


class AnswerCheck(Record):
    answers: list[Annotated[int, Field(ge=-1, le=3)]] = Field(min_length=5, max_length=5)


class QuizDraft(Record):
    questions: list[Question] = Field(min_length=5, max_length=5)


class InvalidModelResponse(ValueError):
    pass


class ModelUnavailable(ValueError):
    pass


def python_literal_answer(question):
    """Check the key for a simple Python assignment type question without executing code."""
    match = re.fullmatch(
        r"What is the data type of the variable (\w+) in the following code: (.+)\?",
        question.prompt, flags=re.IGNORECASE,
    )
    if match is None:
        return None
    try:
        statements = ast.parse(match[2]).body
    except (SyntaxError, ValueError):
        return None
    if len(statements) != 1 or not isinstance(statements[0], ast.Assign):
        return None
    assignment = statements[0]
    if len(assignment.targets) != 1 or not isinstance(assignment.targets[0], ast.Name):
        return None
    if assignment.targets[0].id != match[1] or not isinstance(assignment.value, ast.Constant):
        return None
    names = {str: {"str", "string"}, int: {"int", "integer"}, float: {"float"}, bool: {"bool", "boolean"}}
    labels = names.get(type(assignment.value.value))
    if labels is None:
        return None
    matching = [i for i, option in enumerate(question.options) if option.casefold() in labels]
    return matching[0] if len(matching) == 1 else -1

def generate(schema, instruction, context, *, response_format=None):
    headers = {"Content-Type": "application/json"}
    key = os.getenv("LLM_API_KEY")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {
        "model": os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
        "stream": False,
        "format": response_format if response_format is not None else schema.model_json_schema(),
        "options": {"num_ctx": 8192, "num_predict": 6000, "temperature": 0.2},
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
        raise ModelUnavailable(f"Model service returned HTTP {exc.code}. Check the model name, endpoint and access, then retry.") from exc
    except (URLError, OSError) as exc:
        raise ModelUnavailable("Could not reach the model in time. Open Ollama, check the endpoint, then retry.") from exc
    except (KeyError, TypeError, ValidationError, ValueError) as exc:
        raise InvalidModelResponse("The model returned an invalid response. Try generating again.") from exc

def create_plan(profile):
    response_format = Plan.model_json_schema()
    response_format["properties"]["lessons"].update(minItems=profile.days, maxItems=profile.days)
    response_format["$defs"]["Lesson"]["properties"]["minutes"]["maximum"] = profile.minutes
    instruction = (
        f"Write exactly {profile.days} lessons, one per day in order. "
        f"Each lesson must take at most {profile.minutes} minutes, including its practice activity. "
        "Match the subject, level and goal. Give each lesson a measurable objective and a concise exercise."
    )
    try:
        plan = generate(Plan, instruction, profile.model_dump(), response_format=response_format)
        plan.check_schedule(profile)
    except ModelUnavailable:
        raise
    except ValueError:
        plan = generate(
            Plan, instruction + " Count the lessons and check each duration before returning the plan.",
            profile.model_dump(), response_format=response_format,
        )
        plan.check_schedule(profile)
    return plan

def create_quiz(profile, lesson, previous):
    context = {"learner": profile.model_dump(), "lesson": lesson.model_dump(), "previous_attempt": previous}
    instruction = (
        "Create five distinct multiple-choice questions with four options each and one unambiguous answer. "
        "Use option indices 0, 1, 2, 3. Make each explanation support the option at correct_index. "
        "Suggest a concrete follow-up exercise. Revisit missed concepts with fresh questions. "
        "Increase difficulty after a strong score. Use valid Python syntax for Python examples. "
        "For code-output questions, include the full runnable snippet in the prompt and the complete output in each option. "
        "For questions asking learners to choose a program, specify the exact expected output or iteration count. "
        "For example, say 'print the first three multiples of 3' with expected output 3, 6, 9."
    )
    if profile.subject.casefold() == "python" and "literal" in lesson.topic.casefold():
        instruction += (
            " For Python literal type recognition, use the question format "
            "'What is the data type of the variable x in the following code: x = 5?' "
            "Choose different assignments with simple constant values appropriate for the lesson."
        )
    verified = {}
    fallback = backup_quiz(profile.subject, lesson.topic)
    for attempt in range(2):
        try:
            draft = generate(QuizDraft, instruction, {
                **context, "already_verified": [question.prompt for question in verified.values()],
            })
            keys = [python_literal_answer(q) if profile.subject.casefold() == "python" else None
                    for q in draft.questions]
            if all(key is not None for key in keys):
                answers = keys
            else:
                check = generate(
                    AnswerCheck,
                    "Solve all five questions in order. Return the zero-based position of each correct option. "
                    "Use -1 if there is no unique correct option or the question lacks information. "
                    "For loops, trace the boundary condition. Reject code-output questions without the required code.",
                    [{"question": q.prompt, "options": q.options} for q in draft.questions],
                )
                answers = [reviewed if key is None else key for key, reviewed in zip(keys, check.answers)]
        except ModelUnavailable:
            if fallback is not None:
                return fallback
            raise
        except InvalidModelResponse:
            if attempt == 1:
                if fallback is not None:
                    return fallback
                raise
            continue
        for question, answer in zip(draft.questions, answers):
            if answer == question.correct_index:
                verified.setdefault(question.prompt.casefold(), question)
        if len(verified) >= 5:
            return Quiz(questions=list(verified.values())[:5])
        instruction += (
            " Avoid the already verified questions. Test five different concepts or examples. "
            "Double-check each option index and explanation."
        )
    if fallback is not None:
        return fallback
    raise ValueError("The AI could not verify five distinct questions after two tries. Generate a new quiz to try again.")
