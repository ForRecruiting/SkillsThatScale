from flask import Flask, request, jsonify, render_template
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
import requests
import os
import json
import re
import base64
from pathlib import Path
from typing import Optional, List, Dict, Tuple
from PIL import Image, ImageDraw, ImageFont
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
LESSON_PLAN_SAS_URL = "https://compscihowto.blob.core.windows.net/skillsthatscale?sp=rl&st=2025-11-07T23:12:14Z&se=2025-11-08T07:27:14Z&sv=2024-11-04&sr=c&sig=xWHvS5R6ML%2BIFL3wwcPHtzv1JT4LMAGwq%2FSjmTg7am0%3D"
DEFAULT_LESSON_PLAN_FILES = ["lessonPlan1.json", "lessonPlan2.json", "lessonPlan3.json"]
APP_ROOT = Path(__file__).resolve().parent

LOCAL_LESSON_FILES = [name for name in DEFAULT_LESSON_PLAN_FILES if (APP_ROOT / name).exists()]
LESSON_PLAN_FILES = LOCAL_LESSON_FILES if LOCAL_LESSON_FILES else DEFAULT_LESSON_PLAN_FILES[:]
LESSON_IMAGE_DIR = APP_ROOT / "static" / "assets" / "lesson_images"
LESSON_IMAGE_DIR.mkdir(parents=True, exist_ok=True)

AZURE_FLUX_ENDPOINT = os.getenv(
    "AZURE_FLUX_ENDPOINT",
    "https://ahmed-mcpd6712-northcentralus.services.ai.azure.com/openai/deployments/FLUX.1-Kontext-pro/images/generations?api-version=2025-04-01-preview"
)
AZURE_FLUX_API_KEY = os.getenv(
    "AZURE_FLUX_API_KEY",
    "4LkQSpjnAn34GARv8WWpidIC9V0Cs9b51Sg1b0xKZ4MGOtGwYxCzJQQJ99BGACHrzpqXJ3w3AAAAACOG73QF"
)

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
@app.route('/api/quiz', methods=['POST'])
def quiz_api():
    lesson_payloads, load_errors = _load_all_lesson_payloads()
    if load_errors:
        return jsonify({"errors": load_errors}), 502
    try:
        quiz_data = _generate_quiz_from_lessons(lesson_payloads)
    except ValueError as parse_err:
        return jsonify({"errors": [f"Unable to parse quiz from model output: {parse_err}"]}), 502
    except requests.RequestException as req_err:
        return jsonify({"errors": [f"Failed to call Azure OpenAI: {req_err}"]}), 502

    return jsonify({"quiz": quiz_data})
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


def _slugify(value: str, fallback: str = "lesson") -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return slug or fallback


def _create_placeholder_image(path: Path, title: str, subtitle: str) -> None:
    width, height = 1024, 1024
    background_color = (237, 242, 247)
    accent_color = (193, 16, 55)
    text_color = (40, 40, 40)

    image = Image.new("RGB", (width, height), color=background_color)
    draw = ImageDraw.Draw(image)
    font_large = ImageFont.load_default()
    font_small = ImageFont.load_default()

    draw.rectangle([(60, 120), (width - 60, height - 120)], outline=accent_color, width=6)
    draw.text((100, 200), f"{title}", fill=text_color, font=font_large)
    draw.text((100, 260), f"{subtitle}", fill=accent_color, font=font_small)
    draw.text((100, 340), "Image generation unavailable.", fill=text_color, font=font_small)
    draw.text((100, 380), "This placeholder is automatically generated.", fill=text_color, font=font_small)

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG")


def _generate_lesson_image(prompt_text: str, profession: str, skill: str, lesson_idx: int) -> str:
    filename = f"{_slugify(profession)}_{_slugify(skill)}_lesson{lesson_idx}.png"
    file_path = LESSON_IMAGE_DIR / filename

    if not AZURE_FLUX_API_KEY:
        _create_placeholder_image(file_path, skill.title(), f"Lesson {lesson_idx}")
        return f"/static/assets/lesson_images/{filename}"

    try:
        headers = {
            "Content-Type": "application/json",
            "api-key": AZURE_FLUX_API_KEY,
        }
        payload = {
            "prompt": prompt_text,
            "size": "1024x1024",
            "n": 1,
        }
        response = requests.post(AZURE_FLUX_ENDPOINT, headers=headers, json=payload, timeout=180)
        response.raise_for_status()
        payload_json = response.json()

        image_b64 = None
        if isinstance(payload_json, dict):
            if "data" in payload_json and payload_json["data"]:
                image_b64 = payload_json["data"][0].get("b64_json")
            elif "images" in payload_json and payload_json["images"]:
                image_b64 = payload_json["images"][0].get("b64_json")
            elif "image_base64" in payload_json:
                image_b64 = payload_json.get("image_base64")

        if not image_b64:
            raise ValueError("Image generation response missing base64 content.")

        image_bytes = base64.b64decode(image_b64)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(file_path, "wb") as outfile:
            outfile.write(image_bytes)
    except Exception as err:
        _create_placeholder_image(file_path, skill.title(), f"Lesson {lesson_idx}")

    return f"/static/assets/lesson_images/{filename}"


def _fetch_lesson_plan(filename: str) -> Dict[str, str]:
    remote_error: Optional[str] = None

    if LESSON_PLAN_SAS_URL:
        try:
            blob_url = _build_blob_url(filename)
            response = requests.get(blob_url, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as http_err:
            remote_error = f"HTTP error fetching {filename}: {http_err}"
        except requests.RequestException as req_err:
            remote_error = f"Request error fetching {filename}: {req_err}"
        except ValueError as decode_err:
            remote_error = f"Invalid JSON in remote {filename}: {decode_err}"

    local_path = APP_ROOT / filename
    if local_path.exists():
        with local_path.open(encoding="utf-8") as handle:
            return json.load(handle)

    message = remote_error or f"Lesson plan {filename} not found locally."
    raise ValueError(message)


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

        lesson_images: Dict[str, str] = {}
        for idx, key in enumerate(LESSON_KEYS, start=1):
            lesson_text = lessons.get(key, "")
            if lesson_text:
                prompt = (
                    f"Educational, photo-realistic illustration for the {profession} profession "
                    f"focused on the skill {skill}. Lesson detail: {lesson_text}"
                )
            else:
                prompt = (
                    f"Educational illustration for the {profession} profession focusing on {skill}. "
                    f"Create a classroom scene highlighting practical learning."
                )
            lesson_images[key] = _generate_lesson_image(prompt, profession, skill, idx)

        payload = dict(lessons)
        payload["lesson_images"] = lesson_images
        return jsonify(payload)
    except requests.RequestException as e:
        return jsonify({"error": "Request to Azure OpenAI failed.", "details": str(e)}), 502
@app.route('/chatBot', methods=['POST'])
def chatbot():
    data = request.get_json()
    content = data.get("question", "")
    profession = data.get("profession", "")
    if not content:
        return jsonify({"error": "Missing question payload."}), 400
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
        response.raise_for_status()
    except requests.HTTPError as http_err:
        status_code = http_err.response.status_code if http_err.response else 502
        return jsonify({"error": f"Azure OpenAI returned {status_code}: {http_err}"}), status_code
    except requests.RequestException as e:
        return jsonify({"error": "Request to Azure OpenAI failed.", "details": str(e)}), 502
    try:
        api_response = response.json()
    except ValueError as decode_err:
        return jsonify({"error": "Invalid JSON received from Azure OpenAI.", "details": str(decode_err)}), 502
    try:
        content = api_response['choices'][0]['message']['content']
    except (KeyError, IndexError, TypeError):
        return jsonify({"error": "Unexpected response format from Azure OpenAI.", "raw": api_response}), 502
    return jsonify({"answer": content})

engine = create_engine("sqlite:///onboarding.db", echo=False)
Base = declarative_base()
Session = sessionmaker(bind=engine)
session = Session()

# define tables
class Job(Base):
    __tablename__ = "jobs"
    id = Column(Integer, primary_key=True)
    title = Column(String, nullable=False)
    department = Column(String, nullable=False)
    employees = relationship("Employee", back_populates="job")

class Employee(Base):
    __tablename__ = "employees"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    employee_id = Column(String, unique=True, nullable=False)
    job_id = Column(Integer, ForeignKey("jobs.id"))
    job = relationship("Job", back_populates="employees")

# create tables
Base.metadata.create_all(engine)

# reate job 
it_job = session.query(Job).filter_by(title="AA Adept IT Program", department="IT").first()
if not it_job:
    it_job = Job(title="AA Adept IT Program", department="IT")
    session.add(it_job)
    session.commit()

cloud_job = session.query(Job).filter_by(title="Cloud Engineer", department="IT").first()
if not cloud_job:
    cloud_job = Job(title="Cloud Engineer", department="IT")
    session.add(cloud_job)
    session.commit()

#hardcoded employees
employees_data = [
    {"name": "Kobe Hulett", "employee_id": "AA001", "job": it_job},
    {"name": "Amir Fisher", "employee_id": "AA002", "job": it_job},
    {"name": "Supreme Constatine", "employee_id": "AA003", "job": cloud_job},
    {"name": "Ahmed kiel-kamil", "employee_id": "AA004", "job": it_job},
]

# insert only if missing 
for data in employees_data:
    existing = session.query(Employee).filter_by(employee_id=data["employee_id"]).first()
    if not existing:
        emp = Employee(name=data["name"], employee_id=data["employee_id"], job=data["job"])
        session.add(emp)
session.commit()


@app.route("/getEmployee", methods=["POST"])
def get_employee():
    data = request.get_json(silent=True) or {}
    emp_id = data.get("EID", "").strip()
    if not emp_id:
        return jsonify({"error": "Missing EID"}), 400
    emp = session.query(Employee).filter_by(employee_id=emp_id).first()
    if emp:
        return jsonify({
            "name": emp.name,
            "job_title": emp.job.title
        })
    else:
        return jsonify({"error": "Employee not found"}), 404




if __name__ == '__main__':
    app.run(debug=True)
