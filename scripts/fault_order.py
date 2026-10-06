#!/usr/bin/env python3
"""Test-only order process: crash at the projection call after ledger commit."""
import importlib.util
import os
import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[1]
directory = root / "src/order_service"
sys.path.insert(0, str(directory))
spec = importlib.util.spec_from_file_location("fault_order_service", directory / "order_service.py")
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)


def crash_before_projection(*_args):
    pathlib.Path(os.environ["FAULT_MARKER"]).write_text("ledger committed; projection not written\n")
    os._exit(97)


service.log_order_to_file = crash_before_projection
service.main()
