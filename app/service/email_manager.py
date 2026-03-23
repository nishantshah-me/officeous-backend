from concurrent.futures import ThreadPoolExecutor


class EmailManager:
    def __init__(self, email_sender, max_workers=2):
        self.email_sender = email_sender
        self.max_workers = max_workers
        self.executor = ThreadPoolExecutor(max_workers=self.max_workers)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        # Ensure that all pending tasks are completed and shutdown is called
        self.executor.shutdown(wait=True)

    def send_email_async(self, msg):
        future = self.executor.submit(self.email_sender.send_email, msg)
        future.add_done_callback(self._handle_result)

    def _handle_result(self, future):
        try:
            future.result()  # This will raise exceptions if any occurred
        except Exception as e:
            print(f"An error occurred during email sending: {e}")


