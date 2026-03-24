"""Namespace shim so `python -m scholar_crawler.cli` works from repo root."""

from pathlib import Path


_PKG_DIR = Path(__file__).resolve().parent
_SRC_IMPL = _PKG_DIR.parent / "src" / "scholar_crawler"

__path__ = [str(_SRC_IMPL)] if _SRC_IMPL.exists() else [str(_PKG_DIR)]
