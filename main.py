from flask import Flask, request, jsonify, render_template
from seed_employees import employees
import requests
import os
import json
import re
from typing import Optional, List, Dict, Tuple
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
LESSON_PLAN_SAS_URL = "https://compscihowto.blob.core.windows.net/skillsthatscale?sp=rl&st=2025-11-07T23:12:14Z&se=2025-11-08T07:27:14Z&sv=2024-11-04&sr=c&sig=xWHvS5R6ML%2BIFL3wwcPHtzv1JT4LMAGwq%2FSjmTg7am0%3D"
LESSON_PLAN_FILES = [
    "lessonPlan1.json",
    "lessonPlan2.json",
    "lessonPlan3.json",
]

app = Flask(__name__)


@app.route('/chatbot')
def chatbotPage():
    return render_template('chatbot.html')
@app.route('/')
def loginPage():
    return render_template('login.html')
@app.route('/lessonMakerPage')
def lessonMakerPage():
    return render_template('lessonMaker.html')
LESSON_KEYS = ("lesson1", "lesson2", "lesson3")
QUIZ_KEYS = tuple(f"q{i}" for i in range(1, 10))

def _load_all_lesson_payloads() -> Tuple[List[Dict[str, object]], List[str]]:
    lesson_payloads: List[Dict[str, object]] = []
    load_errors: List[str] = []

    for filename in LESSON_PLAN_FILES:
        try:
            content = _fetch_lesson_plan(filename)
            lesson_payloads.append({
                "filename": filename,
                "lesson1": content.get("lesson1", ""),
                "lesson2": content.get("lesson2", ""),
                "lesson3": content.get("lesson3", "")
            })
        except requests.RequestException as err:
            load_errors.append(f"Failed to load {filename}: {err}")
        except (ValueError, json.JSONDecodeError) as err:
            load_errors.append(f"Invalid JSON in {filename}: {err}")

    return lesson_payloads, load_errors


@app.route('/displayLessonPage')
def displayLessonPage():
    lesson_payloads, load_errors = _load_all_lesson_payloads()

    return render_template(
        'displayLesson.html',
        lessons=lesson_payloads,
        errors=load_errors
    )
@app.route('/adminHomePage')
def adminHomePage():
    return render_template('adminHomePage.html')

@app.route('/quizPage')
def quizPage():
    lesson_payloads, load_errors = _load_all_lesson_payloads()
    errors = list(load_errors)

    quiz_data: Dict[str, Dict[str, object]] = {}
    if not errors:
        try:
            quiz_data = _generate_quiz_from_lessons(lesson_payloads)
        except ValueError as parse_err:
            errors.append(f"Unable to parse quiz from model output: {parse_err}")
        except requests.RequestException as req_err:
            errors.append(f"Failed to call Azure OpenAI: {req_err}")

    return render_template('quiz.html', quiz=quiz_data, errors=errors)
@app.route('/userHomepage')
def userHomepage():
    return render_template('userHomepage.html')

def _strip_code_fence(raw_content: str) -> str:
    content = raw_content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?", "", content, count=1, flags=re.IGNORECASE).strip()
        if content.endswith("```"):
            content = content[:-3].strip()
    return content


def _extract_first_json_block(content: str) -> Optional[str]:
    match = re.search(r"\{.*\}", content, re.DOTALL)
    return match.group(0) if match else None


def _fallback_key_extraction(content: str, keys) -> dict:
    extracted = {}
    for key in keys:
        pattern = rf'"{key}"\s*:\s*"(?P<value>.*?)"'
        match = re.search(pattern, content, re.DOTALL)
        if match:
            value = re.sub(r"\s+", " ", match.group("value")).strip()
            extracted[key] = value
    return extracted


def _parse_model_payload(raw_content, keys):
    if isinstance(raw_content, dict):
        return {key: raw_content.get(key, "") for key in keys}

    if not isinstance(raw_content, str):
        raise ValueError("Model response content is not string or dict.")

    content = _strip_code_fence(raw_content)

    json_candidate = _extract_first_json_block(content)
    if json_candidate:
        try:
            parsed = json.loads(json_candidate)
            return {key: parsed.get(key, "") for key in keys}
        except json.JSONDecodeError:
            pass

    extracted = _fallback_key_extraction(content, keys)
    if extracted:
        return {key: extracted.get(key, "") for key in keys}

    raise ValueError("Unable to parse expected members from model response.")


def _split_sas_url(sas_url: str) -> Tuple[str, str]:
    try:
        base, query = sas_url.split("?", 1)
    except ValueError as exc:
        raise ValueError("Invalid SAS URL format; missing query string.") from exc
    return base.rstrip("/"), query


def _build_blob_url(filename: str) -> str:
    base, query = _split_sas_url(LESSON_PLAN_SAS_URL)
    return f"{base}/{filename}?{query}"


def _fetch_lesson_plan(filename: str) -> Dict[str, str]:
    blob_url = _build_blob_url(filename)
    response = requests.get(blob_url, timeout=30)
    response.raise_for_status()
    return response.json()


def _generate_quiz_from_lessons(lesson_payloads: List[Dict[str, object]]) -> Dict[str, Dict[str, object]]:
    if not lesson_payloads:
        raise ValueError("No lesson data available to generate quiz.")

    prompt_content = json.dumps(lesson_payloads, ensure_ascii=False)
    system_prompt = (
        "Imagine you are an onboarding course maker creating assessments for new employees.\n"
        "Using the provided lesson plans, produce a JSON object with exactly nine entries "
        "named q1 through q9. Each entry must be an object containing:\n"
        '- "question": a concise true/false question assessing comprehension of the lessons\n'
        '- "answer": a boolean true or false indicating the correct answer\n'
        "Keep every question grounded in the lesson details and avoid repeating the same fact."
    )

    api_url = (
        "https://helloworld3028727102.openai.azure.com/openai/deployments/"
        "gpt-4o-mini/chat/completions?api-version=2025-01-01-preview"
    )
    headers = {
        "Content-Type": "application/json",
        "api-key": AZURE_OPENAI_API_KEY,
    }
    payload = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt_content}
        ]
    }

    response = requests.post(api_url, headers=headers, json=payload, timeout=120)
    response.raise_for_status()

    api_response = response.json()
    raw_content = api_response['choices'][0]['message']['content']

    quiz_payload = _parse_model_payload(raw_content, QUIZ_KEYS)

    normalized: Dict[str, Dict[str, object]] = {}
    for key, value in quiz_payload.items():
        if isinstance(value, dict):
            question = value.get("question", "")
            answer = value.get("answer", "")
        else:
            question = str(value)
            answer = ""

        if isinstance(answer, str):
            answer_normalized = answer.strip().lower() in {"true", "t", "yes", "1"}
        else:
            answer_normalized = bool(answer)

        normalized[key] = {
            "question": question,
            "answer": answer_normalized,
        }

    if len(normalized) != len(QUIZ_KEYS):
        missing = set(QUIZ_KEYS) - set(normalized.keys())
        raise ValueError(f"Quiz output missing keys: {', '.join(sorted(missing))}")

    return normalized


@app.route('/lessonMaker', methods=['POST'])
def lessonMaker():
    data = request.get_json()   
    profession = data["profession"]
    skill = data["skill"]
    prompt = """lesson1 will be an robust explaining of how the skill is used in the profession
lesson2 will be a in-depth demonstration on how to complete 1 or 2 very basics within that profession using the skills
lesson3 will be identify more difficult tasks and projects done with the user and give advice on how to approach these more diffuclt tasks and what the projects actually enta
"""
    system_prompt = f"Imagine you are on-board course maker and you have to create a lesson plan for new employees to prepared for their new job. Based on how the skill of {skill} is used in the profession of {profession} please make json with the parts labled lesson1, lesson2, and lesson3. However, within those 3 basics members should be just should be just a string. no further breakdowns beyond those 3 members. each explaination should be paragraph of depth"
    api_url = f"https://helloworld3028727102.openai.azure.com/openai/deployments/gpt-4o-mini/chat/completions?api-version=2025-01-01-preview"
    headers = {
        "Content-Type": "application/json",
        "api-key": AZURE_OPENAI_API_KEY,
    }
    data = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ]
    }
    try:
        response = requests.post(api_url, headers=headers, json=data, timeout=120)
        if response.status_code != 200:
            return jsonify({"error": "Bad call response", "status_code": response.status_code}), 502

        api_response = response.json()
        raw_content = api_response['choices'][0]['message']['content']
        try:
            lessons = _parse_model_payload(raw_content, LESSON_KEYS)
        except ValueError as parse_err:
            return jsonify({"error": "Unable to parse lessons", "details": str(parse_err), "raw": raw_content}), 502

        return jsonify(lessons)
    except requests.RequestException as e:
        return jsonify({"error": "Request to Azure OpenAI failed.", "details": str(e)}), 502
@app.route('/chatBot', methods=['POST'])
def chatbot():
    data = request.get_json()
    content = data["question"]
    profession = data["profession"]
    prompt = content
    system_prompt = f"Imagine you are a helpful assistant with expert understand of the role of {profession} in American Airlines"
    api_url = f"https://helloworld3028727102.openai.azure.com/openai/deployments/gpt-4o-mini/chat/completions?api-version=2025-01-01-preview"
    headers = {
        "Content-Type": "application/json",
        "api-key": AZURE_OPENAI_API_KEY,
    }
    data = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ]
    }
    try:
        response = requests.post(api_url, headers=headers, json=data, timeout=120)
        if response.status_code == 200:
            api_response = response.json()
            content = api_response['choices'][0]['message']['content']
            return jsonify({"answer": content})
        else:
            return f"Bad call response code {response.status_code}"
    except requests.RequestException as e:
        return jsonify({"error": "Request to Azure OpenAI failed.", "details": str(e)}), 502

@app.route("/getEmployee", methods=["POST"])
def get_employee():
    data = request.get_json(silent=True) or {}
    emp_id = data.get("EID", "").strip()
    if not emp_id:
        return jsonify({"error": "Missing EID"}), 400
    emp = employees.get(emp_id)
    if not emp:
        return jsonify({"error": "Employee not found"}), 404

    return jsonify(emp.info())


if __name__ == '__main__':
    app.run(debug=True)
