# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Script worker isolé diffusant chaque test en direct avec couverture."""

WORKER_SCRIPT: str = """
import io, json, os, sys, unittest, uuid, warnings

args = sys.argv[1:8]
files_json, eff_top, proj_root, label = args[0:4]
filter_json, cov_base, sources_json = args[4:7]
target_files = [os.path.abspath(tf) for tf in json.loads(files_json)]
src_list = json.loads(sources_json) or [proj_root]
proj_abs = os.path.abspath(proj_root)

for p in (os.path.join(proj_abs, "src"), proj_abs, eff_top):
    if p and os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
for s in src_list:
    s_abs = os.path.abspath(s)
    parent_s = os.path.dirname(s_abs)
    in_proj = os.path.commonpath([parent_s, proj_abs]) == proj_abs
    if s_abs != proj_abs and in_proj and os.path.isdir(parent_s):
        if parent_s not in sys.path:
            sys.path.insert(0, parent_s)
for tf in target_files:
    t_dir = os.path.dirname(tf)
    for d_cand in (os.path.dirname(t_dir), t_dir):
        in_proj = os.path.commonpath([d_cand, proj_abs]) == proj_abs
        if in_proj and os.path.isdir(d_cand) and d_cand not in sys.path:
            sys.path.insert(0, d_cand)

def _resolve_discover_top(t_dir, default_top):
    cur = os.path.abspath(t_dir)
    top_abs = os.path.abspath(default_top)
    if os.path.commonpath([cur, top_abs]) != top_abs or cur == top_abs:
        return t_dir
    while cur != top_abs:
        if not os.path.isfile(os.path.join(cur, "__init__.py")):
            return t_dir
        cur = os.path.dirname(cur)
    return top_abs

cov = None
if cov_base:
    import coverage
    inc = [os.path.join(os.path.abspath(s), "*") for s in src_list]
    data_f = f"{cov_base}.{os.getpid()}.{uuid.uuid4().hex[:8]}"
    cov = coverage.Coverage(
        data_file=data_f, include=inc, config_file=False
    )
    cov.start()
from tests_runner.function_test_adapter import discover_function_tests
from tests_runner.suite_executor import (
    _format_suite_diagnostics,
    filter_suite_by_ids,
)

class _StreamResult(unittest.TextTestResult):
    def _emit_ev(self, test, status, detail=""):
        short_id = ".".join(test.id().rsplit(".", 2)[-2:])
        payload = {"name": short_id, "status": status, "detail": detail}
        print("__EVENT__:" + json.dumps(payload), flush=True)

    def addSuccess(self, test):
        super().addSuccess(test)
        self._emit_ev(test, "ok")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._emit_ev(test, "skip", str(reason))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._emit_ev(test, "fail")

    def addError(self, test, err):
        super().addError(test, err)
        self._emit_ev(test, "fail")

loader, suite = unittest.TestLoader(), unittest.TestSuite()
seen_dirs = set()
for tf in target_files:
    t_dir = os.path.dirname(tf)
    disc_top = _resolve_discover_top(t_dir, eff_top)
    pat = os.path.basename(tf)
    suite.addTests(loader.discover(t_dir, pattern=pat, top_level_dir=disc_top))
    if t_dir not in seen_dirs:
        seen_dirs.add(t_dir)
        target_set = set(target_files)
        for item in discover_function_tests(t_dir, disc_top):
            fn_code = getattr(item, "_testFunc", lambda: None).__code__
            if os.path.abspath(fn_code.co_filename) in target_set:
                suite.addTest(item)
targets = json.loads(filter_json)
if targets:
    suite = filter_suite_by_ids(suite, targets)
total = suite.countTestCases()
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
failed = (len(res.failures) + len(res.errors)) if res else 0
diag = (
    _format_suite_diagnostics(label, total, failed, stream.getvalue(), caught)
    if res
    else ""
)
out = {"total": total, "failed": failed, "diag": diag}
print("__WORKER_JSON__:" + json.dumps(out), flush=True)
"""
