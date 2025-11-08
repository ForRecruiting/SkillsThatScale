from flask import Flask, jsonify
from seed_employees import employees
app = Flask(__name__)


# Routes

@app.route("/")
def home():
    return jsonify({"message": "ADEPT-IT Employee Database Running!"})


@app.route("/employee/<emp_id>", methods=["GET"])
def get_employee(emp_id):
    emp = employees.get(emp_id)
    if emp:
        return jsonify(emp.to_dict())
    return jsonify({"error": "Employee not found"}), 404


@app.route("/employees", methods=["GET"])
def get_all_employees():
    return jsonify([emp.to_dict() for emp in employees.values()])


# Run the server

if __name__ == "__main__":
    app.run(debug=True)
