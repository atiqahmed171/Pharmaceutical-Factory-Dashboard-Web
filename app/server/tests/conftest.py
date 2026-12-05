import os
import tempfile

# one throw-away data directory for the whole test session, set before the app modules are imported
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="pcm-test-")
os.environ["AI_ENABLED"] = "false"
