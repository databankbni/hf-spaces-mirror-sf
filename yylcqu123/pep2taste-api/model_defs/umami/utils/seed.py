# -*- coding: utf-8 -*-

import os
import random
import numpy as np
import torch

SEED = 2026


def set_seed(seed=SEED):
    """
    Set random seed for reproducible experiments.
    """
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)

    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False

    return seed