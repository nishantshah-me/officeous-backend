import json
from datetime import datetime

import requests


def convert_date_to_dd_mmm(date):
    # Convert date object to string in "DD-MMM" format
    formatted_date = datetime.strftime(date, "%d-%b")
    return formatted_date


def send_slack_message(token, channel_id, message):
    url = "https://slack.com/api/chat.postMessage"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    payload = {
        "channel": channel_id,
        "text": message
    }

    response = requests.post(url, headers=headers, data=json.dumps(payload))
    if response.status_code == 200:
        print("Message sent successfully to Slack!")
    else:
        print(f"Failed to send message. Status code: {response.status_code}")
        print(response.text)


# Replace these values with your Slack API token and channel ID
slack_token = "YOUR_SLACK_API_TOKEN"
channel_to_send = "YOUR_CHANNEL_ID"
message_to_send = "Hello from Python!"

send_slack_message(slack_token, channel_to_send, message_to_send)
