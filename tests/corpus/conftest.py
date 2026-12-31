"""Set-up for the corpus replay."""

import pytest

from cassim.core.catalog import random_numbers


@pytest.fixture(autouse=True)
def same_random_numbers_each_run() -> None:
    """Start each case from `RandSeed 0`, so a random case cannot fail by chance.

    One in about 5,000 runs, 50 draws of randInt(1,6) missed a 6 (local_ci, 2026-12-19).
    """
    random_numbers._generator.seed(0)
