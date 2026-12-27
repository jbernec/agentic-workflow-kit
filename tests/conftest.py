import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture
def repo(tmp_path):
    import flowrepo
    return flowrepo.make(tmp_path / "repo")
