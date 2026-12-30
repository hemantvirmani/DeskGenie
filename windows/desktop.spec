# PyInstaller spec for DeskGenie desktop app
# Run from the project root:  pyinstaller windows/desktop.spec --clean

import importlib.util
import os
import sys
from PyInstaller.utils.hooks import collect_submodules, copy_metadata

block_cipher = None
project_root = os.path.abspath(os.path.join(SPECPATH, '..'))

# Packages that call importlib.metadata.version() at import time and need
# their .dist-info folder bundled alongside their code.
_metadata_packages = [
    'imageio',      # required by moviepy
    'moviepy',
    'langchain',
    'langchain_core',
    'langchain_ollama',
    'langchain_openrouter',
    'openrouter',
    'fastapi',
    'uvicorn',
    'pywebview',
    'pystray',
    'chromadb',
]

# The execute_python tool may import any standard module, not only those DeskGenie uses
_skipped_stdlib = {'antigravity', 'ensurepip', 'idlelib', 'lib2to3', 'this', 'tkinter', 'turtle', 'turtledemo', 'venv'}
_stdlib_modules = [m for m in sys.stdlib_module_names if not m.startswith('_') and m not in _skipped_stdlib]
for m in list(_stdlib_modules):
    spec = importlib.util.find_spec(m)
    if spec and spec.submodule_search_locations:  # a package, such as email or xml
        _stdlib_modules += collect_submodules(m)

_extra_datas = []
for pkg in _metadata_packages:
    try:
        _extra_datas += copy_metadata(pkg)
    except Exception:
        pass  # skip if package not installed

a = Analysis(
    [os.path.join(project_root, 'deskgenie.py')],
    pathex=[project_root],
    binaries=[],
    datas=[
        # React frontend build (must run `npm run build` first)
        (os.path.join(project_root, 'frontend', 'dist'), 'frontend/dist'),
        # Sample config
        (os.path.join(project_root, 'config.json.example'), '.'),
        # App icon (loaded at runtime by windows/icon.py)
        (os.path.join(project_root, 'windows', 'deskgenie.ico'), 'windows'),
        # Package metadata needed by importlib.metadata.version() at runtime
        *_extra_datas,
    ],
    hiddenimports=[
        *_stdlib_modules,
        # pywebview
        'webview',
        'webview.platforms.winforms',
        'webview.platforms.edgechromium',
        # pystray
        'pystray',
        'pystray._win32',
        # uvicorn internals
        'uvicorn.logging',
        'uvicorn.loops',
        'uvicorn.loops.auto',
        'uvicorn.protocols',
        'uvicorn.protocols.http',
        'uvicorn.protocols.http.auto',
        'uvicorn.protocols.websockets',
        'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan',
        'uvicorn.lifespan.on',
        # FastAPI / Starlette
        'fastapi',
        'starlette',
        'starlette.routing',
        'starlette.middleware',
        'starlette.responses',
        # pandas loads this only when it opens an .xlsx file
        'openpyxl',
        # Reads Word files; execute_python can also use it to write them
        'docx',
        # LangChain providers
        'langchain_ollama',
        'langchain_openrouter',
        *collect_submodules('openrouter'),  # the SDK imports its modules lazily
        # ChromaDB — uses dynamic imports for segment implementations
        'chromadb',
        'chromadb.api',
        'chromadb.api.client',
        'chromadb.api.rust',
        'chromadb.config',
        'chromadb.segment',
        'chromadb.segment.impl',
        'chromadb.segment.impl.manager',
        'chromadb.segment.impl.manager.local',
        'chromadb.segment.impl.vector',
        'chromadb.segment.impl.vector.local_persistent_hnsw',
        'chromadb.segment.impl.metadata',
        'chromadb.segment.impl.metadata.sqlite',
        'chromadb.telemetry',
        'chromadb.telemetry.product',
        'chromadb.telemetry.product.posthog',
        # ONNX runtime — used by ChromaDB's default embedding function
        'onnxruntime',
        'onnxruntime.capi',
        'onnxruntime.capi.onnxruntime_inference_collection',
        # ChromaDB imports this by name only when it embeds text
        'tokenizers',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DeskGenie',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,   # windowed — no console; CLI mode allocates one via AllocConsole()
    icon=os.path.join(project_root, 'windows', 'deskgenie.ico'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='DeskGenie',
)
