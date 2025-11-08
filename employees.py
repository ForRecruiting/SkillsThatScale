from job import Job
from rotation import Rotation


class Employee:
    def __init__(self, emp_id, name, job: Job, rotation: Rotation):
        self.emp_id = emp_id
        self.name = name
        self.job = job
        self.rotation = rotation

    def info(self):
        return {
            "name": self.name,
            "job_title": self.job.title,
        }
