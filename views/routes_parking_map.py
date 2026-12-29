"""Interactive Route-Based Energy (EV Charging) & Fuel (Petrol/Diesel) Station Finder.

Preserves all existing EcoRide map features:
- Live Open-Meteo weather badge with safety advisories
- Configured rental hubs & available motorbikes/scooters
- Route-based discovery of BOTH EV charging & petrol/diesel fuel stations
  along the entire OSRM driving route (beginning, middle, and end)
- Multi-category filters, distinct markers, legend & selected-station details
- External Navigate links + Add Stop to Route (real OSRM waypoint rerouting)
- Smart EV battery reachability badges (applied ONLY to EV charging stations)
- Optional radius-based Nearby Stations mode
- Trip Cost, Range & Battery Estimator
- Emergency / Unserviceable Bike Drop-Off Showroom Finder
"""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from modules.config_manager import load_config
from modules.constants import DEFAULT_MAP_CENTER, DEFAULT_MAP_CITY, format_inr
from modules.maps_service import (
    MapServiceError,
    build_google_maps_nav_url,
    compute_two_wheeler_route,
    find_nearby_parking,
    find_stations_along_route,
    geocode_address,
    get_google_maps_api_key,
    google_find_stations_along_route,
    google_places_autocomplete,
    haversine_km,
    osm_compute_route,
    osm_find_nearby_charging_stations,
    osm_find_nearby_parking,
    osm_geocode_address,
    osm_search_locations,
)
from modules.storage import StorageError, save_stations
from modules.weather_estimator import estimate_trip_cost_and_battery, fetch_live_weather
from views.styles import render_empty_state, render_page_header


def _build_leaflet_html(
    center: tuple[float, float],
    all_stations: list[dict[str, Any]],
    available_bikes_count: int,
    available_bikes_preview: list[str],
    destination: dict[str, Any] | None = None,
    nearest_showroom: dict[str, Any] | None = None,
    routes: list[dict[str, Any]] | None = None,
    parking: list[dict[str, Any]] | None = None,
    charging: list[dict[str, Any]] | None = None,
    route_stations: list[dict[str, Any]] | None = None,
    selected_station_uid: str | None = None,
    waypoint_stop: dict[str, Any] | None = None,
) -> str:
    """Build interactive Leaflet map HTML with distinct EV, Petrol, Diesel, and route markers."""
    payload = json.dumps(
        {
            "center": [center[0], center[1]],
            "stations": all_stations,
            "avail_count": available_bikes_count,
            "avail_preview": available_bikes_preview,
            "destination": destination,
            "nearest_showroom": nearest_showroom,
            "routes": routes or [],
            "parking": parking or [],
            "charging": charging or [],
            "route_stations": route_stations or [],
            "selected_uid": selected_station_uid,
            "waypoint_stop": waypoint_stop,
        }
    )
    return f"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
    html, body, #map {{ height: 100%; width: 100%; margin: 0; padding: 0; border-radius: 10px; }}
    .leaflet-popup-content {{ font-family: -apple-system, BlinkMacSystemFont, sans-serif; font-size: 12px; line-height: 1.45; }}
    .legend {{
      background: rgba(255,255,255,0.95); padding: 8px 10px; border-radius: 8px;
      box-shadow: 0 2px 10px rgba(0,0,0,0.18); font-family: sans-serif; font-size: 11px; line-height: 1.65;
    }}
    .dot {{ display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:6px; vertical-align:middle; }}
  </style>
</head>
<body>
  <div id="map"></div>
  <script>
    const payload = {payload};
    const map = L.map('map').setView(payload.center, 12);
    L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors'
    }}).addTo(map);

    const bounds = [];

    // Configured Rental Hubs & Emergency Showrooms
    (payload.stations || []).forEach((s) => {{
      if (s.lat == null || s.lng == null) return;
      const pt = [s.lat, s.lng];
      const isEmergency = Boolean(s.emergency_dropoff);
      const color = isEmergency ? '#18181B' : '#52525B';
      const bikesList = (payload.avail_preview || []).join('<br/>');
      const popup = '<b>' + s.name + '</b>'
        + '<br/><i>' + (s.type || 'Rental Hub') + '</i>'
        + '<br/>' + (s.address || '')
        + (s.phone ? '<br/>📞 ' + s.phone : '')
        + '<br/><b>Fleet Available:</b> ' + payload.avail_count + ' bike(s)'
        + (bikesList ? '<br/><small>' + bikesList + '</small>' : '');
      L.circleMarker(pt, {{ radius: 8, color: '#ffffff', weight: 2, fillColor: color, fillOpacity: 0.92 }})
        .addTo(map).bindPopup(popup);
      bounds.push(pt);
    }});

    // Routes (full OSRM geometry)
    const routeColors = ['#2563EB', '#10B981', '#F59E0B'];
    (payload.routes || []).forEach((r, idx) => {{
      if (r.coordinates && r.coordinates.length > 1) {{
        const poly = L.polyline(r.coordinates, {{
          color: routeColors[idx % routeColors.length],
          weight: idx === 0 ? 5 : 3.5,
          opacity: 0.9,
          dashArray: idx === 0 ? null : '6, 6'
        }}).addTo(map);
        poly.bindPopup('<b>' + r.description + '</b><br/>' + r.distance_km + ' km • ' + r.duration_text);
        poly.getLatLngs().forEach(ll => bounds.push([ll.lat, ll.lng]));
      }}
    }});

    // Waypoint stop marker if added
    if (payload.waypoint_stop && payload.waypoint_stop.lat != null) {{
      const wp = [payload.waypoint_stop.lat, payload.waypoint_stop.lng];
      L.circle(wp, {{ radius: 300, color: '#8B5CF6', fillColor: '#C4B5FD', fillOpacity: 0.35, weight: 2 }}).addTo(map);
    }}

    // Route-based EV & Fuel Stations (distinct accessible colors!)
    (payload.route_stations || []).forEach((st) => {{
      const pt = [st.lat, st.lng];
      const isSelected = payload.selected_uid && st.station_uid === payload.selected_uid;
      let fill = '#F97316'; // Petrol Pump (orange)
      let stroke = '#7C2D12';
      let icon = '⛽';
      if (st.category === 'EV Charging') {{
        fill = '#10B981'; stroke = '#064E3B'; icon = '⚡';
      }} else if (st.has_diesel) {{
        fill = '#2563EB'; stroke = '#1E3A8A'; icon = '🛢️';
      }}
      if (isSelected) {{
        L.circle(pt, {{ radius: 380, color: '#FACC15', fillColor: '#FEF08A', fillOpacity: 0.35, weight: 3 }}).addTo(map);
      }}
      const details = st.category === 'EV Charging'
        ? '<br/>Connectors: ' + st.connector_types + '<br/>Power: ' + st.charging_power
        : '<br/>Fuel: ' + st.fuel_types;
      const popup = '<b>' + icon + ' ' + st.name + '</b>'
        + '<br/>Type: <b>' + st.category + '</b>'
        + '<br/>Brand/Operator: ' + st.operator
        + details
        + '<br/>Route Position: <b>' + st.distance_along_route_km + ' km</b> from origin'
        + '<br/>Off-Route Distance: ' + st.distance_from_route_km + ' km'
        + '<br/>Remaining: ' + st.remaining_route_km + ' km'
        + '<br/>Hours: ' + st.opening_hours
        + '<br/><small><i>' + st.live_info_note + '</i></small>';
      L.circleMarker(pt, {{ radius: isSelected ? 10 : 7.5, color: stroke, weight: 2, fillColor: fill, fillOpacity: 0.94 }})
        .addTo(map).bindPopup(popup);
      bounds.push(pt);
    }});

    // Destination marker
    if (payload.destination && payload.destination.lat != null) {{
      const d = [payload.destination.lat, payload.destination.lng];
      L.circleMarker(d, {{ radius: 10, color: '#7F1D1D', weight: 2, fillColor: '#EF4444', fillOpacity: 0.95 }})
        .addTo(map)
        .bindPopup('<b>Destination:</b> ' + (payload.destination.formatted_address || 'Selected'));
      bounds.push(d);
    }}

    // Nearby parking markers
    (payload.parking || []).forEach((p) => {{
      const pt = [p.lat, p.lng];
      const color = p.category === 'Two-Wheeler Parking' ? '#0D9488' : '#64748B';
      L.circleMarker(pt, {{ radius: 6.5, color: '#ffffff', weight: 1.5, fillColor: color, fillOpacity: 0.9 }})
        .addTo(map)
        .bindPopup('<b>🅿️ ' + p.name + '</b><br/>Type: ' + p.category + '<br/>' + p.address);
      bounds.push(pt);
    }});

    // Nearby radius EV charging markers
    (payload.charging || []).forEach((c) => {{
      const pt = [c.lat, c.lng];
      L.circleMarker(pt, {{ radius: 7.5, color: '#78350F', weight: 2, fillColor: '#FACC15', fillOpacity: 0.95 }})
        .addTo(map)
        .bindPopup('<b>⚡ ' + c.name + '</b><br/>Operator: ' + c.operator + '<br/>Distance: ' + c.distance_km + ' km');
      bounds.push(pt);
    }});

    if (payload.nearest_showroom && payload.nearest_showroom.lat != null) {{
      const ns = [payload.nearest_showroom.lat, payload.nearest_showroom.lng];
      L.circle(ns, {{ radius: 450, color: '#EF4444', fillColor: '#FCA5A5', fillOpacity: 0.25, weight: 2 }}).addTo(map);
    }}

    // Legend
    const legend = L.control({{ position: 'bottomright' }});
    legend.onAdd = function() {{
      const div = L.DomUtil.create('div', 'legend');
      div.innerHTML =
        '<div><span class="dot" style="background:#10B981;"></span>EV Charging (along route)</div>' +
        '<div><span class="dot" style="background:#F97316;"></span>Petrol Pump</div>' +
        '<div><span class="dot" style="background:#2563EB;"></span>Petrol &amp; Diesel</div>' +
        '<div><span class="dot" style="background:#EF4444;"></span>Destination</div>' +
        '<div><span class="dot" style="background:#18181B;"></span>Rental Hub / Showroom</div>' +
        '<div><span class="dot" style="background:#0D9488;"></span>Two-Wheeler Parking</div>';
      return div;
    }};
    legend.addTo(map);

    if (bounds.length > 1) {{
      map.fitBounds(bounds, {{ padding: [36, 36] }});
    }}
  </script>
</body>
</html>
"""


def render_routes_parking_map(state: dict[str, Any]) -> None:
    """Render the upgraded Route-Based Energy & Fuel Station Finder and Map."""
    bikes: list[dict[str, Any]] = state.get("bikes", [])
    stations: list[dict[str, Any]] = state.setdefault("stations", [])
    api_key = get_google_maps_api_key()
    cfg = load_config()

    available_bikes = [b for b in bikes if str(b.get("status", "")).strip() == "Available"]
    avail_preview = [f"• {b['bike_id']} {b['model']} ({format_inr(b['price_per_hour'])}/hr)" for b in available_bikes[:5]]

    render_page_header(
        "Route-Based Energy & Fuel Station Finder",
        f"Discover EV charging stations AND petrol/diesel pumps along the ENTIRE driving route ({DEFAULT_MAP_CITY}).",
        icon="🗺️",
    )

    # Honest active mapping provider indicator
    if api_key:
        st.success("🗺️ **Active Provider: Google Maps Platform** (`TWO_WHEELER` Routes API + Places API, with automatic OSRM/OpenStreetMap fallback on error).")
    else:
        st.info("🗺️ **Active Provider: OpenStreetMap / OSRM Fallback** (`GOOGLE_MAPS_API_KEY` not set — add it in `.streamlit/secrets.toml` or env vars to enable Google `TWO_WHEELER` routing & Places API).")

    # Live Open-Meteo weather badge
    w_lat, w_lng = DEFAULT_MAP_CENTER
    if st.session_state.get("map_dest"):
        w_lat = float(st.session_state["map_dest"]["lat"])
        w_lng = float(st.session_state["map_dest"]["lng"])
    try:
        wx = fetch_live_weather(w_lat, w_lng, ttl_seconds=int(cfg.get("weather_cache_ttl_seconds", 600)))
        stale_tag = " • *stale cache*" if wx.get("is_stale") else (" • *cached*" if wx.get("from_cache") else " • *live*")
        st.info(
            f"{wx['icon']} **{wx['temperature_c']}°C — {wx['condition']}** &nbsp;|&nbsp; "
            f"💨 Wind: **{wx['wind_speed_kmh']} km/h** &nbsp;|&nbsp; "
            f"💧 Rain: **{wx['precipitation_mm']} mm** &nbsp;|&nbsp; "
            f"Updated: `{wx['updated_at']}`{stale_tag}"
            + (f"\n\n{wx['advisory']}" if wx.get("advisory") else "")
        )
    except RuntimeError as exc:
        st.caption(f"🌡️ Live weather unavailable right now: {exc}")

    tabs = st.tabs(
        [
            "🗺️ Route Station Finder (EV + Fuel)",
            "⚡ Trip Cost & Battery Estimator",
            "🆘 Emergency Showroom Drop-Off",
            "📍 Manage Stations & Showrooms",
            "⚙️ API Setup Guide",
        ]
    )

    # TAB 1: FULL ROUTE-BASED EV + PETROL/DIESEL STATION FINDER
    with tabs[0]:
        col_ctrl, col_map = st.columns([1.0, 1.65])
        with col_ctrl:
            with st.container(border=True):
                st.markdown("#### 1. Origin & Destination")
                origin_coords = DEFAULT_MAP_CENTER
                if stations:
                    st_opts = [f"{s['station_id']} — {s['name']}" for s in stations]
                    chosen = st.selectbox("Starting Rental Hub", st_opts, key="map_st_sel")
                    sid = chosen.split(" — ")[0]
                    st_obj = next(s for s in stations if s["station_id"] == sid)
                    origin_coords = (float(st_obj["lat"]), float(st_obj["lng"]))

                dest_address = st.text_input(
                    "Type destination (GMaps-style suggestions appear below)",
                    placeholder="e.g. Indiranagar, Mysore Road, Whitefield",
                    key="map_dest_addr",
                )
                picked_dest_geo: dict[str, Any] | None = None
                if len(dest_address.strip()) >= 3:
                    suggestions: list[dict[str, Any]] = []
                    if api_key:
                        try:
                            suggestions = google_places_autocomplete(dest_address.strip(), api_key=api_key, origin=origin_coords)
                        except MapServiceError:
                            suggestions = osm_search_locations(dest_address.strip(), limit=8, origin=origin_coords)
                    else:
                        suggestions = osm_search_locations(dest_address.strip(), limit=8, origin=origin_coords)
                    if suggestions:
                        sug_labels = [
                            f"{s['distance_km']:.1f} km — {s['formatted_address']}" if s.get("distance_km") is not None else s["formatted_address"]
                            for s in suggestions
                        ]
                        chosen_sug = st.selectbox(
                            "📍 Select exact location (closest → farthest)",
                            sug_labels,
                            key="map_dest_suggest",
                        )
                        picked_dest_geo = suggestions[sug_labels.index(chosen_sug)]

                corridor_km = st.slider("Route Corridor Width (km each side)", 1.0, 10.0, 5.0, step=0.5, key="map_corridor")
                sample_km = st.slider("Route Sample Interval (km)", 3.0, 12.0, 6.0, step=1.0, key="map_sample_km")
                include_outside = st.checkbox("Include stations slightly outside corridor", value=False, key="map_inc_out")

                # Smart EV Range Integration (applies ONLY to EV Charging stations)
                with st.expander("🔋 Smart EV Range Filter (Optional)", expanded=False):
                    ev_bat_pct = st.slider("Current Bike Battery (%)", 5, 100, 70, key="ev_rng_pct")
                    ev_cap = float(cfg.get("default_battery_capacity_kwh", 2.9))
                    ev_kwh_km = float(cfg.get("default_energy_kwh_per_km", 0.032))
                    ev_reserve = float(cfg.get("battery_safety_reserve_pct", 15.0))
                    est_range_km = round((ev_cap * max(0.0, ev_bat_pct - ev_reserve) / 100.0) / ev_kwh_km, 1)
                    st.caption(f"Usable range (with {ev_reserve:.0f}% reserve): **~{est_range_km} km**")

                b1, b2, b3 = st.columns(3)
                route_btn = b1.button("🧭 Find Along Route", type="primary", width="stretch")
                park_btn = b2.button("🅿️ Parking", width="stretch")
                nearby_ev_btn = b3.button("⚡ Nearby EV", width="stretch")

            def _resolve_dest() -> dict[str, Any] | None:
                if picked_dest_geo is not None and picked_dest_geo.get("lat") is not None:
                    st.session_state["map_dest"] = picked_dest_geo
                    return picked_dest_geo
                if picked_dest_geo is not None and picked_dest_geo.get("formatted_address"):
                    raw_addr = picked_dest_geo["formatted_address"]
                else:
                    raw_addr = dest_address.strip()
                if not raw_addr:
                    return st.session_state.get("map_dest")
                if api_key:
                    try:
                        geo = geocode_address(raw_addr, api_key=api_key)
                    except MapServiceError:
                        geo = osm_geocode_address(raw_addr)
                else:
                    geo = osm_geocode_address(raw_addr)
                st.session_state["map_dest"] = geo
                return geo

            if route_btn:
                if not dest_address.strip():
                    st.error("Please enter a destination address or landmark.")
                else:
                    try:
                        with st.spinner("Calculating full route & discovering EV + fuel stations along the corridor..."):
                            dest_geo = _resolve_dest()
                            if dest_geo:
                                fallback_used = False
                                if api_key:
                                    try:
                                        routes = compute_two_wheeler_route(origin_coords, (dest_geo["lat"], dest_geo["lng"]), api_key=api_key)
                                    except MapServiceError as g_err:
                                        st.warning(f"Google Routes API unavailable ({g_err}). Falling back to OSRM.")
                                        routes = osm_compute_route(origin_coords, (dest_geo["lat"], dest_geo["lng"]))
                                        fallback_used = True
                                else:
                                    routes = osm_compute_route(origin_coords, (dest_geo["lat"], dest_geo["lng"]))

                                # Sort routes so shortest route is ALWAYS index 0 (auto-selected!)
                                routes.sort(key=lambda r: (float(r["distance_km"]), int(r.get("duration_seconds", 0))))
                                for i, r in enumerate(routes, start=1):
                                    r["route_number"] = i
                                    tag = " ⭐ Shortest / Recommended" if i == 1 else " (Alternative)"
                                    r["description"] = f"Route {i}{tag} — {r['distance_km']} km • {r['duration_text']}"
                                st.session_state["map_routes"] = routes
                                st.session_state["map_selected_route_idx"] = 0
                                st.session_state["map_waypoint"] = None
                                st.session_state["map_selected_uid"] = None

                                # Route-wide EV & fuel discovery (Google Places first when key set, Overpass fallback/supplement)
                                found: list[dict[str, Any]] = []
                                if api_key and not fallback_used:
                                    try:
                                        found = google_find_stations_along_route(
                                            routes[0]["coordinates"],
                                            corridor_km=corridor_km,
                                            sample_interval_km=sample_km,
                                            api_key=api_key,
                                            include_outside_corridor=include_outside,
                                        )
                                    except MapServiceError:
                                        found = []
                                if not found:
                                    found = find_stations_along_route(
                                        routes[0]["coordinates"],
                                        corridor_km=corridor_km,
                                        sample_interval_km=sample_km,
                                        include_outside_corridor=include_outside,
                                    )
                                st.session_state["map_route_stations"] = found
                                ev_c = sum(1 for x in found if x["category"] == "EV Charging")
                                fuel_c = len(found) - ev_c
                                st.success(
                                    f"Auto-selected **{routes[0]['distance_km']} km** shortest route — "
                                    f"Found **{ev_c} EV charging** + **{fuel_c} fuel** station(s) along the entire corridor!"
                                )
                    except MapServiceError as exc:
                        st.error(str(exc))

            if park_btn:
                try:
                    target_geo = _resolve_dest()
                    center_pt = (target_geo["lat"], target_geo["lng"]) if target_geo else origin_coords
                    results = (
                        find_nearby_parking(center_pt, radius_meters=2000, api_key=api_key)
                        if api_key
                        else osm_find_nearby_parking(center_pt, radius_meters=2000)
                    )
                    st.session_state["map_parking"] = results
                    st.success(f"Found {len(results)} nearby parking location(s).")
                except MapServiceError as exc:
                    st.error(str(exc))

            if nearby_ev_btn:
                try:
                    target_geo = _resolve_dest()
                    center_pt = (target_geo["lat"], target_geo["lng"]) if target_geo else origin_coords
                    ev_results = osm_find_nearby_charging_stations(center_pt, radius_meters=2500)
                    st.session_state["map_charging"] = ev_results
                    st.success(f"Found {len(ev_results)} nearby EV charging station(s) (radius mode).")
                except MapServiceError as exc:
                    st.error(str(exc))

        all_route_stations: list[dict[str, Any]] = st.session_state.get("map_route_stations", [])

        # Interactive route selector (auto-selects shortest) + category filter bar ABOVE the map
        with col_map:
            avail_routes = st.session_state.get("map_routes", [])
            if len(avail_routes) > 1:
                r_labels = [r["description"] for r in avail_routes]
                sel_idx = int(st.session_state.get("map_selected_route_idx", 0))
                sel_idx = min(sel_idx, len(avail_routes) - 1)
                chosen_r = st.radio(
                    "Choose Route (shortest is auto-selected; live traffic/usage telemetry is unavailable on OSRM)",
                    r_labels,
                    index=sel_idx,
                    horizontal=True,
                    key="map_route_radio",
                )
                new_idx = r_labels.index(chosen_r)
                if new_idx != sel_idx:
                    st.session_state["map_selected_route_idx"] = new_idx
                    try:
                        refreshed = find_stations_along_route(
                            avail_routes[new_idx]["coordinates"],
                            corridor_km=corridor_km,
                            sample_interval_km=sample_km,
                            include_outside_corridor=include_outside,
                        )
                        st.session_state["map_route_stations"] = refreshed
                        all_route_stations = refreshed
                    except MapServiceError as exc:
                        st.error(str(exc))
                # Order selected route first so Leaflet draws it boldest in blue
                ordered_routes = [avail_routes[new_idx]] + [r for i, r in enumerate(avail_routes) if i != new_idx]
            else:
                ordered_routes = avail_routes

            ev_total = sum(1 for s in all_route_stations if "EV Charging" in s.get("categories", []))
            petrol_total = sum(1 for s in all_route_stations if "Petrol Pumps" in s.get("categories", []))
            diesel_total = sum(1 for s in all_route_stations if "Diesel Fuel Stations" in s.get("categories", []))

            filter_options = [
                f"EV Charging ({ev_total})",
                f"Petrol Pumps ({petrol_total})",
            ]
            if diesel_total > 0:
                filter_options.append(f"Diesel Fuel Stations ({diesel_total})")

            selected_cats = st.multiselect(
                "Filter Station Categories Along Route",
                filter_options,
                default=filter_options,
                key="map_cat_filter",
            )
            active_keys = set()
            for lbl in selected_cats:
                if lbl.startswith("EV Charging"):
                    active_keys.add("EV Charging")
                elif lbl.startswith("Petrol Pumps"):
                    active_keys.add("Petrol Pumps")
                elif lbl.startswith("Diesel Fuel Stations"):
                    active_keys.add("Diesel Fuel Stations")

            filtered_stations = [
                s for s in all_route_stations
                if any(cat in active_keys for cat in s.get("categories", []))
            ] if all_route_stations else []

            html_map = _build_leaflet_html(
                center=origin_coords,
                all_stations=stations,
                available_bikes_count=len(available_bikes),
                available_bikes_preview=avail_preview,
                destination=st.session_state.get("map_dest"),
                nearest_showroom=st.session_state.get("map_nearest_showroom"),
                routes=ordered_routes,
                parking=st.session_state.get("map_parking", []),
                charging=st.session_state.get("map_charging", []),
                route_stations=filtered_stations,
                selected_station_uid=st.session_state.get("map_selected_uid"),
                waypoint_stop=st.session_state.get("map_waypoint"),
            )
            components.html(html_map, height=520)

        # Station Results Panel sorted strictly by position along the route (origin -> destination)
        if all_route_stations:
            routes_now = ordered_routes
            if routes_now:
                tot_km = max(0.1, float(routes_now[0]["distance_km"]))
                start_cnt = sum(1 for s in all_route_stations if s["distance_along_route_km"] <= tot_km / 3.0)
                mid_cnt = sum(1 for s in all_route_stations if tot_km / 3.0 < s["distance_along_route_km"] <= 2.0 * tot_km / 3.0)
                end_cnt = sum(1 for s in all_route_stations if s["distance_along_route_km"] > 2.0 * tot_km / 3.0)
                st.caption(
                    f"Route Summary: **{routes_now[0]['distance_km']} km** • **{routes_now[0]['duration_text']}** • "
                    f"Coverage — Start: **{start_cnt}** | Middle: **{mid_cnt}** | Near Destination: **{end_cnt}**. "
                    "*Live fuel prices, charger availability, and crowd usage counts are not provided by OpenStreetMap/OSRM.*"
                )
            f1, f2 = st.columns([1.2, 1.0])
            with f1:
                brand_q = st.text_input("Filter by operator / brand / name", key="rs_brand_q", placeholder="e.g. Ather, IndianOil, HP")
            with f2:
                max_off = st.slider("Max distance from route (km)", 0.5, float(corridor_km) + 5.0, float(corridor_km), step=0.5, key="rs_max_off")

            display_list = [
                s for s in filtered_stations
                if s["distance_from_route_km"] <= max_off
                and (not brand_q.strip() or brand_q.strip().lower() in f"{s['name']} {s['operator']}".lower())
            ]

            if not display_list:
                render_empty_state("No Stations Match Filters", "Try widening the route corridor slider or clearing the brand filter.", "⛽")
            else:
                ev_cap = float(cfg.get("default_battery_capacity_kwh", 2.9))
                ev_kwh_km = float(cfg.get("default_energy_kwh_per_km", 0.032))
                ev_reserve = float(cfg.get("battery_safety_reserve_pct", 15.0))
                usable_rng = round((ev_cap * max(0.0, st.session_state.get("ev_rng_pct", 70) - ev_reserve) / 100.0) / ev_kwh_km, 1)

                rows = []
                for s in display_list:
                    ev_reach = "N/A (Fuel)"
                    if s["category"] == "EV Charging":
                        ev_reach = "✅ Reachable" if s["distance_along_route_km"] <= usable_rng else "⚠️ Beyond EV range"
                    rows.append(
                        {
                            "Along Route (km)": s["distance_along_route_km"],
                            "Station": s["name"],
                            "Category": s["category"],
                            "Brand / Operator": s["operator"],
                            "Off-Route (km)": s["distance_from_route_km"],
                            "Remaining (km)": s["remaining_route_km"],
                            "Details": f"{s['connector_types']} / {s['charging_power']}" if s["category"] == "EV Charging" else s["fuel_types"],
                            "EV Range Check": ev_reach,
                            "Hours": s["opening_hours"],
                        }
                    )
                st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

                # Station Details, External Navigate Link & Add Stop to Route (OSRM Rerouting)
                st.markdown("##### Selected Station Actions (Navigate or Add Stop to Route)")
                sel_lbl = st.selectbox(
                    "Choose a station along the route",
                    [f"{i+1}. {s['name']} ({s['category']} • {s['distance_along_route_km']} km from start)" for i, s in enumerate(display_list)],
                    key="rs_action_sel",
                )
                sel_idx = int(sel_lbl.split(".")[0]) - 1
                sel_st = display_list[sel_idx]
                st.session_state["map_selected_uid"] = sel_st["station_uid"]

                ac1, ac2 = st.columns(2)
                nav_url = build_google_maps_nav_url(sel_st["lat"], sel_st["lng"], sel_st["name"])
                ac1.link_button("🧭 Navigate to Station (Google Maps)", nav_url, width="stretch")
                if ac2.button("➕ Add Stop to Route (Reroute via Station)", width="stretch", key="rs_reroute_btn"):
                    dest_geo = st.session_state.get("map_dest")
                    if dest_geo:
                        try:
                            new_routes = osm_compute_route(
                                origin_coords,
                                (dest_geo["lat"], dest_geo["lng"]),
                                waypoints=[(sel_st["lat"], sel_st["lng"])],
                            )
                            st.session_state["map_routes"] = new_routes
                            st.session_state["map_waypoint"] = sel_st
                            refreshed = find_stations_along_route(
                                new_routes[0]["coordinates"],
                                corridor_km=corridor_km,
                                sample_interval_km=sample_km,
                                include_outside_corridor=include_outside,
                            )
                            st.session_state["map_route_stations"] = refreshed
                            st.success(f"Rerouted via **{sel_st['name']}**! New distance: **{new_routes[0]['distance_km']} km** ({new_routes[0]['duration_text']}).")
                            st.rerun()
                        except MapServiceError as exc:
                            st.error(f"Could not reroute through selected station: {exc}")

    # TAB 2: TRIP COST, RANGE & BATTERY ESTIMATOR
    with tabs[1]:
        st.markdown("#### ⚡ Trip Cost, Battery Range & Savings Estimator")
        routes_existing = st.session_state.get("map_routes", [])
        sel_r_idx = int(st.session_state.get("map_selected_route_idx", 0))
        default_km = 8.5
        has_valid_route_km = False
        if routes_existing:
            safe_idx = max(0, min(sel_r_idx, len(routes_existing) - 1))
            try:
                raw_km = float(routes_existing[safe_idx].get("distance_km", 0.0))
                if raw_km == raw_km and raw_km > 0:  # valid finite positive number
                    default_km = max(0.5, round(raw_km, 2))
                    has_valid_route_km = True
            except (TypeError, ValueError):
                has_valid_route_km = False

        if has_valid_route_km:
            st.success(f"Using live road distance from your calculated route: **{default_km:.2f} km**.")
        else:
            st.info("Calculate a live route in **Route Station Finder** to populate actual OSRM road distance automatically.")

        # Dynamically ensure max_value always accommodates long routes (>= 1,000 km)
        # and any existing session_state value without resetting user selections.
        existing_te_km = st.session_state.get("te_km")
        try:
            existing_te_val = float(existing_te_km) if existing_te_km is not None else default_km
        except (TypeError, ValueError):
            existing_te_val = default_km
        max_trip_km = max(1000.0, round(max(default_km, existing_te_val) + 100.0, 2))

        te1, te2, te3 = st.columns(3)
        with te1:
            trip_km = st.number_input(
                "One-way Distance (km)",
                min_value=0.5,
                max_value=max_trip_km,
                value=default_km,
                step=0.5,
                key="te_km",
            )
            round_trip = st.checkbox("Round Trip", value=False, key="te_rt")
        with te2:
            trip_hrs = st.number_input("Planned Rental Duration (hrs)", min_value=0.5, max_value=48.0, value=2.0, step=0.5, key="te_hrs")
            sel_bike_est = st.selectbox(
                "Bike for Estimate",
                [f"{b['bike_id']} — {b['model']} ({format_inr(b['price_per_hour'])}/hr)" for b in bikes] or ["No bikes"],
                key="te_bike",
            )
            est_rate = float(next((b["price_per_hour"] for b in bikes if sel_bike_est.startswith(b["bike_id"])), 100.0))
        with te3:
            bat_pct = st.slider("Current Battery Charge (%)", 5, 100, 75, key="te_bat")
            bat_cap = st.number_input("Battery Capacity (kWh)", min_value=0.5, max_value=10.0, value=float(cfg["default_battery_capacity_kwh"]), step=0.1, key="te_cap")

        est = estimate_trip_cost_and_battery(
            route_distance_km=trip_km,
            rental_duration_hours=trip_hrs,
            hourly_rate=est_rate,
            battery_capacity_kwh=bat_cap,
            current_battery_pct=bat_pct,
            energy_kwh_per_km=float(cfg["default_energy_kwh_per_km"]),
            config=cfg,
            round_trip=round_trip,
        )
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("EV Rental Cost", format_inr(est["ev_rental_cost"]))
        m2.metric("Est. Petrol Cab Cost", format_inr(est["estimated_petrol_cab_cost"]))
        if est["ev_is_cheaper"]:
            m3.metric("Estimated Savings", format_inr(est["estimated_savings"]))
        else:
            m3.metric("Est. Cost Difference", f"+{format_inr(abs(est['estimated_savings']))}", delta="EV higher for this trip", delta_color="inverse")
        m4.metric("Est. CO₂ Saved", f"{est['estimated_co2_saved_kg']:.2f} kg")

        b1, b2, b3 = st.columns(3)
        b1.metric("Est. Available Range", f"{est['estimated_range_km']:.1f} km")
        b2.metric("Trip Distance", f"{est['effective_distance_km']:.1f} km")
        b3.metric("Recommended Start Charge", f"{est['recommended_start_charge_pct']:.0f}%")

        if est["trip_feasible"]:
            st.success(f"✅ **Trip Feasible** — Available energy ({est['available_energy_kwh']} kWh) covers required ({est['required_trip_energy_kwh']} kWh). *Assumptions: {est['cab_assumptions']}.*")
        else:
            st.error(f"⛔ **Insufficient Battery** — Need {est['required_trip_energy_kwh']} kWh but only {est['available_energy_kwh']} kWh available.")

    # TAB 3: EMERGENCY SHOWROOM DROP-OFF
    with tabs[2]:
        st.markdown("#### 🆘 Bike Breakdown / Emergency Drop-Off Showroom Finder")
        showrooms = [s for s in stations if s.get("emergency_dropoff")]
        if not showrooms:
            render_empty_state("No Emergency Showrooms Configured", "Add an emergency drop-off showroom in the Manage Stations tab.", "🏪")
        else:
            ec1, ec2 = st.columns(2)
            u_lat = ec1.number_input("Your Current Latitude", value=12.9500, format="%.5f", key="sos_lat")
            u_lng = ec2.number_input("Your Current Longitude", value=77.5900, format="%.5f", key="sos_lng")
            ranked = sorted([{**s, "distance_km": haversine_km(u_lat, u_lng, float(s["lat"]), float(s["lng"]))} for s in showrooms], key=lambda x: x["distance_km"])
            nearest = ranked[0]
            st.session_state["map_nearest_showroom"] = nearest
            st.success(f"🏪 **Nearest Showroom:** **{nearest['name']}** — **{nearest['distance_km']} km** away  \n📍 {nearest.get('address', '')}  \n📞 {nearest.get('phone', '')}")
            st.dataframe(pd.DataFrame(ranked)[["station_id", "name", "distance_km", "address", "phone"]], width="stretch", hide_index=True)

    # TAB 4: MANAGE STATIONS
    with tabs[3]:
        st.markdown("#### Add Rental Hub or Emergency Showroom (`data/stations.json`)")
        with st.form("add_station_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            st_id = c1.text_input("Station ID *", placeholder="e.g. STN-11")
            st_name = c1.text_input("Station / Showroom Name *")
            st_addr = c1.text_input("Address")
            st_phone = c1.text_input("Emergency Phone")
            st_type = c2.selectbox("Type", ["Rental Hub & Showroom", "Rental Hub", "Emergency Showroom"])
            st_lat = c2.number_input("Latitude *", value=12.9716, format="%.6f")
            st_lng = c2.number_input("Longitude *", value=77.5946, format="%.6f")
            st_emerg = c2.checkbox("Accepts Emergency Drop-Off", value=True)
            if st.form_submit_button("📍 Save Station", type="primary"):
                if not st_id.strip() or not st_name.strip():
                    st.error("Station ID and Name are required.")
                else:
                    stations.append({"station_id": st_id.strip(), "name": st_name.strip(), "type": st_type, "address": st_addr.strip(), "phone": st_phone.strip(), "lat": float(st_lat), "lng": float(st_lng), "emergency_dropoff": bool(st_emerg)})
                    try:
                        save_stations(stations)
                        st.success(f"Saved **{st_name.strip()}**.")
                        st.rerun()
                    except StorageError as exc:
                        st.error(str(exc))
        if stations:
            st.dataframe(pd.DataFrame(stations), width="stretch", hide_index=True)

    # TAB 5: API SETUP GUIDE
    with tabs[4]:
        st.markdown(
            """
            - **Default (Free, No Key Required):** OpenStreetMap **Nominatim** (geocoding), **Overpass API** (EV charging & petrol/diesel fuel stations along full route corridor + parking), **OSRM** (live road geometry & waypoint rerouting), and **Open-Meteo** (live weather badge).
            - **Optional Google Maps Upgrade:** Set `GOOGLE_MAPS_API_KEY` in environment or `.streamlit/secrets.toml` to enable Google Routes `TWO_WHEELER` and Google Places API.
            """
        )
