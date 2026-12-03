import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

import ai_service
import database
from coach import Plan, Profile, Quiz, recommendation, score, status

def response(data):
    return io.BytesIO(json.dumps({"message": {"content": json.dumps(data)}}).encode())

class CoachTests(unittest.TestCase):
    def setUp(self):
        self.profile = Profile(subject="Python", goal="Write loops", level="Beginner", days=2, minutes=30)
        self.plan = Plan(lessons=[dict(topic=t, minutes=25, objective="Trace a short loop",
                                      activity="Predict its output") for t in ["For loops", "While loops"]])
        self.quiz = Quiz(questions=[dict(prompt=f"What is {n}+1?", options=[str(n+i) for i in range(4)],
                                         correct_index=1, explanation="Add one.", practice_tip="Try a larger number.")
                                    for n in range(5)])
    def test_missing_fields(self):
        for name in ["subject", "goal"]:
            with self.assertRaises(ValueError):
                Profile(**{**self.profile.model_dump(), name: " "})

    def test_plan_request(self):
        with patch("ai_service.urlopen", return_value=response(self.plan.model_dump())) as api:
            self.assertEqual(ai_service.create_plan(self.profile), self.plan)
            sent = json.loads(api.call_args.args[0].data)
            self.assertEqual(json.loads(sent["messages"][1]["content"]), self.profile.model_dump())

    def test_invalid_schedule(self):
        for change in [dict(days=1), dict(minutes=10)]:
            with self.assertRaises(ValueError):
                self.plan.check_schedule(self.profile.model_copy(update=change))

    def test_plan_retries_when_model_ignores_schedule(self):
        over_budget = self.plan.model_dump()
        over_budget["lessons"][0]["minutes"] = 31
        with patch("ai_service.urlopen", side_effect=[response(over_budget), response(self.plan.model_dump())]) as api:
            self.assertEqual(ai_service.create_plan(self.profile), self.plan)
            self.assertEqual(api.call_count, 2)
            schema = json.loads(api.call_args.args[0].data)["format"]
            lessons = schema["properties"]["lessons"]
            self.assertEqual((lessons["minItems"], lessons["maxItems"]), (2, 2))
            self.assertEqual(schema["$defs"]["Lesson"]["properties"]["minutes"]["maximum"], 30)

    def test_bad_model_data(self):
        for raw in [b"not json", b"{}", response({"questions":[]}).getvalue()]:
            with patch("ai_service.urlopen", side_effect=[io.BytesIO(raw), io.BytesIO(raw)]), self.assertRaises(ValueError):
                ai_service.create_quiz(self.profile, self.plan.lessons[0], None)

    def test_api_offline(self):
        with patch("ai_service.urlopen", side_effect=URLError("offline")), self.assertRaisesRegex(ValueError, "reach"):
            ai_service.create_plan(self.profile)

    def test_plan_retries_invalid_model_response(self):
        with patch("ai_service.urlopen", side_effect=[io.BytesIO(b"{}"), response(self.plan.model_dump())]):
            self.assertEqual(ai_service.create_plan(self.profile), self.plan)

    def test_builtin_quiz_when_ollama_is_unavailable(self):
        lesson = self.plan.lessons[0].model_copy(update={"topic": "Loops in Python"})
        with patch("ai_service.urlopen", side_effect=URLError("offline")):
            self.assertEqual(len(ai_service.create_quiz(self.profile, lesson, None).questions), 5)

    def test_python_literal_type_questions_use_python_to_check_key(self):
        examples = [("5", 0), ("'five'", 1), ("True", 2), ("3.14", 3), ("42", 0)]
        questions = []
        for literal, correct_index in examples:
            question = self.quiz.questions[0].model_dump()
            question.update(
                prompt=f"What is the data type of the variable x in the following code: x = {literal}?",
                options=["integer", "string", "boolean", "float"],
                correct_index=correct_index,
            )
            questions.append(question)
        with patch("ai_service.urlopen", return_value=response({"questions": questions})) as api:
            quiz = ai_service.create_quiz(self.profile, self.plan.lessons[0], None)
        self.assertEqual(api.call_count, 1)
        self.assertEqual([q.correct_index for q in quiz.questions], [index for _, index in examples])

    def test_quiz_prompt_and_scoring(self):
        context = {"score_out_of_five": 2, "missed": ["Trace the loop"]}
        with patch("ai_service.urlopen", side_effect=[response(self.quiz.model_dump()), response({"answers": [1]*5})]) as api:
            quiz = ai_service.create_quiz(self.profile, self.plan.lessons[0], context)
            sent = json.loads(api.call_args_list[0].args[0].data)
            self.assertEqual(json.loads(sent["messages"][1]["content"])["previous_attempt"], context)
        self.assertEqual(score(quiz, [1,0,1,0,0]), 2)
        with self.assertRaises(ValueError):
            score(quiz, [None]*5)

    def test_disputed_answer_key(self):
        replies = [item for _ in range(2) for item in
                   (response(self.quiz.model_dump()), response({"answers": [1, 1, 0, 1, 1]}))]
        with patch("ai_service.urlopen", side_effect=replies), self.assertRaisesRegex(ValueError, "after two tries"):
            ai_service.create_quiz(self.profile, self.plan.lessons[0], None)

    def test_quiz_retry_recovers(self):
        replies = [response(self.quiz.model_dump()), response({"answers": [1, 1, 0, 1, 1]}),
                   response(self.quiz.model_dump()), response({"answers": [1]*5})]
        with patch("ai_service.urlopen", side_effect=replies) as api:
            quiz = ai_service.create_quiz(self.profile, self.plan.lessons[0], None)
            self.assertCountEqual([q.prompt for q in quiz.questions], [q.prompt for q in self.quiz.questions])
            self.assertEqual(api.call_count, 4)

    def test_quiz_retry_keeps_verified_unique_questions(self):
        original = self.quiz.model_dump()
        duplicate = {"questions": [*original["questions"][:4], original["questions"][0]]}
        replies = [response(duplicate), response({"answers": [1]*5}),
                   response(original), response({"answers": [-1, -1, -1, -1, 1]})]
        with patch("ai_service.urlopen", side_effect=replies):
            self.assertEqual(ai_service.create_quiz(self.profile, self.plan.lessons[0], None), self.quiz)

    def test_builtin_python_quizzes_after_invalid_responses(self):
        for topic in ["Loops in Python", "Printing Output"]:
            lesson = self.plan.lessons[0].model_copy(update={"topic": topic})
            with self.subTest(topic=topic), patch("ai_service.urlopen", side_effect=[io.BytesIO(b"{}") for _ in range(2)]):
                quiz = ai_service.create_quiz(self.profile, lesson, None)
                self.assertEqual(len(quiz.questions), 5)
                choices = [question.correct_index for question in quiz.questions]
                self.assertEqual(score(quiz, choices), 5)

    def test_next_action(self):
        self.assertEqual(status(3), "Revise")
        self.assertIn("Revise day 1", recommendation(self.plan, {0:2}))
        self.assertIn("Practise day 2", recommendation(self.plan, {0:4}))
        self.assertIn("harder", recommendation(self.plan, {0:4,1:5}))

    def test_persistence_and_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            with database.connect(path) as db:
                pid = database.add_plan(db, self.profile, self.plan)
                for token, choices in [("first",[0]*5), ("first",[0]*5), ("second",[1]*5)]:
                    database.save_attempt(db, token, pid, 0, self.quiz, choices)
            with database.connect(path) as db:
                self.assertEqual(Plan.model_validate_json(db.execute("SELECT plan FROM plans").fetchone()[0]), self.plan)
                self.assertEqual([(r["points"], r["status"]) for r in database.history(db,pid)],
                                 [(5, "Completed"), (0, "Revise")])

if __name__ == "__main__":
    unittest.main()
