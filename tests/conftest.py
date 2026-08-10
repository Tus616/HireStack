import pytest


def pytest_configure(config):
    """Override basetemp to avoid PermissionError on Windows when the default
    temp directory (``%TEMP%/pytest-of-<username>``) belongs to another user
    account or is otherwise inaccessible."""
    if config.option.basetemp is None:
        import pathlib
        project_tmp = pathlib.Path(__file__).resolve().parent.parent / ".pytest_tmp"
        project_tmp.mkdir(exist_ok=True)
        config.option.basetemp = str(project_tmp)
