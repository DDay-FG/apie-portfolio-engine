from __future__ import annotations


SUPPORTED_ETF_SYMBOLS = (
    "VTI",
    "QQQ",
    "VXUS",
    "BND",
    "TIP",
    "SHV",
    "VNQ",
    "ITOT",
    "VUG",
    "IXUS",
    "AGG",
    "SCHP",
    "SGOV",
    "SCHH",
)

ETF_QUOTE_METADATA = {
    "VTI": {"spread_pct": 0.0018, "sector": "US Equity"},
    "QQQ": {"spread_pct": 0.0025, "sector": "Growth"},
    "VXUS": {"spread_pct": 0.0024, "sector": "International"},
    "BND": {"spread_pct": 0.0011, "sector": "Bonds"},
    "TIP": {"spread_pct": 0.0013, "sector": "Inflation"},
    "SHV": {"spread_pct": 0.0003, "sector": "Cash"},
    "VNQ": {"spread_pct": 0.0022, "sector": "Real Assets"},
    "ITOT": {"spread_pct": 0.0019, "sector": "US Equity"},
    "VUG": {"spread_pct": 0.0026, "sector": "Growth"},
    "IXUS": {"spread_pct": 0.0024, "sector": "International"},
    "AGG": {"spread_pct": 0.0012, "sector": "Bonds"},
    "SCHP": {"spread_pct": 0.0013, "sector": "Inflation"},
    "SGOV": {"spread_pct": 0.0004, "sector": "Cash"},
    "SCHH": {"spread_pct": 0.0023, "sector": "Real Assets"},
}

DEMO_PRICES = {
    "VTI": 278.4,
    "QQQ": 492.5,
    "VXUS": 62.1,
    "BND": 72.8,
    "TIP": 108.6,
    "SHV": 110.2,
    "VNQ": 84.7,
    "ITOT": 130.4,
    "VUG": 382.1,
    "IXUS": 70.6,
    "AGG": 98.4,
    "SCHP": 52.3,
    "SGOV": 100.2,
    "SCHH": 21.8,
}

TLH_REPLACEMENT_MAP = {
    "VTI": "ITOT",
    "QQQ": "VUG",
    "VXUS": "IXUS",
    "BND": "AGG",
    "TIP": "SCHP",
    "SHV": "SGOV",
    "VNQ": "SCHH",
}

TLH_WASH_SALE_WINDOW_DAYS = 30
TLH_MIN_LOSS_DOLLARS = 250.0
TLH_MIN_LOSS_PCT = 0.05

TARGET_WEIGHTS = {
    "growth": {
        "VTI": 0.34,
        "QQQ": 0.18,
        "VXUS": 0.16,
        "BND": 0.14,
        "TIP": 0.08,
        "VNQ": 0.05,
        "SHV": 0.05,
    },
    "balanced": {
        "VTI": 0.28,
        "QQQ": 0.10,
        "VXUS": 0.14,
        "BND": 0.24,
        "TIP": 0.10,
        "VNQ": 0.04,
        "SHV": 0.10,
    },
    "defensive": {
        "VTI": 0.18,
        "QQQ": 0.06,
        "VXUS": 0.10,
        "BND": 0.30,
        "TIP": 0.14,
        "VNQ": 0.02,
        "SHV": 0.20,
    },
}
