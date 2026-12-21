"""Run the same pytest command with the Python required by Pillow 13."""
import os
import secrets

from runtime import ensure_python


def pytest_configure(config):
    os.environ.setdefault('SECRET_KEY', secrets.token_hex(32))
    # Restore the terminal before replacing the process so CI receives the report.
    capture = config.pluginmanager.getplugin('capturemanager')
    if capture:
        with capture.global_and_fixture_disabled():
            ensure_python('-m', 'pytest')
    else:
        ensure_python('-m', 'pytest')
