from flask import Flask, request, jsonify, render_template
import requests
import time
import os
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")

app = Flask(__name__)


@app.route('/index')
def index():
    return render_template('index.html')
@app.route('/')
def chatbotPage():
    return render_template('chatbot.html')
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
        if response.status_code == 200:
            api_response = response.json()
            content = api_response['choices'][0]['message']['content']
            lesson1 = content['lesson1']
            lesson2 = content['lesson2']
            lesson3 = content['lesson3']
            return jsonify({"lesson1": lesson1, "lesson2": lesson2, "lesson3": lesson3})
        else:
            return f"Bad call response code {response.status_code}"
    except requests.RequestException as e:
        last_err = RuntimeError(f"Request to Azure OpenAI failed: {e}")
        time.sleep(delay_seconds)
        delay_seconds *= 2
        return last_err
@app.route('/quizMaker', methods=['POST'])
def quizMaker():
    data = request.get_json()
    content = str(data)
    prompt = content
    system_prompt = """Imagine you are on-board course maker and you have to create a lesson plan for new employees to prepared for their new job.
Based on the following lesson plan please make a json with 3 true false quiz questions to test the employee on their knowledge of the topic labeled q1, q2, q3.
with each q their should be one member for the question it self called question and one member for the answer it self called answer that is either (true) for the true ones and (false) for the false ones"""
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
            question1 = content['q1']['question']
            question2 = content['q2']['question']
            question3 = content['q3']['question']
            answer1 = content['q1']['answer']
            answer2 = content['q2']['answer']
            answer3 = content['q3']['answer']
            return jsonify({"question1": question1, "answer1": answer1, "question2": question2, "answer2": answer2, "question3": question3, "answer3": answer3})
        else:
            return f"Bad call response code {response.status_code}"
    except requests.RequestException as e:
        last_err = RuntimeError(f"Request to Azure OpenAI failed: {e}")
        time.sleep(delay_seconds)
        delay_seconds *= 2
        return last_err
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
        last_err = RuntimeError(f"Request to Azure OpenAI failed: {e}")
        time.sleep(delay_seconds)
        delay_seconds *= 2
        return last_err
if __name__ == '__main__':
    app.run(debug=True)
