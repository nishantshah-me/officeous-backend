from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db.models import (Employee, Department, Company, SalaryComponents, Holiday,
                           EmployeeLeavesType, Roles, Resource, EmployeeRoles, Permission, DocumentTypes)

SEED_ROLES = {
    "ADMIN": "ADMIN",
}


def seed_db():
    print("Seed db called")
    engine = create_engine(settings.SQLALCHEMY_DATABASE_URI)
    # reminder: for communicating or talking to postgres
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    department_data = [{'name': 'Management', 'department': 'CORE'},
                       {'name': 'Software Development', 'department': 'IT'},
                       {'name': 'DevOps', 'department': 'IT'},
                       {'name': 'Backend Engineer', 'department': 'IT'},
                       {'name': 'Frontend Engineer', 'department': 'IT'},
                       {'name': 'Mobile', 'department': 'IT'},
                       {'name': 'HR', 'department': 'HR'},
                       {'name': 'Accounts', 'department': 'ACCOUNTS'},
                       {'name': 'System Admin', 'department': 'ADMIN'},
                       {'name': 'Sales', 'department': 'SALES'},
                       {'name': 'Marketing', 'department': 'MARKETING'}]

    # Department
    try:
        existing_department = db.query(Department).all()
        if len(existing_department) == 0:
            for item in department_data:
                db.merge(Department(**item))
                db.commit()
    except IntegrityError as e:
        print(e)

    # Employee
    try:
        user1 = None
        existing_employee = db.query(Employee).all()
        if len(existing_employee) == 0:
            # Add seed data logic here using SQLAlchemy ORM
            user1 = Employee(first_name="Nishant", middle_name="Chandrakant", last_name="Shah", employee_id="E2",
                             username=settings.SUPER_ADMIN_USERNAME,
                             department_id="1",
                             job_title="CEO",
                             mobile_no="9819444027",
                             employment_type="FULL_TIME",
                             email="nishant1@hexafoldtech.com")
            user1.set_password(settings.SUPER_ADMIN_PASSWORD)
            db.add(user1)
            db.commit()
    except IntegrityError as e:
        print(e)

    # Company
    try:
        company_data = [
            {"id": 1, "name": "Blueray Automation", "registered_name": "Blueray"},
            {"id": 2, "name": "HexafoldTech", "registered_name": "HexafoldTech"}
        ]
        existing_company = db.query(Company).all()
        if len(existing_company) == 0:
            for item in company_data:
                db.merge(Company(**item))
                db.commit()
    except IntegrityError as e:
        print(e)

    # SalaryComponents
    try:
        salary_component_data = [
            {"component": "base", "percentage": 50, "is_fixed": True, "is_deduction": False},
            {"component": "HRA", "percentage": 25, "is_fixed": True, "is_deduction": False},
            {"component": "conveyance", "percentage": 10, "is_fixed": True, "is_deduction": False},
            {"component": "medical", "percentage": 10, "is_fixed": True, "is_deduction": False},
            {"component": "education", "percentage": 5, "is_fixed": True, "is_deduction": False}]
        existing_salary_components = db.query(SalaryComponents).all()
        if len(existing_salary_components) == 0:
            for item in salary_component_data:
                db.merge(SalaryComponents(**item))
                db.commit()
    except IntegrityError as e:
        print(e)

    # Holidays
    try:
        holiday_data = [
            {"name": "New Year", "date": datetime.strptime("2024-01-01", "%Y-%m-%d")},
            {"name": "Republic Day", "date": datetime.strptime("2024-01-26", "%Y-%m-%d")},
            {"name": "Mahashivratri", "date": datetime.strptime("2024-03-08", "%Y-%m-%d")},
            {"name": "Holi", "date": datetime.strptime("2024-03-25", "%Y-%m-%d")},
            {"name": "Dr Ambedkar Jayanti", "date": datetime.strptime("2024-04-14", "%Y-%m-%d")},
            {"name": "Labour / Maharashtra day", "date": datetime.strptime("2024-05-01", "%Y-%m-%d")},
            {"name": "Independence Day", "date": datetime.strptime("2024-08-15", "%Y-%m-%d")},
            {"name": "Ganesh Chaturti", "date": datetime.strptime("2024-09-07", "%Y-%m-%d")},
            {"name": "Ganaesh Visarjan", "date": datetime.strptime("2024-07-16", "%Y-%m-%d")},
            {"name": "Gandhi Jayanti", "date": datetime.strptime("2024-10-02", "%Y-%m-%d")},
            {"name": "Dussehra", "date": datetime.strptime("2024-10-12", "%Y-%m-%d")},
            {"name": "Diwali", "date": datetime.strptime("2024-10-31", "%Y-%m-%d")},
            {"name": "Diwali", "date": datetime.strptime("2024-11-01", "%Y-%m-%d")},
            {"name": "Bhai Dooj", "date": datetime.strptime("2024-11-02", "%Y-%m-%d")},
            {"name": "Christmas", "date": datetime.strptime("2024-12-25", "%Y-%m-%d")}
        ]
        existing_holiday = db.query(Holiday).all()
        if len(existing_holiday) == 0:
            for item in holiday_data:
                db.merge(Holiday(**item))
                db.commit()
    except IntegrityError as e:
        print(e)

    # EmployeeLeavesType

    try:
        leave_types = [
            {"id": 1, "name": "Sick Leave", "info": "Paid leave for health-related issues."},
            {"id": 2, "name": "Casual Leave", "info": "Unplanned, short-duration leave for personal reasons."},
            {"id": 3, "name": "Annual Leave", "info": "Paid leave provided annually."},
            {"id": 4, "name": "LWP", "info": "Leave Without Pay."}
        ]

        existing_leave = db.query(EmployeeLeavesType).all()
        if len(existing_leave) == 0:
            for item in leave_types:
                db.merge(EmployeeLeavesType(**item))
                db.commit()
    except IntegrityError as e:
        print(e)

    # Document Types

    try:
        document_type_data = [
            {"type": "relieving_letters", "category": "professional"},
            {"type": "salary_slips", "category": "professional"},
            {"type": "10th_marksheet", "category": "educational"},
            {"type": "10th_passing_certificate", "category": "educational"},
            {"type": "12th_marksheet", "category": "educational"},
            {"type": "12th_passing_certificate", "category": "educational"},
            {"type": "grad_marksheet", "category": "educational"},
            {"type": "grad_passing_certificate", "category": "educational"},
            {"type": "post_grad_marksheet", "category": "educational"},
            {"type": "post_grad_passing_certificate","category": "educational",},
            {"type": "additional_marksheet", "category": "educational"},
            {"type": "additional_certificate", "category": "educational"},
            {"type": "pan_card", "category": "personal"},
            {"type": "passport", "category": "personal"},
            {"type": "dob_proof", "category": "personal"},
            {"type": "address_proof_present", "category": "personal"},
            {"type": "address_proof_permanent", "category": "personal"},
            {
                "type": "light_bill_or_telephone_bill_or_maintenance_bill",
                "category": "personal",
            },
            {"type": "bank_account_information", "category": "personal"},
            {"type": "profile_picture", "category": "profile_picture"},
            {"type": "offer_letters", "category": "professional"},
            {"type": "experience_letters", "category": "professional"},
            {"type": "increment_letters", "category": "professional"},
            {
                "type": "previous_company_increment_letters",
                "category": "professional",
            },
            {"type": "questionnaire_hr001", "category": "companies"},
            {"type": "questionnaire_hr003", "category": "companies"},
            {"type": "nda", "category": "companies"},
            {"type": "confirmation_letter", "category": "companies"},
            {"type": "appointment_letter", "category": "companies"},
            {"type": "increment_letter", "category": "companies"},
            {"type": "asset_acceptance_form", "category": "companies"},
            {"type": "new_relieving_letter", "category": "companies"},
            {"type": "new_experience_letter", "category": "companies"},
            {"type": "asset_info_form", "category": "companies"},
            {"type": "asset_invoice", "category": "companies"},
            {"type": "aadhar_card", "category": "personal" },
            {"type": "asset_image", "category": "companies" },
            {"type": "employeesblog", "category": "companies" },
        ]
        document_types = db.query(DocumentTypes).all()
        if len(document_types) == 0:
            for key in document_type_data:
                db.merge(DocumentTypes(**key))
                db.commit()
    except IntegrityError as e:
        print(e)

    # Roles
    try:
        role_data = [{"id": 1, "name": "Owner"}, {"id": 2, "name": "Admin"}, {"id": 3, "name": "Manager"},
                     {"id": 4, "name": "Team Lead"}, {"id": 5, "name": "HR"}, {"id": 6, "name": "User"}]
        existing_role = db.query(Roles).all()
        if len(existing_role) == 0:
            for item in role_data:
                db.merge(Roles(**item))
                db.commit()
        if user1:
            employee_role_data = {
                "employee_id": user1.id,
                "role_id": 1
            }
            db.merge(EmployeeRoles(**employee_role_data))
            db.commit()
    except IntegrityError as e:
        print(e)

    # Resources
    try:
        resource_data = [{"id": 1, "name": "payroll"}, {"id": 2, "name": "employee"}, {"id": 3, "name": "leave"},
                         {"id": 4, "name": "attendance"}, {"id": 5, "name": "permission"}, {"id": 6, "name": "talent"},
                         {"id": 7, "name": "holiday"}]
        existing_resource = db.query(Resource).all()
        if len(existing_resource) == 0:
            for item in resource_data:
                db.merge(Resource(**item))
                db.commit()
    except IntegrityError as e:
        print(e)

    # permisssion
    try:
        owner_permission_data = {"add": True, "view": True, "view_all": True, "view_team": True, "edit": True,
                                 "edit_all": True, "edit_team": True, "delete": True, "delete_all": True,
                                 "delete_team": True, "allow_sensitive": True}
        permission_data = {"add": False, "view": False, "view_all": False, "view_team": False, "edit": False,
                           "edit_all": False, "edit_team": False, "delete": False, "delete_all": False,
                           "delete_team": False, "allow_sensitive": False}
        existing_permission = db.query(Permission).all()
        if len(existing_permission) == 0:
            for role in role_data:
                for resource in resource_data:
                    if role.get("id") == 1:
                        owner_permission_data.update(
                            {"name": resource.get("name"), "resource_id": resource.get("id"), "role_id": 1}
                        )
                        db.merge(Permission(**owner_permission_data))
                    else:
                        permission_data.update(
                            {"name": resource.get("name"), "resource_id": resource.get("id"), "role_id": role.get("id")}
                        )
                        db.merge(Permission(**permission_data))

                    db.commit()
    except IntegrityError as e:
        print(e)
    db.close()
