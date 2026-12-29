"""Mocked unit tests for Google Maps Platform upgrade & automatic fallback."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from modules.maps_service import (
    MapServiceError,
    compute_two_wheeler_route,
    google_find_stations_along_route,
    google_places_autocomplete,
)


def test_google_places_autocomplete_and_missing_key() -> None:
    with pytest.raises(MapServiceError, match="GOOGLE_MAPS_API_KEY"):
        google_places_autocomplete("Indiranagar", api_key="")

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "suggestions": [
            {"placePrediction": {"placeId": "p1", "text": {"text": "Indiranagar, Bengaluru, India"}}},
            {"placePrediction": {"placeId": "p2", "text": {"text": "Indiranagar Metro Station, Bengaluru"}}},
        ]
    }
    with patch("modules.maps_service.requests.post", return_value=mock_resp):
        preds = google_places_autocomplete("Indiranagar", api_key="FAKE_KEY", origin=(12.97, 77.59))
    assert len(preds) == 2
    assert preds[0]["place_id"] == "p1"


def test_google_two_wheeler_route_with_waypoint_and_steps() -> None:
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "routes": [
            {
                "description": "Old Airport Road",
                "distanceMeters": 7200,
                "duration": "1200s",
                "polyline": {"encodedPolyline": ""},
                "legs": [
                    {
                        "steps": [
                            {"navigationInstruction": {"instructions": "Head east on MG Road"}},
                            {"navigationInstruction": {"instructions": "Turn left onto 100ft Road"}},
                        ]
                    }
                ],
            }
        ]
    }
    with patch("modules.maps_service.requests.post", return_value=mock_resp) as mock_post:
        routes = compute_two_wheeler_route(
            (12.97, 77.59), (12.97, 77.65), api_key="FAKE_KEY", waypoints=[(12.97, 77.62)]
        )
        sent = mock_post.call_args.kwargs["json"]
        assert sent["travelMode"] == "TWO_WHEELER"
        assert "intermediates" in sent

    assert routes[0]["provider"] == "Google Routes API"
    assert len(routes[0]["steps"]) == 2


def test_google_find_stations_along_route_dedupes_and_handles_errors() -> None:
    route = [(12.97, 77.50), (12.97, 77.65), (12.97, 77.80)]
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "places": [
            {
                "id": "ev1",
                "displayName": {"text": "Ather Grid"},
                "formattedAddress": "MG Road",
                "location": {"latitude": 12.971, "longitude": 77.52},
                "types": ["electric_vehicle_charging_station"],
            },
            {
                "id": "gas1",
                "displayName": {"text": "IndianOil Pump"},
                "formattedAddress": "Whitefield",
                "location": {"latitude": 12.971, "longitude": 77.78},
                "types": ["gas_station"],
            },
        ]
    }
    with patch("modules.maps_service.requests.post", return_value=mock_resp):
        stations = google_find_stations_along_route(route, corridor_km=5.0, api_key="FAKE_KEY")

    # Deduped across sampled points: exactly 2 unique stations sorted origin -> destination
    assert len(stations) == 2
    assert [s["name"] for s in stations] == ["Ather Grid", "IndianOil Pump"]
    assert stations[0]["category"] == "EV Charging"
    assert stations[1]["category"] == "Petrol Pump"

    # Quota / network error raises MapServiceError cleanly (no fake data)
    with patch("modules.maps_service.requests.post", side_effect=requests.RequestException("429 quota")):
        with pytest.raises(MapServiceError, match="Google Places route search failed"):
            google_find_stations_along_route(route, api_key="FAKE_KEY")
