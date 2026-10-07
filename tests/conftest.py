import pytest

from evaluator.judge import runtime_ready


@pytest.fixture(scope="session")
def docker_runtime():
    ready, detail = runtime_ready()
    if not ready:
        pytest.fail("Docker-dependent tests NOT RUN: " + detail)
