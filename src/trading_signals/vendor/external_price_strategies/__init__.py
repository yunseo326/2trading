"""Preserved external price-strategy implementation.

Only the import path was changed from the historical source.  Strategy and
indicator calculations remain byte-for-byte equivalent after that adjustment.
"""

from .strategies import CROSS_SECTIONAL, SINGLE_NAME

__all__ = ["CROSS_SECTIONAL", "SINGLE_NAME"]
