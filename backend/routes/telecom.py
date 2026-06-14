"""Telecom Solution endpoints.

Each endpoint returns realistic mocked data so the UI is fully functional during
the design-partner phase. Real BSS / network / spectrum / slicing integrations
plug in here once the customer hands over their data feeds.
"""
from datetime import datetime, timezone


def register(api, db, get_current_user, iso, now_utc):
    @api.get("/telecom/finance-bss/kpis")
    async def finance_bss_kpis(user: dict = Depends_(get_current_user)):
        """Unified finance KPIs that join Oracle Fusion GL with BSS revenue."""
        return {
            "as_of": datetime.now(timezone.utc).isoformat(),
            "kpis": [
                {"label": "ARPU (Apr-26)",          "value": "AED 78.40",   "delta": "+3.2%"},
                {"label": "Billed vs Recognised",   "value": "AED 12.4M",   "delta": "+0.8M"},
                {"label": "Unbilled Receivables",   "value": "AED 4.1M",    "delta": "−12%"},
                {"label": "AR Days Outstanding",    "value": "42 days",     "delta": "−3 days"},
            ],
            "join_breakdown": [
                {"segment": "Postpaid Mobile",   "fusion": 8_240_000, "bss": 8_310_000, "gap_pct": 0.84},
                {"segment": "Enterprise FTTx",   "fusion": 3_120_000, "bss": 3_205_000, "gap_pct": 2.72},
                {"segment": "Roaming",           "fusion": 1_050_000, "bss": 1_018_000, "gap_pct": -3.05},
                {"segment": "Wholesale Voice",   "fusion":   470_000, "bss":   452_000, "gap_pct": -3.83},
            ],
            "sources_connected": ["Oracle Fusion GL", "BSS · Revenue Ledger (mocked)"],
        }

    @api.get("/telecom/revenue-assurance/alerts")
    async def revenue_assurance_alerts(user: dict = Depends_(get_current_user)):
        """Auto-detected leakage between network CDRs and BSS invoices."""
        return {
            "as_of": datetime.now(timezone.utc).isoformat(),
            "summary": {
                "total_leakage_aed": 184_500,
                "alerts_open":       17,
                "alerts_resolved":   42,
                "estimated_monthly_savings": "AED 50–80K",
            },
            "alerts": [
                {"id": "RA-2026-0042", "rule": "Unbilled Data CDRs > 100MB",  "amount_aed":  62_300, "subscribers": 138, "severity": "high",   "opened_at": "2026-04-12"},
                {"id": "RA-2026-0041", "rule": "Roaming events not invoiced",  "amount_aed":  48_200, "subscribers":  92, "severity": "high",   "opened_at": "2026-04-11"},
                {"id": "RA-2026-0040", "rule": "Enterprise SIP minutes drift", "amount_aed":  31_100, "subscribers":  14, "severity": "medium", "opened_at": "2026-04-10"},
                {"id": "RA-2026-0039", "rule": "Plan-rate downgrade gap",      "amount_aed":  22_400, "subscribers":  48, "severity": "medium", "opened_at": "2026-04-09"},
                {"id": "RA-2026-0038", "rule": "Voucher recharge not credited","amount_aed":  12_800, "subscribers":  31, "severity": "low",    "opened_at": "2026-04-08"},
                {"id": "RA-2026-0037", "rule": "Premium SMS un-rated",         "amount_aed":   7_700, "subscribers":  19, "severity": "low",    "opened_at": "2026-04-07"},
            ],
        }

    @api.get("/telecom/spectrum/licences")
    async def spectrum_licences(user: dict = Depends_(get_current_user)):
        """Spectrum + licence inventory with renewal countdown + utilisation."""
        return {
            "as_of": datetime.now(timezone.utc).isoformat(),
            "summary": {
                "total_licences":     14,
                "expiring_180d":       3,
                "annual_fee_aed":     14_750_000,
                "avg_utilisation_pct": 72,
            },
            "licences": [
                {"code": "TRA-2100-A", "band": "2100 MHz", "tech": "UMTS/LTE", "region": "UAE-North",   "start": "2018-01-01", "end": "2028-12-31", "annual_fee_aed": 3_200_000, "utilisation_pct": 81},
                {"code": "TRA-1800-B", "band": "1800 MHz", "tech": "LTE",      "region": "UAE-South",   "start": "2020-04-15", "end": "2030-04-14", "annual_fee_aed": 2_750_000, "utilisation_pct": 78},
                {"code": "TRA-3500-C", "band": "3.5 GHz",  "tech": "5G NR",    "region": "UAE-National","start": "2022-07-01", "end": "2032-06-30", "annual_fee_aed": 4_100_000, "utilisation_pct": 64},
                {"code": "TRA-700-D",  "band": "700 MHz",  "tech": "LTE/5G",   "region": "UAE-Rural",   "start": "2023-09-01", "end": "2026-08-31", "annual_fee_aed": 1_350_000, "utilisation_pct": 52},
                {"code": "TRA-26G-E",  "band": "26 GHz",   "tech": "5G mmWave","region": "UAE-Dubai",   "start": "2024-03-01", "end": "2026-02-28", "annual_fee_aed":   800_000, "utilisation_pct": 38},
                {"code": "CITC-3700",  "band": "3.7 GHz",  "tech": "5G NR",    "region": "KSA-Central", "start": "2023-11-01", "end": "2033-10-31", "annual_fee_aed": 2_550_000, "utilisation_pct": 88},
            ],
        }

    @api.get("/telecom/slicing/billing")
    async def slicing_billing(user: dict = Depends_(get_current_user)):
        """5G network-slicing billing intelligence — per-slice revenue + SLA."""
        return {
            "as_of": datetime.now(timezone.utc).isoformat(),
            "summary": {
                "active_slices":          24,
                "monthly_slice_revenue":  2_840_000,
                "sla_breach_credits":       128_500,
                "avg_slice_utilisation":  71,
            },
            "slices": [
                {"slice_id": "S-eMBB-001",  "type": "eMBB",   "tenant": "Etisalat e-Sports League",   "subscribers": 24_500, "revenue_aed":  680_000, "sla_target": "99.95%", "sla_actual": "99.97%", "status": "healthy"},
                {"slice_id": "S-URLLC-014", "type": "URLLC",  "tenant": "ADNOC Refinery Robotics",    "subscribers":    310, "revenue_aed":  525_000, "sla_target": "99.999%","sla_actual": "99.997%","status": "watch"},
                {"slice_id": "S-mMTC-029",  "type": "mMTC",   "tenant": "DEWA Smart Meters",          "subscribers": 412_000,"revenue_aed":  380_000, "sla_target": "99.90%", "sla_actual": "99.92%", "status": "healthy"},
                {"slice_id": "S-eMBB-007",  "type": "eMBB",   "tenant": "Expo 2030 Visitor Wi-Fi",    "subscribers": 18_400, "revenue_aed":  410_000, "sla_target": "99.95%", "sla_actual": "99.91%", "status": "breach"},
                {"slice_id": "S-URLLC-021", "type": "URLLC",  "tenant": "RTA Autonomous Buses",        "subscribers":    140, "revenue_aed":  445_000, "sla_target": "99.999%","sla_actual": "99.999%","status": "healthy"},
                {"slice_id": "S-mMTC-033",  "type": "mMTC",   "tenant": "Smart Dubai Traffic Sensors","subscribers": 98_200, "revenue_aed":  220_000, "sla_target": "99.90%", "sla_actual": "99.94%", "status": "healthy"},
                {"slice_id": "S-Custom-04", "type": "Custom", "tenant": "Etihad Cargo Tracking",      "subscribers":  3_200, "revenue_aed":  180_000, "sla_target": "99.95%", "sla_actual": "99.89%", "status": "watch"},
            ],
        }


# Tiny shim so we can keep this file standalone-importable
def Depends_(fn):
    from fastapi import Depends
    return Depends(fn)
