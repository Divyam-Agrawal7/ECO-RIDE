"""Mocked unit tests for Two-Wheeler Routes & Parking Map service (offline safe)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from modules.maps_service import (
    MapServiceError,
    compute_two_wheeler_route,
    find_nearby_parking,
    format_duration,
    geocode_address,
)


def test_missing_api_key_raises_clear_error() -> None:
    with pytest.raises(MapServiceError, match="GOOGLE_MAPS_API_KEY"):
        geocode_address("Indiranagar, Bengaluru", api_key="")
    with pytest.raises(MapServiceError, match="GOOGLE_MAPS_API_KEY"):
        compute_two_wheeler_route((12.97, 77.59), (12.98, 77.64), api_key="")
    with pytest.raises(MapServiceError, match="GOOGLE_MAPS_API_KEY"):
        find_nearby_parking((12.97, 77.59), api_key="")


def test_geocode_invalid_address_and_network_failure() -> None:
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {"status": "ZERO_RESULTS", "results": []}

    with patch("modules.maps_service.requests.get", return_value=mock_resp):
        with pytest.raises(MapServiceError, match="Could not find coordinates"):
            geocode_address("Nonexistent Place XYZ", api_key="FAKE_KEY")

    with patch("modules.maps_service.requests.get", side_effect=requests.RequestException("offline")):
        with pytest.raises(MapServiceError, match="Geocoding request failed"):
            geocode_address("Bengaluru", api_key="FAKE_KEY")


def test_valid_two_wheeler_route_response() -> None:
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "routes": [
            {
                "description": "MG Road",
                "distanceMeters": 5400,
                "duration": "1080s",
                "polyline": {"encodedPolyline": ""},
            }
        ]
    }
    with patch("modules.maps_service.requests.post", return_value=mock_resp) as mock_post:
        routes = compute_two_wheeler_route((12.97, 77.59), (12.98, 77.64), api_key="FAKE_KEY")
        # Confirm TWO_WHEELER travelMode was sent (never BICYCLE!).
        sent_body = mock_post.call_args.kwargs["json"]
        assert sent_body["travelMode"] == "TWO_WHEELER"

    assert len(routes) == 1
    assert routes[0]["distance_km"] == 5.4
    assert routes[0]["duration_text"] == format_duration(1080)


def test_nearby_parking_classification_and_empty_results() -> None:
    mock_empty = MagicMock()
    mock_empty.raise_for_status.return_value = None
    mock_empty.json.return_value = {"places": []}
    with patch("modules.maps_service.requests.post", return_value=mock_empty):
        assert find_nearby_parking((12.97, 77.59), api_key="FAKE_KEY") == []

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "places": [
            {
                "displayName": {"text": "City Mall Parking"},
                "formattedAddress": "MG Road, Bengaluru",
                "location": {"latitude": 12.975, "longitude": 77.600},
                "types": ["parking"],
            },
            {
                "displayName": {"text": "Metro Two-Wheeler Parking"},
                "formattedAddress": "Indiranagar, Bengaluru",
                "location": {"latitude": 12.978, "longitude": 77.640},
                "types": ["parking"],
            },
        ]
    }
    with patch("modules.maps_service.requests.post", return_value=mock_resp):
        results = find_nearby_parking((12.97, 77.59), api_key="FAKE_KEY")

    # Confirmed Two-Wheeler Parking prioritized first; generic labelled General Parking.
    assert results[0]["category"] == "Two-Wheeler Parking"
    assert results[1]["category"] == "General Parking"
    assert "Live parking availability is not provided" in results[0]["availability_note"]
