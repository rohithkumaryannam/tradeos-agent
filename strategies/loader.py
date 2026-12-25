"""Dynamically loads a strategy module from strategies/ by name."""
from __future__ import annotations
import importlib
import pkgutil

import strategies
from strategies.base import BaseStrategy
from strategies._smart import KEY, SmartExit


def load_strategy(name: str, params: dict) -> BaseStrategy:
    mod = importlib.import_module(f"strategies.{name}")
    if not hasattr(mod, "Strategy"):
        raise RuntimeError(f"strategies/{name}.py must define a `Strategy` class")
    params = dict(params)
    multiple = float(params.pop(KEY, 0) or 0)
    strategy = mod.Strategy(**params)
    return SmartExit(strategy, multiple) if multiple else strategy


def available_strategies() -> list[str]:
    """Every selectable strategy module in strategies/ (excludes the framework)."""
    skip = {"base", "loader"}
    return sorted(m.name for m in pkgutil.iter_modules(strategies.__path__)
                  if m.name not in skip and not m.name.startswith("_")
                  and not m.name.endswith("_backtest"))
