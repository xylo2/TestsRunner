# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Point d'entrée du worker isolé exécutant les suites unittest avec couverture."""

import io
import json
import os
import sys
from typing import Any, Dict, List, Optional, Set, Tuple
import unittest
import uuid
import warnings


def _configure_worker_paths(
    proj_abs: str, eff_top: str, src_list: List[str], target_files: List[str]
) -> None:
    """Enregistre les chemins sources et suites dans sys.path."""
    for p_cand in (os.path.join(proj_abs, "src"), proj_abs, eff_top):
        if p_cand and os.path.isdir(p_cand) and p_cand not in sys.path:
            sys.path.insert(0, p_cand)
    for src_item in src_list:
        s_abs: str = os.path.abspath(src_item)
        parent_s: str = os.path.dirname(s_abs)
        in_proj: bool = os.path.commonpath([parent_s, proj_abs]) == proj_abs
        if s_abs != proj_abs and in_proj and os.path.isdir(parent_s):
            if parent_s not in sys.path:
                sys.path.insert(0, parent_s)
    for tf_path in target_files:
        t_dir: str = os.path.dirname(tf_path)
        for d_cand in (os.path.dirname(t_dir), t_dir):
            in_proj = os.path.commonpath([d_cand, proj_abs]) == proj_abs
            if in_proj and os.path.isdir(d_cand) and d_cand not in sys.path:
                sys.path.insert(0, d_cand)


def _resolve_discover_top(t_dir: str, default_top: str) -> str:
    """Remonte l'arborescence de paquets __init__.py jusqu'à default_top."""
    cur: str = os.path.abspath(t_dir)
    top_abs: str = os.path.abspath(default_top)
    if os.path.commonpath([cur, top_abs]) != top_abs or cur == top_abs:
        return t_dir
    while cur != top_abs:
        if not os.path.isfile(os.path.join(cur, "__init__.py")):
            return t_dir
        cur = os.path.dirname(cur)
    return top_abs


class _StreamResult(unittest.TextTestResult):
    """Émet chaque résultat de test au format JSON ligne à ligne."""

    def _emit_ev(self, test: unittest.TestCase, status: str, detail: str = "") -> None:
        """Imprime l'événement JSON du test terminé."""
        short_id: str = ".".join(test.id().rsplit(".", 2)[-2:])
        payload: Dict[str, str] = {
            "name": short_id,
            "status": status,
            "detail": detail,
        }
        print("__EVENT__:" + json.dumps(payload), flush=True)

    def addSuccess(self, test: unittest.TestCase) -> None:
        """Signale un test réussi."""
        super().addSuccess(test)
        self._emit_ev(test, "ok")

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:
        """Signale un test ignoré."""
        super().addSkip(test, reason)
        self._emit_ev(test, "skip", str(reason))

    def addFailure(self, test: unittest.TestCase, err: Any) -> None:
        """Signale une assertion échouée."""
        super().addFailure(test, err)
        self._emit_ev(test, "fail")

    def addError(self, test: unittest.TestCase, err: Any) -> None:
        """Signale une exception non gérée."""
        super().addError(test, err)
        self._emit_ev(test, "fail")


def _purge_measured_modules(src_list: List[str]) -> None:
    """Décharge du cache les modules mesurés déjà importés avant cov.start()."""
    real_srcs: List[str] = [os.path.normcase(os.path.realpath(s)) for s in src_list]
    protected: Set[str] = {"__main__", "tests_runner.worker"}
    for mod_name, mod_obj in list(sys.modules.items()):
        if mod_name in protected:
            continue
        mod_file: str = getattr(mod_obj, "__file__", "") or ""
        if not mod_file:
            continue
        real_f: str = os.path.normcase(os.path.realpath(mod_file))
        if any(real_f.startswith(s + os.sep) for s in real_srcs):
            sys.modules.pop(mod_name, None)


def _build_worker_suite(
    target_files: List[str], eff_top: str, filter_ids: List[str]
) -> unittest.TestSuite:
    """Assemble et filtre les tests unittest et fonctions test_*."""
    from tests_runner.function_test_adapter import discover_function_tests
    from tests_runner.suite_helpers import filter_suite_by_ids

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    seen_dirs: Set[str] = set()
    target_set: Set[str] = set(target_files)
    for tf_path in target_files:
        t_dir: str = os.path.dirname(tf_path)
        disc_top: str = _resolve_discover_top(t_dir, eff_top)
        pat: str = os.path.basename(tf_path)
        suite.addTests(loader.discover(t_dir, pattern=pat, top_level_dir=disc_top))
        if t_dir not in seen_dirs:
            seen_dirs.add(t_dir)
            for item in discover_function_tests(t_dir, disc_top):
                fn_code = getattr(item, "_testFunc", lambda: None).__code__
                if os.path.abspath(fn_code.co_filename) in target_set:
                    suite.addTest(item)
    return filter_suite_by_ids(suite, filter_ids) if filter_ids else suite


def run_worker_session(argv: List[str]) -> int:
    """Exécute la session de test isolée et imprime le bilan JSON."""
    files_json, eff_top, proj_root, label = argv[0:4]
    filter_json, cov_base, sources_json = argv[4:7]
    target_files: List[str] = [os.path.abspath(tf) for tf in json.loads(files_json)]
    src_list: List[str] = json.loads(sources_json) or [proj_root]
    _configure_worker_paths(os.path.abspath(proj_root), eff_top, src_list, target_files)
    cov: Optional[Any] = None
    if cov_base:
        import coverage  # type: ignore[import-not-found]

        _purge_measured_modules(src_list)
        inc: List[str] = [os.path.join(os.path.abspath(s), "*") for s in src_list]
        data_f: str = f"{cov_base}.{os.getpid()}.{uuid.uuid4().hex[:8]}"
        cov = coverage.Coverage(data_file=data_f, include=inc, config_file=False)
        cov.start()
    from tests_runner.suite_helpers import _format_suite_diagnostics

    suite = _build_worker_suite(target_files, eff_top, json.loads(filter_json))
    total: int = suite.countTestCases()
    print(f"__TOTAL__:{total}", flush=True)
    stream = io.StringIO()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        runner = unittest.TextTestRunner(
            stream=stream, verbosity=1, descriptions=False, resultclass=_StreamResult
        )
        res = runner.run(suite) if total > 0 else None
    if cov is not None:
        cov.stop()
        cov.save()
    failed: int = (len(res.failures) + len(res.errors)) if res else 0
    diag: str = (
        _format_suite_diagnostics(label, total, failed, stream.getvalue(), caught)
        if res
        else ""
    )
    out: Dict[str, Any] = {"total": total, "failed": failed, "diag": diag}
    print("__WORKER_JSON__:" + json.dumps(out), flush=True)
    return 0


def main() -> int:
    """Point d'entrée CLI `python -m tests_runner.worker`."""
    return run_worker_session(sys.argv[1:8])


if __name__ == "__main__":
    sys.exit(main())
