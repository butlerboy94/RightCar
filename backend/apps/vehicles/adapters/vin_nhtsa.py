# Real from day one (CLAUDE.md section 4): NHTSA vPIC is free, public,
# and needs no API key, so there's no reason to mock it. Unlike the other
# adapters in this build step, this one is a fast, synchronous read, not
# something with real business-process latency, so it's called directly
# from within the outbox handler (apps.vehicles.services), not through a
# webhook round trip.
import requests

from .vin_base import VinDecodeAdapter

NHTSA_DECODE_URL = "https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/{vin}?format=json"
REQUEST_TIMEOUT_SECONDS = 10


class NhtsaVinDecodeAdapter(VinDecodeAdapter):
    def decode(self, vin: str) -> dict:
        url = NHTSA_DECODE_URL.format(vin=vin)
        response = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        data = response.json()
        result = data["Results"][0]

        model_year = result.get("ModelYear")
        return {
            "year": int(model_year) if model_year else None,
            "make": result.get("Make") or "",
            "model": result.get("Model") or "",
            "raw": result,
        }
