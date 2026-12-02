# AI Personalized Learning Coach

A single-learner Streamlit app that creates a day-wise study plan, generates five-question quizzes and saves progress in SQLite. Python marks each answer. The model supplies the questions, explanations and practice suggestions.

## 1. Confirm the model with your mentor

The assignment allows Gemini or an approved equivalent. This version uses the local Ollama chat API with llama3.2:3b. Ask: “May I use Ollama as the approved LLM API for my AI Personalized Learning Coach?” Record their answer before submitting. The project can be developed and tested locally.

## 2. Set up your Windows computer

Install Python 3.11 or newer from [python.org](https://www.python.org/downloads/windows/) and enable the Python PATH option. Install [Ollama for Windows](https://ollama.com/download/windows) and open it.

Extract the ZIP. Open the folder containing app.py. Click the File Explorer address bar, type **cmd**, and press Enter. Run each command separately:

~~~bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
ollama pull llama3.2:3b
~~~

The model download only needs to happen once. Use a machine with enough space and memory to run the model. The default local endpoint needs no API key. For a mentor-approved authenticated Ollama server, edit the endpoint, model and optional key in .env. python-dotenv loads these settings on startup.

## 3. Start the app

~~~bat
.venv\Scripts\python -m streamlit run app.py
~~~

Open the Local URL printed in the terminal, usually http://localhost:8501. Keep the terminal and Ollama running. Press Ctrl+C in the terminal to stop Streamlit.

## 4. Try the full workflow

1. In **Home & setup**, enter Python, “Write a program using loops,” Beginner, 3 days and 30 minutes. Select **Generate study plan**.
2. Open **Study plan**. Expand each day to see its objective, estimated minutes and practice activity.
3. Open **Practice quiz**, pick a topic, and select **Generate new quiz**. Answer all five and select **Submit answers**.
4. Read the explanations. Open **Progress dashboard** to see the latest status and the saved attempt. Below 4/5 triggers revision. A score of 4/5 or higher completes that practice milestone.
5. Try a fresh quiz on the same topic. Both attempts appear in history. The new prompt includes earlier questions and missed items.
6. Restart the app and select the same saved plan. Its scores should still be there. Change the schedule on Home & setup to generate a separate plan.

## 5. Test and prepare your submission

Run the tests in the project folder:

~~~bat
.venv\Scripts\python -m unittest -v
~~~

The tests use simulated API responses and a temporary database. Also run the real workflow in step 4. For an error-handling demo, submit a blank goal, leave one quiz answer empty, or stop Ollama before generating a quiz and reopen it to retry.

Create a GitHub repository. If you use the GitHub website, choose **Add file → Upload files** and upload the source files, requirements.txt, test_coach.py, README.md, .env.example and .gitignore. File Explorer may hide extensions. Leave .env, coach.db, __pycache__ and .venv on your computer. Alternatively, with Git installed, open the folder in a terminal and run:

~~~bat
git init
git add .
git status
git commit -m "Build personalized learning coach"
git branch -M main
~~~

Create an empty repository on GitHub and use the two commands GitHub shows for adding the remote and pushing an existing repository. Open the repository link and check that app.py and README.md are visible. Submit that link according to your mentor's instructions.

## Suggested one-week schedule

| Day | Work | Check |
|---|---|---|
| 1 | Confirm provider and set up Python and Ollama | App opens |
| 2 | Trace the profile and plan prompt | Plan matches the days and time |
| 3 | Try two topics and inspect generated quizzes | Five questions per quiz |
| 4 | Follow scoring and feedback in the code | Each answer has an explanation |
| 5 | Inspect saved attempts and dashboard | History survives a restart |
| 6 | Run tests and the live workflow | Record actual outcomes |
| 7 | Push source and rehearse the demo | Repository opens for your mentor |

## Viva notes

| Question | What to explain |
|---|---|
| How does the model receive the learner's goal? | ai_service.py sends the profile and a task instruction to /api/chat. A JSON schema describes the required output. |
| How is the plan validated? | coach.py checks field types, nonempty text, number of lessons and the daily time limit. |
| Who calculates the score? | Python compares the selected option index with the model-provided answer index. Each correct answer earns one point. |
| How does the app adapt? | The latest score per lesson sets its status. Revision comes first, then the next pending lesson. A repeat quiz includes previous questions and mistakes. |
| Where does progress live? | The plans table stores a dated learner profile and plan snapshot. The attempts table links each dated quiz, answers, score and status to a plan and lesson. |
| How are failures handled? | Invalid responses and connection errors show a retry message. An incomplete quiz cannot be saved. Database errors show a local storage message. |
| What are the limitations? | The model may produce a plausible but incorrect answer key. Five questions give limited evidence. Local speed varies with hardware. The app assumes one learner per local installation. |
