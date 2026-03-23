import asyncio
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler

from app.dependencies import get_db
from .tasks import generate_monthly_attendance, process_expired_workflow_steps, update_employee_lwp_attendance, insert_leave_employee_balance, \
    send_notification_to_employee, adjust_previous_year_positive_leaves
import pytz

# Initialize the scheduler
scheduler = BackgroundScheduler(timezone=pytz.timezone('Asia/Kolkata'))


def monthly_insert_leave_task():
    try:
        db = next(get_db())
        insert_leave_employee_balance(db)
    except Exception as e:
        print(f"Error in monthly_insert_leave_task: {e}")
    finally:
        db.close()


def employee_lwp_task():
    try:
        db = next(get_db())
        update_employee_lwp_attendance(db)
    except Exception as e:
        print(f"Error in employee_lwp_task: {e}")
    finally:
        db.close()


def send_notification_task():
    try:
        db = next(get_db())
        send_notification_to_employee(db)
    except Exception as e:
        print(f"Error in send_notification_task: {e}")
    finally:
        db.close()

def monthly_attendance_task():
    try:
        db = next(get_db())
        asyncio.run(generate_monthly_attendance(db))
    except Exception as e:
        print(f'Error in monthly_attendance_task: {e}')
    finally:
        db.close()
        

def expired_workflow_step_task():
    try:
        db = next(get_db())
        process_expired_workflow_steps(db)
    except Exception as e:
        print(f'Error in expired workflow step: {e}')
    finally:
        db.close()


# scheduler.add_job(
#     monthly_insert_leave_task,
#     'cron',
#     day=2,
#     month="1,6",
#     hour=23,
#     minute=59,
#     id="monthly_insert_leave_task"
# )

scheduler.add_job(
    monthly_insert_leave_task,
    "cron",
    day=2,
    hour=23,
    minute=59,
    id="monthly_insert_leave_task"
)

# Run employee_lwp_task every day at midnight after 12 PM
# scheduler.add_job(
#     employee_lwp_task,monthly_attendance_task
#     'cron',
#     hour=9,  # Midnight
#     minute=46,  # After 12 PM
#     id="employee_lwp_task"
# )

# scheduler.add_job(
#     send_notification_task,
#     'cron',
#     hour=22,
#     minute=15,
#     id="send_notification_task"
# )


scheduler.add_job(
    monthly_attendance_task,
    'cron',
    hour=23,
    minute=00,
    id='monthly_attendance_task'
)


# scheduler.add_job(
#     adjust_previous_year_positive_leaves,
#     'date',
#     run_date=datetime.now().replace(hour=15, minute=15, second=0),
#     id="remove_extra_casual_leaves_above_nine"
# )

scheduler.add_job(
    expired_workflow_step_task,
    'cron',
    hour='7-23/4',
    minute=0,
    id='expired_workflow_step_task'
)