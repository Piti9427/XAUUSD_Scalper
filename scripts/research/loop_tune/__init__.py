"""Iterative multi-regime research loop. No broker, order, or live-config imports."""

from .cost_policy import COST_POLICY, BUY_SWAP_BASE_B, SPREAD
from .preregister import GRID_HASH, ITERATION_ID

__all__ = ["COST_POLICY", "BUY_SWAP_BASE_B", "SPREAD", "GRID_HASH", "ITERATION_ID"]
