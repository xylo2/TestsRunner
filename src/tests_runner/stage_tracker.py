# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Collecte des états par étape et exécution orchestrée des suites."""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from tests_runner.diagnostic_compact import format_stage_line
from tests_runner.e2e_hooks import get_suite_e2e_hooks, run_e2e_hook_command
from tests_runner.e2e_runner import run_e2e_suite
from tests_runner.env_discovery import discover_project_suites, resolve_scan_dirs
from tests_runner.suite_delegates import run_node_tests, run_unittest_suite
from tests_runner.syntax_checker import (
    check_node_syntax,
    check_python_syntax,
    has_node_test_files,
)
from tests_runner.ts_builder import run_ts_checks_and_build


class StageTracker:
    """Enregistre l'état (ok, non exécutés, ko) de chaque étape."""

    def __init__(self) -> None:
        """Initialise la liste ordonnée des lignes d'état."""
        self.lines: List[str] = []

    def reset(self) -> None:
        """Vide les lignes accumulées avant un nouveau cycle."""
        self.lines = []

    def add(self, label: str, status: str, detail: str = "") -> None:
        """Ajoute une ligne d'état formatée."""
        self.lines.append(format_stage_line(label, status, detail))

    def record_outcome(
        self,
        label: str,
        run_cnt: int,
        fail_cnt: int,
        diag: str = "",
        allow_skipped: bool = False,
    ) -> None:
        """Classe le résultat d'une étape en ok, non exécutés ou ko."""
        if allow_skipped and run_cnt == 0 and fail_cnt == 0:
            self.add(label, "non exécutés")
        elif fail_cnt > 0:
            self.add(label, "ko", diag)
        else:
            self.add(label, "ok")

    def record_coverage(
        self, rate: float, min_coverage: Optional[float], skipped: bool = False
    ) -> None:
        """Enregistre le bilan de couverture de code dans le résumé."""
        if skipped:
            self.add("couverture de code", "non exécutés")
            return
        if min_coverage is not None:
            ok: bool = rate >= min_coverage
            st: str = "ok" if ok else "ko"
            cmp: str = ">=" if ok else "<"
            self.lines.append(
                f"couverture de code : {st} ({rate:.1f}% {cmp} {min_coverage:.1f}%)"
            )
        else:
            self.lines.append(f"couverture de code : ok ({rate:.1f}%)")

    def mark_audit_only(
        self, suite_labels: List[str], hook_labels: Optional[List[str]] = None
    ) -> None:
        """Marque toutes les étapes de test comme non exécutées."""
        prefixes = (
            "tests sur la syntaxe des fichiers .py",
            "tests python",
            "vérification TypeScript",
            "build TypeScript",
            "tests sur la syntaxe node",
            "tests node",
        )
        for label in suite_labels:
            for pfx in prefixes:
                self.add(f"{pfx} ({label})", "non exécutés")
        for h_lbl in hook_labels or []:
            self.add(f"tests e2e ({h_lbl})", "non exécutés")
        if not hook_labels:
            self.add("tests e2e", "non exécutés")
        self.record_coverage(0.0, None, skipped=True)


@dataclass
class ExecutionContext:
    """Contrat typé partagé entre l'orchestrateur et chaque étape de suite."""

    project_root: str
    config: Dict[str, Any] = field(default_factory=dict)
    stages: StageTracker = field(default_factory=StageTracker)
    failed_names: List[str] = field(default_factory=list)
    failed_tests: List[str] = field(default_factory=list)
    run_e2e: bool = False
    e2e_strict: bool = False


def _coerce_context(target: Any) -> ExecutionContext:
    """Convertit un runner ou contexte en ExecutionContext typé."""
    if isinstance(target, ExecutionContext):
        return target
    return ExecutionContext(
        project_root=target.project_root,
        config=target.config,
        stages=target.stages,
        failed_names=target.failed_names,
        failed_tests=target.failed_tests,
        run_e2e=bool(target.run_e2e),
        e2e_strict=bool(target.e2e_strict),
    )


def _run_python_stage(
    ctx: ExecutionContext,
    label: str,
    tests_dir: str,
    top_dir: str,
    scan_dirs: List[str],
    cov_data_file: Optional[str],
    cov_sources: Optional[List[str]],
    py_runner: Callable[..., Tuple[int, int, str]],
) -> Tuple[int, int, str]:
    """Vérifie la syntaxe Python puis exécute la suite unittest."""
    _, py_errs = check_python_syntax([*scan_dirs, tests_dir], ctx.project_root)
    syn_lbl = f"tests sur la syntaxe des fichiers .py ({label})"
    py_lbl = f"tests python ({label})"
    if py_errs:
        ctx.failed_names.append(f"[{label}] syntaxe Python")
        detail = "\n".join(f"  - {err}" for err in py_errs)
        ctx.stages.add(syn_lbl, "ko", detail)
        ctx.stages.add(py_lbl, "non exécutés")
        return 1, 1, f"=== SYNTAXE PYTHON KO {label} ({len(py_errs)}) ===\n{detail}"
    ctx.stages.add(syn_lbl, "ok")
    run_cnt, fail_cnt, diag = py_runner(
        tests_dir,
        top_dir,
        label,
        test_filter=ctx.failed_tests or None,
        cov_data_file=cov_data_file,
        cov_sources=cov_sources,
        failed_collector=ctx.failed_names,
    )
    if (
        bool(ctx.config.get("fail_on_warnings", False))
        and fail_cnt == 0
        and "=== WARNINGS " in diag
    ):
        fail_cnt += 1
    ctx.stages.record_outcome(py_lbl, run_cnt, fail_cnt, diag=diag, allow_skipped=True)
    return run_cnt, fail_cnt, diag


def _run_node_stage(
    ctx: ExecutionContext,
    label: str,
    tests_dir: str,
    scan_dirs: List[str],
    v8_cov_dir: Optional[str],
    node_checker: Callable[..., Tuple[int, List[str]]],
    node_runner: Callable[..., Tuple[int, int, str]],
) -> Tuple[int, int, str]:
    """Vérifie/compile TypeScript, contrôle la syntaxe et lance Node.js."""
    syn_lbl = f"tests sur la syntaxe node ({label})"
    js_st = f"tests node ({label})"
    ts_ok, ts_diag = run_ts_checks_and_build(ctx, label, tests_dir)
    if not ts_ok or not has_node_test_files(tests_dir):
        ctx.stages.add(syn_lbl, "non exécutés")
        ctx.stages.add(js_st, "non exécutés")
        return (0, 0, "") if ts_ok else (1, 1, ts_diag)
    js_label = f"{label} (JS)"
    _, js_errs = node_checker([*scan_dirs, tests_dir], ctx.project_root)
    if js_errs:
        ctx.failed_names.append(f"[{js_label}] syntaxe Node.js")
        detail = "\n".join(f"  - {err}" for err in js_errs)
        ctx.stages.add(syn_lbl, "ko", detail)
        ctx.stages.add(js_st, "non exécutés")
        return 1, 1, f"=== SYNTAXE NODE KO {js_label} ({len(js_errs)}) ===\n{detail}"
    ctx.stages.add(syn_lbl, "ok")
    run_cnt, fail_cnt, diag = node_runner(
        tests_dir,
        js_label,
        v8_cov_dir=v8_cov_dir,
        test_filter=ctx.failed_tests or None,
        failed_collector=ctx.failed_names,
    )
    ctx.stages.record_outcome(js_st, run_cnt, fail_cnt, diag=diag)
    return run_cnt, fail_cnt, diag


def _run_e2e_or_hook(
    ctx: ExecutionContext,
    total_failed: int,
    blocks: List[str],
    suite_label: Optional[str] = None,
    hook_cmd: str = "",
) -> Tuple[int, int]:
    """Exécute le hook E2E d'une suite ou la suite E2E globale si 0 échec."""
    stage_lbl: str = f"tests e2e ({suite_label})" if suite_label else "tests e2e"
    if not ctx.run_e2e or total_failed != 0:
        ctx.stages.add(stage_lbl, "non exécutés")
        return 0, 0
    if suite_label is not None:
        e_cnt, e_fail, e_diag = run_e2e_hook_command(
            ctx.project_root, suite_label, hook_cmd, ctx.e2e_strict, ctx.failed_names
        )
    else:
        e_cnt, e_fail, e_diag = run_e2e_suite(
            ctx.project_root, strict=ctx.e2e_strict, failed_collector=ctx.failed_names
        )
    if e_diag:
        blocks.append(e_diag)
    ctx.stages.record_outcome(stage_lbl, e_cnt, e_fail, diag=e_diag, allow_skipped=True)
    return e_cnt, e_fail


def execute_all_suites(
    runner: Any,
    v8_cov_dir: Optional[str] = None,
    cov_data_file: Optional[str] = None,
    cov_sources: Optional[List[str]] = None,
    py_runner: Callable[..., Tuple[int, int, str]] = run_unittest_suite,
    node_checker: Callable[..., Tuple[int, List[str]]] = check_node_syntax,
    node_runner: Callable[..., Tuple[int, int, str]] = run_node_tests,
) -> Tuple[int, int, List[str]]:
    """Exécute toutes les suites puis leurs hooks E2E si 0 échec global."""
    ctx: ExecutionContext = _coerce_context(runner)
    total_tests, total_failed, blocks = 0, 0, []
    scan_dirs = resolve_scan_dirs(ctx.project_root, ctx.config)
    e2e_hooks: Dict[str, str] = get_suite_e2e_hooks(ctx.config)
    discovered = discover_project_suites(ctx.project_root, ctx.config)
    for label, tests_dir, top_dir in discovered:
        r_cnt, f_cnt, diag = _run_python_stage(
            ctx,
            label,
            tests_dir,
            top_dir,
            scan_dirs,
            cov_data_file,
            cov_sources,
            py_runner,
        )
        j_cnt, j_fail, j_diag = _run_node_stage(
            ctx, label, tests_dir, scan_dirs, v8_cov_dir, node_checker, node_runner
        )
        blocks.extend(d for d in (diag, j_diag) if d)
        total_tests += r_cnt + j_cnt
        total_failed += f_cnt + j_fail
    if e2e_hooks:
        for label, _, _ in discovered:
            if label in e2e_hooks:
                h_cnt, h_fail = _run_e2e_or_hook(
                    ctx,
                    total_failed,
                    blocks,
                    suite_label=label,
                    hook_cmd=e2e_hooks[label],
                )
                total_tests += h_cnt
                total_failed += h_fail
    else:
        e_cnt, e_fail = _run_e2e_or_hook(ctx, total_failed, blocks)
        total_tests += e_cnt
        total_failed += e_fail
    return total_tests, total_failed, blocks
