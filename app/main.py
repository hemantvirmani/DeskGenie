"""
Desktop AI Agent - Web Server Entry Point

Copyright (c) 2026 Hemant Virmani. All rights reserved.

Licensed under the MIT License. See LICENSE file in the project root.

This is a hobbyist open-source project for educational purposes.
The software performs file system operations that may modify or delete files.
ALWAYS BACKUP IMPORTANT FILES BEFORE USING THIS SOFTWARE.

The authors are not responsible for any data loss or damages that may occur.
"""

import sys
import warnings
import logging
from pathlib import Path

# Add project root to path for direct script execution
_project_root = Path(__file__).parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from colorama import init

# Initialize colorama for Windows compatibility
init(autoreset=True)

# Suppress asyncio event loop cleanup warnings (common on HF Spaces and Python 3.13+)
warnings.filterwarnings('ignore', message='.*Invalid file descriptor.*')
warnings.filterwarnings('ignore', category=ResourceWarning)
logging.getLogger('asyncio').setLevel(logging.ERROR)

# Suppress the BaseEventLoop.__del__ AttributeError on shutdown (Python 3.13 issue)
import atexit
import gc
@atexit.register
def _cleanup():
    gc.collect()

# Import configuration
from app import config

# Apply log level from config.json (before any other logging calls)
from utils.user_config import get_log_level as _get_log_level
logging.basicConfig(level=_get_log_level())

from resources.log_strings import CLIMessages as CLI


def main() -> None:
    """Start the FastAPI/uvicorn web server."""
    import uvicorn
    from app.genie_api import app

    print(CLI.SECTION_SEPARATOR)
    print(CLI.LAUNCHING_UI)
    print(CLI.BACKEND_API)
    print(CLI.FRONTEND_PRODUCTION)
    print(CLI.DEV_INSTRUCTIONS)

    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
