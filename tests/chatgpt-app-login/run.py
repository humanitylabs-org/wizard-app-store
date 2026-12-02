"""ChatGPT 0.3.0's own tests (humanitylabs-org/chatgpt-connection-old-fork 72b5e9b), run unchanged against the copy
of its engine in images/wizard-chatgpt/app_login (chatgpt-connection#22). They import `codex`, `server` and
`inference` by those names, so this runner points those names at the package before loading them."""
import importlib
import os
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'images' / 'wizard-chatgpt'))
sys.path.insert(0, str(HERE))
# One test starts plain `python3 -c "import codex"` processes; codex.py imports nothing of the package.
os.environ['PYTHONPATH'] = os.pathsep.join(filter(None, [str(HERE.parents[1] / 'images' / 'wizard-chatgpt' / 'app_login'),
                                                          os.environ.get('PYTHONPATH')]))
for name in ('inference', 'codex', 'server'):
    sys.modules[name] = importlib.import_module('app_login.' + name)

if __name__ == '__main__':
    os.chdir(HERE)   # one test starts the real MCP front as `mcp/front.py` (chatgpt-connection's, copied here)
    names = sys.argv[1:] or ['test-chatgpt', 'test_gateway_admission', 'test_gateway_images']
    suite = unittest.TestSuite()
    for n in names:
        spec = importlib.util.spec_from_file_location(n.replace('-', '_'), HERE / (n + '.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(mod))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
