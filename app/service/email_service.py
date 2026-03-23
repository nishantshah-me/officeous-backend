import base64
import os.path
import smtplib
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from string import Template

from app.config import settings


class EmailSender:
    def __init__(self, email_data=None):
        self.smtp_host = settings.SMTP_HOST
        self.smtp_port = settings.SMTP_PORT
        self.smtp_email = settings.SMTP_EMAIL
        self.smtp_pass = settings.SMTP_PASS
        self.email_data = email_data
        self.hrms_link = settings.HRMS_LINK
        self.template_file = os.path.abspath("app/template/email.html")
        self.image_logo = os.path.abspath("app/template/images/logo.png")
        self.image_logo_name = os.path.abspath("app/template/images/logo_name.png")
        self.forget_password_template = os.path.abspath("app/template/forget_email.html")

    def load_template(self, template_file):
        with open(template_file, "r") as file:
            return Template(file.read())

    def attach_images(self, msg):
        # Attach logo image
        with open(self.image_logo, 'rb') as logo_file:
            logo_data = logo_file.read()
            logo_mime = MIMEImage(logo_data)
            logo_mime.add_header('Content-ID', '<logo>')
            logo_mime.add_header('Content-Disposition', 'attachment', filename='logo.png')
            msg.attach(logo_mime)

        # Attach logo name image
        with open(self.image_logo_name, 'rb') as logo_name_file:
            logo_name_data = logo_name_file.read()
            logo_name_mime = MIMEImage(logo_name_data)
            logo_name_mime.add_header('Content-ID', '<logo_name>')
            logo_name_mime.add_header('Content-Disposition', 'attachment', filename='logo_name.png')
            msg.attach(logo_name_mime)

    def change_password_email(self):
        # Load HTML template
        html_template = self.load_template(self.template_file)

        # Replace placeholders with actual values
        email_content = html_template.safe_substitute(
            Username=self.email_data.get("username"),
            Password=self.email_data.get("password"),
            HRMS_Link=self.hrms_link,
            first_name=self.email_data.get("first_name")
        )

        # Compose message
        msg = MIMEMultipart()
        msg['From'] = self.smtp_email
        msg['To'] = ', '.join(list(filter(lambda item: item is not None, self.email_data.get("recipients"))))
        msg['Subject'] = 'Welcome To Hexafold'

        # Attach HTML content
        msg.attach(MIMEText(email_content, 'html'))

        # Attach images
        self.attach_images(msg)
        return msg

    def attached_logo(self, email_content):
        with open(self.image_logo, "rb") as logo_file:
            logo_data = logo_file.read()
            logo_base64 = base64.b64encode(logo_data).decode("utf-8")

            # Convert logo_name.png to Base64
        with open(self.image_logo_name, "rb") as logo_name_file:
            logo_name_data = logo_name_file.read()
            logo_name_base64 = base64.b64encode(logo_name_data).decode("utf-8")

        email_content = email_content.replace("[logo_base64]", logo_base64).replace("[logo_name_base64]",
                                                                                    logo_name_base64)
        return email_content

    def forget_password_email_content(self, type="web"):
        html_template = self.load_template(self.forget_password_template)

        # Replace placeholders with actual values
        if type == "mobile":
            email_content = html_template.safe_substitute(
                Username=self.email_data.get("username"),
                Password=self.email_data.get("otp"),
                first_name=self.email_data.get("first_name")
            )
        else:
            email_content = html_template.safe_substitute(
                Username=self.email_data.get("username"),
                Password=self.email_data.get("password"),
                first_name=self.email_data.get("first_name")
            )
        with open(self.image_logo, "rb") as logo_file:
            logo_data = logo_file.read()
            logo_base64 = base64.b64encode(logo_data).decode("utf-8")

            # Convert logo_name.png to Base64
        with open(self.image_logo_name, "rb") as logo_name_file:
            logo_name_data = logo_name_file.read()
            logo_name_base64 = base64.b64encode(logo_name_data).decode("utf-8")

        email_content = email_content.replace("[logo_base64]", logo_base64).replace("[logo_name_base64]",
                                                                                    logo_name_base64)
        # Compose message
        msg = MIMEMultipart()
        msg['From'] = self.smtp_email
        msg['To'] = ', '.join(self.email_data.get("recipients"))
        msg['Subject'] = 'Forget Password'

        # Attach HTML content
        msg.attach(MIMEText(email_content, 'html'))
        return msg

    def create_message_container(self, receiver_email, subject, html_file, data):
        html_template = self.load_template(html_file)
        email_content = html_template.safe_substitute(data)
        email_content = self.attached_logo(email_content)
        msg = MIMEMultipart('alternative')
        msg['From'] = self.smtp_email
        msg['To'] = ', '.join(receiver_email)
        msg['Subject'] = subject
        msg.attach(MIMEText(email_content, 'html'))
        return msg

    def send_email(self, msg):
        try:
            # Connect to SMTP server
            with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                server.starttls()  # Use TLS
                server.login(self.smtp_email, self.smtp_pass)
                server.send_message(msg)

        except Exception as e:
            print(f"An error occurred while sending email: {e}")

    def send_employee_online_notification(self):
        present_html_path = os.path.abspath("app/template/online_for_day.html")
        current_date = self.email_data.get("current_date")
        data = {
            "date": current_date,
            "employee_name": self.email_data.get('first_name') + " " + self.email_data.get('last_name')
        }
        email = self.email_data.get("email")
        if email:
            return self.create_message_container(
                [email, "lead@hexafoldtech.com", "nishant.shah@hexafoldtech.com"],
                f"Online for the day - {data.get('employee_name')} - {current_date}",
                present_html_path, data
            )
        return None

    def send_employee_offline_notification(self):
        offline_html_path = os.path.abspath("app/template/offline_for_day.html")
        current_date = self.email_data.get("current_date")
        data = {
            "date": current_date,
            "employee_name": self.email_data.get('first_name') + " " + self.email_data.get('last_name'),
            "mobile": self.email_data.get('mobile_no')
        }
        email = self.email_data.get("email")
        if email:
            return self.create_message_container(
                [email, "lead@hexafoldtech.com", "nishant.shah@hexafoldtech.com"],
                f"Offline for the day - {data.get('employee_name')} - {current_date}",
                offline_html_path, data
            )
        return None

    def send_email_otp(self, otp):
        otp_html_path = os.path.abspath("app/template/email_verification.html")
        email = self.email_data.get("email")
        if email:
            data = {
                "otp": otp,
            }      
        return self.create_message_container(
                [email], 
                "Your OTP Code",  
                otp_html_path,  
                data 
            )
  
