from job import Job
from rotation import Rotation


class Employee:
    def __init__(self, emp_id, name, job: Job, rotation: Rotation):
        self.emp_id = emp_id
        self.name = name
        self.job = job
        self.rotation = rotation

    def to_dict(self):
        return {
            "id": self.emp_id,
            "name": self.name,
            "job_title": self.job.title,
            "department": self.job.department,
            "rotation_year": self.rotation.year,
            "rotation_description": self.rotation.description
        }
