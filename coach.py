"""Validated model responses and deterministic learning rules."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

class Profile(Record):
    subject: Text
    goal: Text
    level: Literal["Beginner", "Intermediate", "Advanced"]
    days: int = Field(ge=1, le=30)
    minutes: int = Field(ge=5, le=240)

class Lesson(Record):
    topic: Text
    objective: Text
    minutes: int = Field(ge=1)
    activity: Text

class Plan(Record):
    lessons: list[Lesson] = Field(min_length=1, max_length=30)

    def check_schedule(self, profile):
        if len(self.lessons) != profile.days or any(day.minutes > profile.minutes for day in self.lessons):
            raise ValueError("The generated schedule did not match the requested days or time. Try generating again.")

class Question(Record):
    prompt: Text
    options: list[Text] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    explanation: Text
    practice_tip: Text

    @field_validator("options")
    @classmethod
    def distinct(cls, values):
        if len({s.casefold() for s in values}) != len(values):
            raise ValueError("Options must be distinct.")
        return values

class Quiz(Record):
    questions: list[Question] = Field(min_length=5, max_length=5)

    @field_validator("questions")
    @classmethod
    def different_questions(cls, values):
        if len({q.prompt.casefold() for q in values}) != len(values):
            raise ValueError("Questions must be distinct.")
        return values

def score(quiz, choices):
    if len(choices) != len(quiz.questions) or any(type(i) is not int or i not in range(4) for i in choices):
        raise ValueError("Choose an answer for every question.")
    return sum(q.correct_index == answer for q, answer in zip(quiz.questions, choices))

def status(points):
    if points is None:
        return "Pending"
    return "Completed" if points >= 4 else "Revise"

def recommendation(plan, latest):
    for wanted, action in [("Revise", "Revise"), ("Pending", "Practise")]:
        for i, lesson in enumerate(plan.lessons):
            if status(latest.get(i)) == wanted:
                return f"{action} day {i + 1}: {lesson.topic}."
    return "Try a harder quiz on a completed topic."
