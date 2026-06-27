"""Shared pytest fixtures + sys.path bootstrapping so tests can import
backend modules (e.g. ``oracle_epm_client``, ``routes.epm``) directly."""
import os
import sys

_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)
