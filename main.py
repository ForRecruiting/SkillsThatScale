from flask import Flask, request, jsonify, render_template


app = Flask(__name__)


@app.route('/')
def index():
    return render_template('index.html')
@app.route('/llm', methods=['POST'])
def make_sentence():
    data = request.get_json()
    promptP = data["name"]
    sentence = f"My name is {promptP}"
    return jsonify({"content":sentence})


if __name__ == '__main__':
    app.run(debug=True)
