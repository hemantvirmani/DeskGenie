"""
DeskGenie — Entry Point

Modes
-----
GUI mode (default)
    python deskgenie.py
    DeskGenie.exe

Web server mode (no window)
    python deskgenie.py --server
    DeskGenie.exe --server

CLI mode
    python deskgenie.py --query "your query"
    DeskGenie.exe --query "your query"

Dev vs Production
-----------------
In dev  (sys.frozen is False): runs directly, hot paths use source files.
In prod (sys.frozen is True):  PyInstaller bundle, paths resolved via sys._MEIPASS.
"""

import sys
import os

# ---------------------------------------------------------------------------
# 1. Path setup — must happen before any project-relative imports
# ---------------------------------------------------------------------------
_is_frozen: bool = getattr(sys, 'frozen', False)

if _is_frozen:
    _base_dir: str = sys._MEIPASS          # type: ignore[attr-defined]
else:
    # deskgenie.py lives at the project root
    _base_dir = os.path.dirname(os.path.abspath(__file__))

if _base_dir not in sys.path:
    sys.path.insert(0, _base_dir)

# ---------------------------------------------------------------------------
# 1b. The exe has no separate Python, so the execute_python tool runs the exe
#     itself with "-c <code>", as it would run python. Handle that before anything else.
# ---------------------------------------------------------------------------
def _run_code(code: str) -> int:
    """Run code like ``python -c`` and return the exit code."""
    sys.argv = ['-c']
    for stream in (sys.stdout, sys.stderr):
        if stream:
            stream.reconfigure(encoding='utf-8')
    try:
        exec(compile(code, '<string>', 'exec'), {'__name__': '__main__'})
        return 0
    except Exception:
        # Uncaught, this would open an error window and wait for a click
        import traceback
        traceback.print_exc()
        return 1


if _is_frozen and sys.argv[1:2] == ['-c']:
    sys.exit(_run_code(sys.argv[2]))

# ---------------------------------------------------------------------------
# 2. Detect mode
# ---------------------------------------------------------------------------
_is_cli: bool = '--query' in sys.argv
_is_server: bool = '--server' in sys.argv
_is_smoke_test: bool = '--smoke-test' in sys.argv

# ---------------------------------------------------------------------------
# 3. Windows console allocation for non-GUI modes inside a windowed exe.
#    Must happen BEFORE basicConfig so the StreamHandler captures a valid
#    sys.stderr (windowed exes have sys.stderr = None by default).
# ---------------------------------------------------------------------------
if (_is_cli or _is_server) and _is_frozen and sys.platform == 'win32':
    import ctypes
    ctypes.windll.kernel32.AllocConsole()
    sys.stdout = open('CONOUT$', 'w', encoding='utf-8')
    sys.stderr = open('CONOUT$', 'w', encoding='utf-8')
    sys.stdin  = open('CONIN$',  'r', encoding='utf-8')

# ---------------------------------------------------------------------------
# 4. Apply log level from config.json (after console is ready)
# ---------------------------------------------------------------------------
import logging as _logging
from utils.user_config import get_log_level as _get_log_level
_logging.basicConfig(level=_get_log_level())


# ---------------------------------------------------------------------------
# Server mode
# ---------------------------------------------------------------------------
def _run_server() -> None:
    """Start the FastAPI/uvicorn web server without a native window."""
    import uvicorn
    from app.genie_api import app as _app
    from resources.log_strings import CLIMessages as CLI

    print(CLI.SECTION_SEPARATOR)
    print(CLI.LAUNCHING_UI)
    print(CLI.BACKEND_API)
    print(CLI.FRONTEND_PRODUCTION)
    print(CLI.DEV_INSTRUCTIONS)

    uvicorn.run(_app, host="127.0.0.1", port=8000)


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------
def _run_single_query(query: str) -> None:
    import time
    from agents.agents import DeskGenieAgent
    from utils.confirmation import ask_in_console, set_asker
    from utils.langfuse_tracking import track_session
    from resources.log_strings import CLIMessages as CLI

    print(CLI.QUERY_HEADER)
    print(CLI.QUERY_PREFIX.format(query=query))
    print(CLI.QUERY_SEPARATOR)

    set_asker(ask_in_console)
    start_time = time.time()
    with track_session('CLI_Query', {'query_length': len(query), 'mode': 'cli_query'}, query) as span:
        agent = DeskGenieAgent()
        result = agent(query, None)
        if span:
            span.update(output=result)

    elapsed = time.time() - start_time
    print(CLI.QUERY_SEPARATOR.rstrip() + '\n')
    print(CLI.COMPLETED_IN.format(minutes=int(elapsed // 60), seconds=int(elapsed % 60)))
    print(CLI.RESPONSE_PREFIX.format(result=result))
    print(CLI.RESPONSE_SEPARATOR)


# ---------------------------------------------------------------------------
# CLI mode
# ---------------------------------------------------------------------------
def _run_cli() -> None:
    """Handle --query from the command line."""
    import argparse
    from utils.log_streamer import set_global_logger, ConsoleLogger
    from resources.log_strings import CLIMessages as CLI

    set_global_logger(ConsoleLogger(task_id='cli'))

    parser = argparse.ArgumentParser(description='Run the DeskGenie agent.')
    parser.add_argument('--server', action='store_true',
                        help='Run as a web server (API + static files on port 8000).')
    parser.add_argument('--query', type=str,
                        help='Run a single query through the agent.')
    args = parser.parse_args()

    print(CLI.SECTION_SEPARATOR)

    if args.query:
        _run_single_query(args.query)


# ---------------------------------------------------------------------------
# GUI mode
# ---------------------------------------------------------------------------
def _run_gui() -> None:
    """Start the FastAPI server, then open a native pywebview window."""
    import webview
    from windows.single_instance import acquire, focus_existing_window, release
    from windows.server import find_free_port, start_server_thread, wait_for_server
    from windows.tray import create_tray

    # Enforce single instance
    if not acquire():
        focus_existing_window()
        sys.exit(0)

    try:
        port = find_free_port(41955)
        print(f'[DeskGenie] Starting on http://127.0.0.1:{port}')

        start_server_thread(port)

        if not wait_for_server(port):
            print('[DeskGenie] ERROR: Server did not start within 30 seconds. Exiting.')
            sys.exit(1)

        window = webview.create_window(
            'DeskGenie',
            f'http://127.0.0.1:{port}',
            width=1280,
            height=800,
            min_size=(800, 600),
        )

        _quit_requested: list[bool] = [False]

        def _on_closing() -> bool:
            """Hide to tray on close; only allow destroy when quit is requested."""
            if _quit_requested[0]:
                return True   # allow the window to close
            window.hide()
            return False      # cancel the default close

        window.events.closing += _on_closing

        def _quit() -> None:
            _quit_requested[0] = True
            window.destroy()

        def _on_started() -> None:
            """Called by pywebview after the GUI event loop starts."""
            create_tray(window, _quit)

        webview.start(_on_started, debug=os.environ.get('DESKGENIE_DEBUG') == '1')

        from app.genie_api import decline_open_questions
        decline_open_questions()

    finally:
        release()

    sys.exit(0)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == '__main__':
    if _is_smoke_test:
        # Verify critical bundled imports without making any LLM or network calls.
        # Used by CI smoke test to confirm PyInstaller packaged everything correctly.
        try:
            import chromadb.api.rust  # noqa: F401
            import onnxruntime       # noqa: F401
            import tokenizers        # noqa: F401
            from agents.langgraphagent import LangGraphAgent  # noqa: F401
        except ImportError as exc:
            sys.stderr.write(f"Smoke test failed: {exc}\n") if sys.stderr else None
            sys.exit(1)
        sys.exit(0)
    elif _is_cli:
        _run_cli()
    elif _is_server:
        _run_server()
    else:
        _run_gui()
