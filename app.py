import json
import sqlite3
from uuid import uuid4

import streamlit as st
from dotenv import load_dotenv

import ai_service
import database
from coach import Plan, Profile, Quiz, recommendation, status
from python_practice import BuiltInQuiz, backup_quiz

load_dotenv()
st.set_page_config(page_title="AI Personalized Learning Coach", page_icon="📘")
st.title("AI Personalized Learning Coach")
page = st.sidebar.radio("Navigate", ["Home & setup", "Study plan", "Practice quiz", "Progress dashboard"])

def setup(profile=None):
    st.write("Build a daily plan around your goal, then use quiz results to choose your next study session.")
    with st.form("setup"):
        subject = st.text_input("Subject", value=profile.subject if profile else "", placeholder="Python")
        goal = st.text_input("Learning goal", value=profile.goal if profile else "", placeholder="Write a program that uses loops")
        levels = ["Beginner", "Intermediate", "Advanced"]
        level = st.selectbox("Current level", levels, index=levels.index(profile.level) if profile else 0)
        days = st.number_input("Number of days", 1, 30, profile.days if profile else 7)
        minutes = st.number_input("Study minutes per day", 5, 240, profile.minutes if profile else 45)
        submit = st.form_submit_button("Generate study plan")
    if submit:
        if not subject.strip() or not goal.strip():
            st.warning("Enter both your subject and your learning goal.")
            return
        learner = Profile(subject=subject, goal=goal, level=level, days=days, minutes=minutes)
        with st.spinner("Creating your daily lessons…"):
            plan = ai_service.create_plan(learner)
        with database.connect() as db:
            new_id = database.add_plan(db, learner, plan)
        st.session_state["selected_plan"] = new_id
        st.session_state["notice"] = "Plan saved. Open Study plan in the sidebar."
        st.rerun()

def review(row):
    st.subheader(f"Score · {row['points']}/5")
    quiz = Quiz.model_validate_json(row["quiz"])
    for question, choice in zip(quiz.questions, json.loads(row["choices"])):
        correct = choice == question.correct_index
        with st.expander(("Correct · " if correct else "Review · ") + question.prompt, expanded=not correct):
            st.write("Your answer:", question.options[choice])
            st.write("Correct answer:", question.options[question.correct_index])
            st.write(question.explanation)
            st.caption(question.practice_tip)

def practice(pid, profile, plan, rows, latest):
    i = st.selectbox("Topic to practise", range(len(plan.lessons)), key=f"lesson_{pid}",
                     format_func=lambda n: f"Day {n+1} · {plan.lessons[n].topic}")
    attempts = [r for r in rows if r["lesson"] == i]
    context = None
    if attempts:
        row = attempts[0]
        old = Quiz.model_validate_json(row["quiz"])
        missed = [q.prompt for q, a in zip(old.questions, json.loads(row["choices"])) if q.correct_index != a]
        context = {"score_out_of_five": row["points"], "previous_questions": [q.prompt for q in old.questions], "missed": missed}
    key = f"active_{pid}_{i}"
    if st.button("Generate new quiz"):
        with st.spinner("Writing five questions for this topic…"):
            quiz = ai_service.create_quiz(profile, plan.lessons[i], context)
        st.session_state[key] = (uuid4().hex, quiz)
    built_in = backup_quiz(profile.subject, plan.lessons[i].topic)
    if built_in is not None and st.button("Start built-in practice"):
        st.session_state[key] = (uuid4().hex, built_in)
    if key in st.session_state:
        token, quiz = st.session_state[key]
        if isinstance(quiz, str):
            quiz = Quiz.model_validate_json(quiz)
        if isinstance(quiz, BuiltInQuiz):
            st.info("You’re using built-in Python practice questions.")
        with st.form(token):
            answers = [st.radio(f"{n+1}. {q.prompt}", q.options, index=None,
                                key=f"{token}_{n}") for n, q in enumerate(quiz.questions)]
            submit = st.form_submit_button("Submit answers")
        if submit:
            choices = [q.options.index(answer) if answer is not None else None
                       for q, answer in zip(quiz.questions, answers)]
            with database.connect() as db:
                database.save_attempt(db, token, pid, i, quiz, choices)
            del st.session_state[key]
            st.rerun()
    elif attempts:
        review(attempts[0])
        st.info(recommendation(plan, latest))
    else:
        st.info("Generate a quiz to start practising.")

def main():
    if "notice" in st.session_state:
        st.success(st.session_state.pop("notice"))
    with database.connect() as db:
        plans = db.execute("SELECT * FROM plans ORDER BY id DESC").fetchall()
    if not plans:
        if page == "Home & setup":
            setup()
        else:
            st.info("Open Home & setup to generate your first plan.")
        return
    by_id = {r["id"]: r for r in plans}
    def label(pid):
        profile = Profile.model_validate_json(by_id[pid]["profile"])
        return f"#{pid} · {profile.subject} · {profile.days} days"
    if "selected_plan" in st.session_state:
        st.session_state["plan_picker"] = st.session_state.pop("selected_plan")
    pid = st.sidebar.selectbox("Saved plan", list(by_id), format_func=label, key="plan_picker")
    profile = Profile.model_validate_json(by_id[pid]["profile"])
    plan = Plan.model_validate_json(by_id[pid]["plan"])
    with database.connect() as db:
        rows = database.history(db, pid)
    latest = {r["lesson"]: r["points"] for r in reversed(rows)}
    if page == "Home & setup":
        st.caption("Change your goal or schedule and generate a new plan. Earlier plans stay in Saved plan.")
        setup(profile)
    elif page == "Study plan":
        st.header("Study plan")
        st.write(profile.goal)
        st.caption(f"{profile.level} · {profile.days} days · {profile.minutes} minutes available per day")
        for n, lesson in enumerate(plan.lessons):
            with st.expander(f"Day {n+1} · {lesson.topic} · {lesson.minutes} min", expanded=n == 0):
                st.write("Objective:", lesson.objective)
                st.write("Practice:", lesson.activity)
    elif page == "Practice quiz":
        st.header("Practice quiz")
        practice(pid, profile, plan, rows, latest)
    else:
        st.header("Progress dashboard")
        st.info(recommendation(plan, latest))
        statuses = [status(latest.get(i)) for i in range(len(plan.lessons))]
        for column, name in zip(st.columns(3), ["Completed", "Revise", "Pending"]):
            column.metric(name, statuses.count(name))
        st.caption("Completed means at least 4/5 on the latest quiz for this lesson. It is one practice milestone.")
        with st.expander("Lesson status"):
            for day, lesson in enumerate(plan.lessons):
                st.text(f"Day {day + 1} · {lesson.topic} · {statuses[day]}")
        st.subheader("Attempt history")
        if rows:
            for row in rows:
                topic = plan.lessons[row["lesson"]].topic
                st.text(f"{topic} · {row['points']}/5 · {row['status']} · {row['created']} UTC")
            attempt = st.selectbox("Review an attempt", range(len(rows)),
                                   format_func=lambda n: f"Attempt #{rows[n]['id']} · {plan.lessons[rows[n]['lesson']].topic}")
            review(rows[attempt])
        else:
            st.write("Your first submitted quiz will appear here.")

try:
    main()
except sqlite3.Error:
    st.error("Could not access the progress database. Check that the project folder is writable, then retry.")
except ValueError as exc:
    st.error(str(exc))
