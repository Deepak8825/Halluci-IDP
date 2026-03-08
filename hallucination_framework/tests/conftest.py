"""conftest.py — ensure the hallucination_framework package root is on sys.path."""
from __future__ import annotations

import sys
import os

# Add the hallucination_framework directory to sys.path so that
# top-level imports like "from core.models import ..." work in tests.
_pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _pkg_root not in sys.path:
    sys.path.insert(0, _pkg_root)
