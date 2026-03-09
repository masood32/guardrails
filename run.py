"""
Convenience runner — starts both FastAPI and Streamlit.
Usage:  python run.py
"""

import subprocess
import sys
import os
import threading
import time


def run_api():
    subprocess.run(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"],
        cwd=os.path.dirname(__file__),
    )


def run_ui():
    time.sleep(3)  # wait for API to be ready
    subprocess.run(
        [sys.executable, "-m", "streamlit", "run", "frontend/app.py", "--server.port", "8501"],
        cwd=os.path.dirname(__file__),
    )


if __name__ == "__main__":
    print("Starting FastAPI on http://localhost:8000")
    print("Starting Streamlit on http://localhost:8501")

    api_thread = threading.Thread(target=run_api, daemon=True)
    api_thread.start()

    run_ui()
