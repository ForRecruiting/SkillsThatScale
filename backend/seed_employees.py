# seed_employees.py
from employees import Employee
from job import Job
from rotation import Rotation

# Predefined jobs
job_cyber = Job("Cybersecurity", "Information Security")
job_data = Job("Data Engineer", "Analytics")

# Rotations
rotation_1 = Rotation("Year 1", "Infrastructure & IT Support")
rotation_2 = Rotation("Year 2", "Cloud & Automation")

# Employees
employees = {
    "E001": Employee("E001", "Kobe Hulett", job_cyber, rotation_1),
    "E002": Employee("E002", "Alyssa Grant", job_data, rotation_2),
}
