#!/usr/bin/env python
#
# Enforce "core never imports a toolkit" (docs/QT_MIGRATION_PLAN.md, Phase 1).
#
# Every module under bin/ except the UI (bin/ui/, bin/dialogs/ and the wx
# MainFrame) must import without wx or PySide6. Two checks:
#   1. Static: no `import wx` / `import PySide6` anywhere in those files, even
#      inside functions.
#   2. Runtime: import each module with wx and PySide6 blocked in sys.modules,
#      so a toolkit pulled in transitively (e.g. via bin.dialogs) fails too.
# Modules that need a platform library missing here (pywin32, dbus, ...) are
# reported but do not fail the test; the static check still covers them.

import ast
import importlib
import os
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BLOCKED_TOOLKITS = ('wx', 'PySide6')

# Toolkit code. bin/mainframe.py is the wx main window; it moves under
# bin/ui/wx/ when the main window is ported (Phase 5).
UI_PATHS = (
    Path('bin') / 'ui',
    Path('bin') / 'dialogs',
    Path('bin') / 'mainframe.py',
)


def _is_ui_path(rel_path):
    return any(rel_path == ui_path or ui_path in rel_path.parents for ui_path in UI_PATHS)


def core_files():
    files = []
    for path in sorted((ROOT / 'bin').rglob('*.py')):
        rel_path = path.relative_to(ROOT)
        if '__pycache__' in rel_path.parts or _is_ui_path(rel_path):
            continue
        files.append(rel_path)
    return files


def module_name_for(rel_path):
    parts = list(rel_path.with_suffix('').parts)
    if parts[-1] == '__init__':
        parts = parts[:-1]
    return '.'.join(parts)


def _is_toolkit(module_name):
    root = (module_name or '').split('.')[0]
    return root in BLOCKED_TOOLKITS


def static_toolkit_imports(rel_path):
    tree = ast.parse((ROOT / rel_path).read_text(encoding='utf-8'), filename=str(rel_path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_toolkit(alias.name):
                    found.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and _is_toolkit(node.module):
                found.append((node.lineno, node.module))
    return found


def block_toolkits():
    for name in list(sys.modules):
        if _is_toolkit(name):
            del sys.modules[name]
    for name in BLOCKED_TOOLKITS:
        # A None entry makes `import name` raise ImportError.
        sys.modules[name] = None


def _toolkit_in_import_error(error):
    while error is not None:
        if isinstance(error, ImportError) and _is_toolkit(getattr(error, 'name', None)):
            return True
        error = error.__cause__ or error.__context__
    return False


def main():
    os.chdir(ROOT)
    temp_home = tempfile.mkdtemp(prefix='beam-core-no-toolkit-')
    os.environ['HOME'] = temp_home
    os.environ['USERPROFILE'] = temp_home
    os.environ['LOCALAPPDATA'] = temp_home

    failures = []
    files = core_files()

    for rel_path in files:
        for lineno, name in static_toolkit_imports(rel_path):
            failures.append('{0}:{1}: imports {2}'.format(rel_path.as_posix(), lineno, name))

    block_toolkits()
    imported = []
    unavailable = []
    for rel_path in files:
        module_name = module_name_for(rel_path)
        try:
            importlib.import_module(module_name)
        except Exception as error:
            if _toolkit_in_import_error(error):
                failures.append('{0}: imports a GUI toolkit at runtime ({1})'.format(module_name, error))
            else:
                unavailable.append('{0} ({1}: {2})'.format(module_name, type(error).__name__, error))
            continue
        imported.append(module_name)

    toolkits_loaded = [name for name in sys.modules if _is_toolkit(name) and sys.modules[name] is not None]
    if toolkits_loaded:
        failures.append('toolkit modules loaded: ' + ', '.join(sorted(toolkits_loaded)))

    print('Core modules imported without a GUI toolkit: {0}/{1}'.format(len(imported), len(files)))
    if unavailable:
        print('Not importable on this platform (missing optional dependency, not a toolkit):')
        for entry in unavailable:
            print('  ' + entry)

    if failures:
        print('Toolkit imports found in core code:')
        for failure in failures:
            print('  ' + failure)
        return 1

    print('Core no-toolkit smoke test passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
