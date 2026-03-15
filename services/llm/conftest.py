# conftest.py — makes `services/llm` the root for test imports
import sys
import os

# Insert the services/llm directory so `app` resolves as a top-level package
sys.path.insert(0, os.path.dirname(__file__))
