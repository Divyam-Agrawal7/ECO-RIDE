"""Mocked unit tests for Route-Based EV Charging & Petrol/Diesel Station Finder."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from modules.maps_service import (
    MapServiceError,
    _ROUTE_STATION_CACHE,
    build_google_maps_nav_url,
    distance_and_position_along_route,
    find_stations_along_route,
    osm_compute_route,
    sample_route_points,
)


def test_sample_route_points_covers_start_middle_and_end() -> None:
    # ~30 km route straight east
    route = [(12.97, 77.50 + i * 0.03) for i in range(11)]
    samples = sample_route_points(route, interval_km=6.0, max_samples=6)
    assert samples[0] == route[0]
    assert samples[-1] == route[-1]
    assert len(samples) >= 3


def test_route_discovery_finds_ev_petrol_diesel_dedupes_and_sorts() -> None:
    _ROUTE_STATION_CACHE.clear()
    route = [(12.97, 77.50), (12.97, 77.60), (12.97, 77.70), (12.97, 77.80)]

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "elements": [
            # Station near END (diesel explicitly tagged)
            {
                "type": "node", "id": 103, "lat": 12.971, "lon": 77.79,
                "tags": {"amenity": "fuel", "name": "Highway Fuel End", "brand": "IndianOil", "fuel:petrol": "yes", "fuel:diesel": "yes"},
            },
            # Station near START (EV charger)
            {
                "type": "node", "id": 101, "lat": 12.971, "lon": 77.51,
                "tags": {"amenity": "charging_station", "name": "Ather Start Hub", "operator": "Ather", "socket:type2": "yes", "output": "7.4 kW"},
            },
            # Duplicate of EV charger near START (same id!)
            {
                "type": "node", "id": 101, "lat": 12.971, "lon": 77.51,
                "tags": {"amenity": "charging_station", "name": "Ather Start Hub"},
            },
            # Station near MIDDLE (fuel WITHOUT diesel tag -> must NOT claim diesel!)
            {
                "type": "node", "id": 102, "lat": 12.972, "lon": 77.65,
                "tags": {"amenity": "fuel", "name": "Midway Petrol Pump", "brand": "HP"},
            },
            # Station WAY outside 5 km corridor -> excluded by default!
            {
                "type": "node", "id": 999, "lat": 13.15, "lon": 77.65,
                "tags": {"amenity": "fuel", "name": "Far Off Pump"},
            },
        ]
    }

    with patch("modules.maps_service.requests.post", return_value=mock_resp):
        stations = find_stations_along_route(route, corridor_km=5.0, use_cache=False)

    # 3 unique in-corridor stations (duplicate removed, far-off excluded)
    assert len(stations) == 3
    # Sorted strictly origin -> destination!
    assert [s["name"] for s in stations] == ["Ather Start Hub", "Midway Petrol Pump", "Highway Fuel End"]
    assert stations[0]["category"] == "EV Charging"
    assert stations[0]["connector_types"] == "Type 2"
    # Honest diesel classification
    assert stations[1]["has_diesel"] is False
    assert "Diesel Fuel Stations" not in stations[1]["categories"]
    assert stations[2]["has_diesel"] is True
    assert "Diesel Fuel Stations" in stations[2]["categories"]


def test_failed_overpass_request_raises_without_fabricating() -> None:
    _ROUTE_STATION_CACHE.clear()
    route = [(12.97, 77.50), (12.97, 77.70)]
    with patch("modules.maps_service.requests.post", side_effect=requests.RequestException("rate limited")):
        with pytest.raises(MapServiceError, match="Overpass API"):
            find_stations_along_route(route, corridor_km=5.0, use_cache=False)


def test_osrm_waypoint_rerouting_and_nav_url() -> None:
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "routes": [
            {
                "distance": 18500,
                "duration": 2100,
                "geometry": {"coordinates": [[77.50, 12.97], [77.60, 12.97], [77.70, 12.97]]},
            }
        ]
    }
    with patch("modules.maps_service.requests.get", return_value=mock_resp) as mock_get:
        routes = osm_compute_route((12.97, 77.50), (12.97, 77.70), waypoints=[(12.97, 77.60)])
        assert "77.5,12.97;77.6,12.97;77.7,12.97" in mock_get.call_args.args[0]

    assert routes[0]["distance_km"] == 18.5
    url = build_google_maps_nav_url(12.9716, 77.5946)
    assert "destination=12.971600,77.594600" in url


def test_distance_and_position_along_route() -> None:
    route = [(12.97, 77.50), (12.97, 77.60), (12.97, 77.70)]
    off, along, total = distance_and_position_along_route((12.97, 77.60), route)
    assert off == 0.0
    assert along > 0
    assert total > along
