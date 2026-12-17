import os
import tempfile

os.environ["DVC_DATA_DIR"] = tempfile.mkdtemp()
os.environ["DVC_LLM_PROVIDER"] = "none"  # isolated tests do not require a running local Ollama service
