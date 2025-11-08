from sqlalchemy import create_engine, Column, Integer, String, ForeignKey
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

# database connection 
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

# function to get employee info 
def get_employee_by_id(emp_id):
    emp = session.query(Employee).filter_by(employee_id=emp_id).first()
    if emp:
        print(f"\n Found Employee:")
        print(f"Name: {emp.name}")
        print(f"Employee ID: {emp.employee_id}")
        print(f"Department: {emp.job.department}")
        print(f"Job Title: {emp.job.title}")
    else:
        print(f"\nNo employee found with ID {emp_id}")

# input prompt
emp_id = input("\n Enter Employee ID to look up: ").strip().upper()
get_employee_by_id(emp_id)
