"""Test setup.

The unit tests check this project's own logic (SQL validation, retry loop, chart choice),
so they must not need Ollama, MySQL or Plotly. Any of those that is not installed is
replaced by a small stand-in module before the app code is imported.
"""
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _installed(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


if not _installed("ollama"):
    ollama_stub = types.ModuleType("ollama")
    ollama_stub.chat = lambda **kwargs: (_ for _ in ()).throw(RuntimeError("Ollama is not available in tests"))
    sys.modules["ollama"] = ollama_stub

if not _installed("pymysql"):
    pymysql_stub = types.ModuleType("pymysql")
    pymysql_stub.connect = lambda **kwargs: (_ for _ in ()).throw(RuntimeError("MySQL is not available in tests"))
    sys.modules["pymysql"] = pymysql_stub

if not _installed("plotly"):
    plotly_stub = types.ModuleType("plotly")
    express_stub = types.ModuleType("plotly.express")
    express_stub.line = lambda *args, **kwargs: ("line", kwargs)
    express_stub.bar = lambda *args, **kwargs: ("bar", kwargs)
    plotly_stub.express = express_stub
    sys.modules["plotly"] = plotly_stub
    sys.modules["plotly.express"] = express_stub
