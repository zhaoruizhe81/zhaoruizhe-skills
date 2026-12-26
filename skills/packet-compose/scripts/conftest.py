"""Share the standalone runner's temporary-directory convention with pytest."""

import pytest


@pytest.fixture
def tmp(tmp_path):
    return str(tmp_path)
