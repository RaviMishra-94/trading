from logzero import logger
import requests
import json
import os


script_dir = os.path.dirname(os.path.abspath(__file__))
cred_path = os.path.join(script_dir, 'creds.json')

class AlertBot:
    def __init__(self):
        self.bot_token = None
        self.chat_id = None
        self.cred_path = cred_path
        self.load_config()

    def send_message(self, message):
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        data = {
            "chat_id": self.chat_id,
            "text": message
        }
        response = requests.post(url, data=data)
        print(response.text)

    def load_config(self):
        try:
            with open(self.cred_path, 'r') as file:
                config = json.load(file)
            self.bot_token = config['bot_token']
            self.chat_id = config['chat_id']
        except Exception as error:
            logger.error(f"An error occurred while loading configuration: {error}")