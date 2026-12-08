"""Read-only connector for Dr. Mehta's Hospitals' existing HMS."""
from .hms_connector import HMSReadOnlyConnector
from .seed_hms import ensure_hms_seeded

__all__ = ["HMSReadOnlyConnector", "ensure_hms_seeded"]
