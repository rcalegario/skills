import pytest

from lib.text import distance


@pytest.mark.parametrize("a, b, n", [
    ("", "", 0), ("abc", "abc", 0), ("", "abc", 3), ("abc", "", 3),
    ("kitten", "sitting", 3), ("task-flow-script", "task-flow-scirpt", 2), ("ahsmt-47-2", "ahgsmt-47-2", 1),
])
def test_distance(a, b, n):
    assert distance(a, b) == n == distance(b, a)
