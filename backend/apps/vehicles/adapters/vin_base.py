from abc import ABC, abstractmethod


class VinDecodeAdapter(ABC):
    @abstractmethod
    def decode(self, vin: str) -> dict:
        """Returns at least {"year": int | None, "make": str, "model": str},
        plus whatever else the provider returns, stored as-is in
        Vehicle.raw_decode."""
