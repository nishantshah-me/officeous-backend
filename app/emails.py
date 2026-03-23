import os

from app.service.email_service import EmailSender
from app.utils import convert_date_to_dd_mmm


async def send_employee_online_notification(first_name, last_name, email, current_date):
    absent_html_path = os.path.abspath("app/template/online_for_day.html")
    current_date = await convert_date_to_dd_mmm(current_date)
    data = {
        "date": current_date,
        "employee_name": first_name + " " + last_name
    }
    email_service = EmailSender()
    msg = email_service.create_message_container(
        [email, "lead@hexafoldtech.com", "nishant.shah@hexafoldtech.com"],
        f"Online for the day - {data.get('employee_name')} - {current_date}",
        absent_html_path, data
    )
    email_service.send_email(msg)


async def send_employee_offline_notification(first_name, last_name, email, mobile_no, current_date):
    absent_html_path = os.path.abspath("app/template/offline_for_day.html")
    current_date = await convert_date_to_dd_mmm(current_date)
    data = {
        "date": current_date,
        "mobile": mobile_no,
        "employee_name": first_name + " " + last_name
    }
    email_service = EmailSender()
    msg = email_service.create_message_container(
        [email, "lead@hexafoldtech.com", "nishant.shah@hexafoldtech.com"],
        f"Offline for the day - {data.get('employee_name')} - {current_date}",
        absent_html_path, data
    )
    email_service.send_email(msg)
