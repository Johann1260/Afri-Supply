"""Point d'entrée Vercel : l'API FastAPI de backend/ servie comme fonction Python.

vercel.json renvoie /api/* et /health ici ; FastAPI reçoit le chemin d'origine.
"""
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

from main import app  # noqa: E402,F401
