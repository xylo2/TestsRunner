# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Utilisateur_A
"""Script worker isolé diffusant chaque test en direct avec couverture."""

WORKER_SCRIPT: str = """
import io, json, os, sys, unittest, uuid, warnings

files_json, eff_top, proj_root, label, filter_json, cov_base, sources_json = sys.argv[1:8]
cov = None
if cov_base:
    import coverage
    src_list = json.loads(sources_json) or [proj_root]
    data_f = f"{cov_base}.{os.getpid()}.{uuid.uuid4().hex[:8]}"
    cov = coverage.Coverage(data_file=data_f, source=src_list, config_file=False)
    cov.start()

for p in (os.path.join(proj_root, "src"), proj_root):
    if p and os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)

from tests_runner.function_test_adapter import discover_function_tests
from tests_runner.suite_executor import filter_suite_by_ids, _format_suite_diagnostics

class _StreamResult(unittest.TextTestResult):
    def startTest(self, test):
        super().startTest(test)
        print("__PROGRESS__:" + ".".join(test.id().rsplit(".", 2)[-2:]), flush=True)

loader, suite = unittest.TestLoader(), unittest.TestSuite()
target_files = [os.path.abspath(tf) for tf in json.loads(files_json)]
seen_dirs = set()
for tf in target_files:
    t_dir = os.path.dirname(tf)
    if t_dir not in sys.path:
        sys.path.insert(0, t_dir)
    suite.addTests(loader.discover(start_dir=t_dir, pattern=os.path.basename(tf), top_level_dir=eff_top))
    if t_dir not in seen_dirs:
        seen_dirs.add(t_dir)
        target_set = set(target_files)
        for item in discover_function_tests(t_dir, eff_top):
            fn_code = getattr(item, "_testFunc", lambda: None).__code__
            if os.path.abspath(fn_code.co_filename) in target_set:
                suite.addTest(item)
targets = json.loads(filter_json)
if targets:
    suite = filter_suite_by_ids(suite, targets)
total = suite.countTestCases()
if total == 0:
    if cov is not None:
        cov.stop()
        cov.save()
    print("__WORKER_JSON__:" + json.dumps({"total": 0, "failed": 0, "diag": ""}), flush=True)
    sys.exit(0)
stream = io.StringIO()
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    res = unittest.TextTestRunner(stream=stream, verbosity=1, descriptions=False, resultclass=_StreamResult).run(suite)
if cov is not None:
    cov.stop()
    cov.save()
failed = len(res.failures) + len(res.errors)
diag = _format_suite_diagnostics(label, total, failed, stream.getvalue(), caught)
print("__WORKER_JSON__:" + json.dumps({"total": total, "failed": failed, "diag": diag}), flush=True)
"""
