import numpy as np
import pytest
import torch

from kayu_obia import sintetis


@pytest.fixture(scope="session")
def adegan_kecil():
    """Adegan sintetis 512x512 (0,3 m) yang dipakai bersama beberapa tes."""
    return sintetis.buat_adegan((512, 512), 0.3, seed=3, n_bukaan=3)


@pytest.fixture
def citra_dua_wilayah():
    torch.manual_seed(0)
    x = torch.zeros(3, 64, 64)
    x[:, :, 32:] = 1.0
    return x + 0.01 * torch.randn_like(x)


@pytest.fixture(autouse=True)
def _seed():
    np.random.seed(0)
    torch.manual_seed(0)
