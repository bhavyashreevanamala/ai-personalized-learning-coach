"""Practice questions with known answers for two introductory Python topics."""

from coach import Question, Quiz


class BuiltInQuiz(Quiz):
    pass


def backup_quiz(subject, topic):
    if subject.strip().casefold() != "python":
        return None
    topic = topic.casefold().replace("`", "")
    if topic in {"printing output", "print()", "printing in python"}:
        examples = [
            ("print(2 + 3)", "5", ["23", "2 + 3", "6"], "Python evaluates the addition before printing."),
            ('print("2" + "3")', "23", ["5", "6", "2 3"], "Adding two strings joins them."),
            ('print("a", "b")', "a b", ["ab", "a,b", "b a"], "The default separator is one space."),
            ('print("a", "b", sep="-")', "a-b", ["a b", "ab", "-ab"], "sep sets the text between arguments."),
            ('print("hi" * 2)', "hihi", ["hi2", "hi hi", "hi"], "Multiplying a string repeats it."),
        ]
    elif topic in {"loops in python", "introduction to loops", "python loops", "basic loops"}:
        examples = [
            ("print(list(range(3)))", "[0, 1, 2]", ["[1, 2, 3]", "[0, 1, 2, 3]", "[3]"], "range starts at zero and excludes the stop value."),
            ("print(list(range(2, 5)))", "[2, 3, 4]", ["[2, 3, 4, 5]", "[1, 2, 3, 4]", "[2, 5]"], "The start value is included and the stop value is excluded."),
            ("print(list(range(2, 7, 2)))", "[2, 4, 6]", ["[2, 4]", "[2, 3, 4, 5, 6]", "[4, 6, 8]"], "A step of two adds two after each value."),
            ("n = 0\nfor i in range(4):\n    n += 1\nprint(n)", "4", ["0", "3", "5"], "The loop adds one to n four times."),
            ("n = 1\nwhile n < 4:\n    n += 1\nprint(n)", "4", ["1", "3", "5"], "The loop stops when n reaches four."),
        ]
    else:
        return None
    questions = []
    for index, (code, answer, distractors, explanation) in enumerate(examples):
        options = distractors.copy()
        correct_index = index % 4
        options.insert(correct_index, answer)
        questions.append(Question(
            prompt=f"What does this Python code print?\n\n```python\n{code}\n```",
            options=options, correct_index=correct_index, explanation=explanation,
            practice_tip="Change one value in the example and predict the new output.",
        ))
    return BuiltInQuiz(questions=questions)
