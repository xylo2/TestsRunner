# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Duplication de stdout/stderr vers un fichier texte sans codes ANSI."""

import io
from pathlib import Path
import re
import sys
import traceback
from types import TracebackType
from typing import Optional, TextIO, Type

from tests_runner.diagnostic_compact import build_ai_log_path, write_ai_log

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def strip_ansi(text: str) -> str:
    """Retire les séquences d'échappement ANSI d'une chaîne."""
    return ANSI_ESCAPE_RE.sub("", text)


class ConsoleTeeStream(io.TextIOBase):
    """Écrit simultanément sur le flux console et dans un fichier."""

    def __init__(self, target: TextIO, log_handle: TextIO) -> None:
        """Initialise le flux miroir vers console et journal."""
        self._target: TextIO = target
        self._log: TextIO = log_handle

    def write(self, s: str) -> int:
        """Transmet s au flux d'origine et sa version brute au log."""
        written: int = self._target.write(s)
        if not getattr(self._log, "closed", False):
            try:
                self._log.write(strip_ansi(s))
                self._log.flush()
            except ValueError:
                pass
        return written

    def flush(self) -> None:
        """Vide immédiatement les tampons console et fichier."""
        if not getattr(self._target, "closed", False):
            try:
                self._target.flush()
            except ValueError:
                pass
        if not getattr(self._log, "closed", False):
            try:
                self._log.flush()
            except ValueError:
                pass


class ConsoleLogSession:
    """Gestionnaire de contexte redirigeant stdout et stderr vers un log."""

    def __init__(self, log_path: Optional[str]) -> None:
        """Prépare la capture console si log_path est renseigné."""
        self._log_path: Optional[str] = log_path
        self._prev_stdout: Optional[TextIO] = None
        self._prev_stderr: Optional[TextIO] = None
        self._handle: Optional[TextIO] = None

    def __enter__(self) -> "ConsoleLogSession":
        """Active la duplication de stdout et stderr vers le fichier."""
        if not self._log_path:
            return self
        dest = Path(self._log_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        build_ai_log_path(self._log_path).unlink(missing_ok=True)
        self._handle = dest.open("w", encoding="utf-8", newline="\n")
        self._prev_stdout = sys.stdout
        self._prev_stderr = sys.stderr
        sys.stdout = ConsoleTeeStream(self._prev_stdout, self._handle)
        sys.stderr = ConsoleTeeStream(self._prev_stderr, self._handle)
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> None:
        """Restaure stdout/stderr, écrit l'exception si besoin et ferme le log."""
        if self._prev_stdout is not None:
            sys.stdout = self._prev_stdout
            self._prev_stdout = None
        if self._prev_stderr is not None:
            sys.stderr = self._prev_stderr
            self._prev_stderr = None
        if exc_type is not None and self._log_path:
            tb_lines: list[str] = traceback.format_exception(exc_type, exc_val, exc_tb)
            tb_clean: str = strip_ansi("".join(tb_lines)).strip()
            if self._handle is not None:
                self._handle.write(f"\n{tb_clean}\n")
            write_ai_log(
                self._log_path,
                f"ERREUR CRITIQUE ({exc_type.__name__})",
                [tb_clean],
            )
        if self._handle is not None:
            self._handle.flush()
            self._handle.close()
            self._handle = None
