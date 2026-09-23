# The real NHTSA vPIC adapter, network mocked with `responses` so tests
# never depend on the actual API being reachable.
import responses

from apps.vehicles.adapters.vin_nhtsa import NHTSA_DECODE_URL, NhtsaVinDecodeAdapter

VIN = "1HGCM82633A004352"


@responses.activate
def test_decode_parses_year_make_model():
    responses.add(
        responses.GET,
        NHTSA_DECODE_URL.format(vin=VIN),
        json={"Results": [{"Make": "HONDA", "Model": "Accord", "ModelYear": "2003"}]},
        status=200,
    )

    result = NhtsaVinDecodeAdapter().decode(VIN)

    assert result == {
        "year": 2003,
        "make": "HONDA",
        "model": "Accord",
        "raw": {"Make": "HONDA", "Model": "Accord", "ModelYear": "2003"},
    }


@responses.activate
def test_decode_handles_a_missing_model_year():
    responses.add(
        responses.GET,
        NHTSA_DECODE_URL.format(vin=VIN),
        json={"Results": [{"Make": "", "Model": "", "ModelYear": ""}]},
        status=200,
    )

    result = NhtsaVinDecodeAdapter().decode(VIN)

    assert result["year"] is None
    assert result["make"] == ""
    assert result["model"] == ""
