"""Interactive Two-Wheeler Routes, Live Rentals, Parking & Emergency Drop-Off Map.

Features:
- Live interactive Leaflet/OpenStreetMap map showing all configured rental hubs
  and which motorbikes/scooters from ``bikes.csv`` are currently Available.
- Nearest parking search around the selected destination (uses Google Places API
  when ``GOOGLE_MAPS_API_KEY`` is configured; displays honest setup notice otherwise).
- Emergency / Unserviceable Bike Drop-Off finder: locates the nearest authorized
  showroom/service hub using real Haversine distance from the rider's location.
- Two-Wheeler route planning using Google Routes API (``TWO_WHEELER`` mode).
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
    compute_two_wheeler_route,
    find_nearby_parking,
    geocode_address,
    get_google_maps_api_key,
    haversine_km,
    osm_compute_route,
    osm_find_nearby_charging_stations,
    osm_find_nearby_parking,
    osm_geocode_address,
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
) -> str:
    """Build an interactive Leaflet map HTML with rentals, showrooms, EV charging, parking, and routes."""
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
      background: white; padding: 8px 10px; border-radius: 8px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.15); font-family: sans-serif; font-size: 11px; line-height: 1.6;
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

    // All Rental Hubs & Emergency Showrooms
    (payload.stations || []).forEach((s) => {{
      if (s.lat == null || s.lng == null) return;
      const pt = [s.lat, s.lng];
      const isEmergency = Boolean(s.emergency_dropoff);
      const color = isEmergency ? '#15803D' : '#2563EB';
      const bikesList = (payload.avail_preview || []).join('<br/>');
      const popup = '<b>' + s.name + '</b>'
        + '<br/><i>' + (s.type || 'Rental Hub') + '</i>'
        + '<br/>' + (s.address || '')
        + (s.phone ? '<br/>📞 ' + s.phone : '')
        + '<br/><b>Fleet Available:</b> ' + payload.avail_count + ' bike(s)'
        + (bikesList ? '<br/><small>' + bikesList + '</small>' : '')
        + (isEmergency ? '<br/><span style="color:#15803D;font-weight:bold;">✔ Emergency Drop-Off Showroom</span>' : '');
      L.circleMarker(pt, {{ radius: 9, color: '#ffffff', weight: 2, fillColor: color, fillOpacity: 0.92 }})
        .addTo(map).bindPopup(popup);
      bounds.push(pt);
    }});

    // Nearest emergency showroom highlight
    if (payload.nearest_showroom && payload.nearest_showroom.lat != null) {{
      const ns = [payload.nearest_showroom.lat, payload.nearest_showroom.lng];
      L.circle(ns, {{ radius: 450, color: '#DC2626', fillColor: '#FCA5A5', fillOpacity: 0.25, weight: 2 }}).addTo(map);
    }}

    // Destination marker
    if (payload.destination && payload.destination.lat != null) {{
      const d = [payload.destination.lat, payload.destination.lng];
      L.circleMarker(d, {{ radius: 10, color: '#7F1D1D', weight: 2, fillColor: '#EF4444', fillOpacity: 0.95 }})
        .addTo(map)
        .bindPopup('<b>Destination:</b> ' + (payload.destination.formatted_address || 'Selected'));
      bounds.push(d);
    }}

    // Routes
    const routeColors = ['#15803D', '#2563EB', '#D97706'];
    (payload.routes || []).forEach((r, idx) => {{
      if (r.coordinates && r.coordinates.length > 1) {{
        const poly = L.polyline(r.coordinates, {{
          color: routeColors[idx % routeColors.length],
          weight: idx === 0 ? 5 : 3.5,
          opacity: 0.9,
          dashArray: idx === 0 ? null : '6, 6'
        }}).addTo(map);
        poly.bindPopup('<b>' + r.description + '</b><br/>Mode: TWO_WHEELER<br/>' + r.distance_km + ' km • ' + r.duration_text);
      }}
    }});

    // Nearby parking markers
    (payload.parking || []).forEach((p) => {{
      const pt = [p.lat, p.lng];
      const color = p.category === 'Two-Wheeler Parking' ? '#0F766E' : '#64748B';
      L.circleMarker(pt, {{ radius: 7, color: '#ffffff', weight: 1.5, fillColor: color, fillOpacity: 0.9 }})
        .addTo(map)
        .bindPopup('<b>' + p.name + '</b><br/>Type: ' + p.category + '<br/>' + p.address + '<br/>Distance: ' + p.distance_km + ' km<br/><i>' + p.availability_note + '</i>');
      bounds.push(pt);
    }});

    // Nearby EV Charging stations
    (payload.charging || []).forEach((c) => {{
      const pt = [c.lat, c.lng];
      L.circleMarker(pt, {{ radius: 8, color: '#78350F', weight: 2, fillColor: '#FACC15', fillOpacity: 0.95 }})
        .addTo(map)
        .bindPopup('<b>⚡ ' + c.name + '</b><br/>Operator: ' + c.operator + '<br/>' + c.address + '<br/>Distance: ' + c.distance_km + ' km<br/>Hours: ' + c.opening_hours);
      bounds.push(pt);
    }});

    // Legend
    const legend = L.control({{ position: 'bottomright' }});
    legend.onAdd = function() {{
      const div = L.DomUtil.create('div', 'legend');
      div.innerHTML =
        '<div><span class="dot" style="background:#15803D;"></span>Hub & Emergency Showroom</div>' +
        '<div><span class="dot" style="background:#2563EB;"></span>Rental Hub</div>' +
        '<div><span class="dot" style="background:#FACC15;border:1px solid #78350F;"></span>EV Charging Station</div>' +
        '<div><span class="dot" style="background:#EF4444;"></span>Destination / Nearest SOS</div>' +
        '<div><span class="dot" style="background:#0F766E;"></span>Two-Wheeler Parking</div>' +
        '<div><span class="dot" style="background:#64748B;"></span>General Parking</div>';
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
    """Render the interactive Two-Wheeler Routes, Parking & Emergency Showroom Map."""
    bikes: list[dict[str, Any]] = state.get("bikes", [])
    stations: list[dict[str, Any]] = state.setdefault("stations", [])
    api_key = get_google_maps_api_key()

    available_bikes = [b for b in bikes if str(b.get("status", "")).strip() == "Available"]
    avail_preview = [f"• {b['bike_id']} {b['model']} ({format_inr(b['price_per_hour'])}/hr)" for b in available_bikes[:5]]

    render_page_header(
        "Two-Wheeler Routes, Parking & Emergency Map",
        f"Live interactive map of rental hubs, available motorbikes/scooters, nearby parking, and emergency drop-off showrooms ({DEFAULT_MAP_CITY}).",
        icon="🗺️",
    )

    tabs = st.tabs(
        [
            "🗺️ Live Map & Nearby Rentals",
            "⚡ Trip Cost & Battery Estimator",
            "🆘 Emergency Showroom Drop-Off",
            "📍 Manage Stations & Showrooms",
            "⚙️ API Setup Guide",
        ]
    )

    # Compact live Open-Meteo weather badge above the map
    cfg = load_config()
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

    # TAB 1: LIVE MAP, AVAILABLE BIKES, ROUTES & PARKING
    with tabs[0]:
        st.success(
            "🌍 **Real-Time Map Active (OpenStreetMap + Overpass + OSRM)** — "
            "No API key required! Search destinations, live **EV charging stations**, nearby **parking**, and road **routes**."
            + (" (Google Maps `TWO_WHEELER` API key also detected!)" if api_key else "")
        )

        col_ctrl, col_map = st.columns([1.0, 1.6])
        with col_ctrl:
            with st.container(border=True):
                st.markdown(f"#### 🏍️ Available Bikes ({len(available_bikes)})")
                if not available_bikes:
                    st.warning("No bikes currently marked Available.")
                else:
                    b_df = pd.DataFrame(available_bikes)[["bike_id", "model", "category", "price_per_hour"]].copy()
                    b_df["price_per_hour"] = b_df["price_per_hour"].map(format_inr)
                    b_df.columns = ["ID", "Model", "Category", "Rate/Hr"]
                    st.dataframe(b_df, width="stretch", hide_index=True, height=170)

                st.markdown("#### 🧭 Live Route, Parking & EV Charging")
                origin_coords = DEFAULT_MAP_CENTER
                if stations:
                    st_opts = [f"{s['station_id']} — {s['name']}" for s in stations]
                    chosen = st.selectbox("Start Rental Hub", st_opts, key="map_st_sel")
                    sid = chosen.split(" — ")[0]
                    st_obj = next(s for s in stations if s["station_id"] == sid)
                    origin_coords = (float(st_obj["lat"]), float(st_obj["lng"]))

                dest_address = st.text_input("Destination address / landmark", placeholder="e.g. Indiranagar, Bengaluru", key="map_dest_addr")
                radius_m = st.slider("Search radius (meters)", 500, 5000, 2000, step=250, key="map_radius")

                b1, b2, b3 = st.columns(3)
                calc_route_btn = b1.button("🏍️ Route", type="primary", width="stretch")
                find_park_btn = b2.button("🅿️ Parking", width="stretch")
                find_ev_btn = b3.button("⚡ EV Charge", width="stretch")

            def _resolve_dest() -> dict[str, Any] | None:
                if not dest_address.strip():
                    return st.session_state.get("map_dest")
                geo = geocode_address(dest_address, api_key=api_key) if api_key else osm_geocode_address(dest_address)
                st.session_state["map_dest"] = geo
                return geo

            if calc_route_btn:
                if not dest_address.strip():
                    st.error("Enter a destination address or landmark first.")
                else:
                    try:
                        dest_geo = _resolve_dest()
                        if dest_geo:
                            routes = (
                                compute_two_wheeler_route(origin_coords, (dest_geo["lat"], dest_geo["lng"]), api_key=api_key)
                                if api_key
                                else osm_compute_route(origin_coords, (dest_geo["lat"], dest_geo["lng"]))
                            )
                            st.session_state["map_routes"] = routes
                            st.success(f"Found {len(routes)} live route(s) ({routes[0]['distance_km']} km • {routes[0]['duration_text']}).")
                    except MapServiceError as exc:
                        st.error(str(exc))

            if find_park_btn:
                try:
                    target_geo = _resolve_dest()
                    center_pt = (target_geo["lat"], target_geo["lng"]) if target_geo else origin_coords
                    results = (
                        find_nearby_parking(center_pt, radius_meters=radius_m, api_key=api_key)
                        if api_key
                        else osm_find_nearby_parking(center_pt, radius_meters=radius_m)
                    )
                    st.session_state["map_parking"] = results
                    if not results:
                        st.info("No parking locations found in that radius. Try increasing the slider.")
                    else:
                        st.success(f"Found {len(results)} live parking location(s).")
                except MapServiceError as exc:
                    st.error(str(exc))

            if find_ev_btn:
                try:
                    target_geo = _resolve_dest()
                    center_pt = (target_geo["lat"], target_geo["lng"]) if target_geo else origin_coords
                    ev_results = osm_find_nearby_charging_stations(center_pt, radius_meters=radius_m)
                    st.session_state["map_charging"] = ev_results
                    if not ev_results:
                        st.info("No EV charging stations found in that radius. Try increasing the slider.")
                    else:
                        st.success(f"Found {len(ev_results)} live EV charging station(s)!")
                except MapServiceError as exc:
                    st.error(str(exc))

        with col_map:
            html_map = _build_leaflet_html(
                center=origin_coords,
                all_stations=stations,
                available_bikes_count=len(available_bikes),
                available_bikes_preview=avail_preview,
                destination=st.session_state.get("map_dest"),
                nearest_showroom=st.session_state.get("map_nearest_showroom"),
                routes=st.session_state.get("map_routes", []),
                parking=st.session_state.get("map_parking", []),
                charging=st.session_state.get("map_charging", []),
            )
            components.html(html_map, height=520)
            st.caption("Click any green/blue hub, yellow ⚡ EV charger, or parking marker for live details.")

        if st.session_state.get("map_charging"):
            st.markdown("#### ⚡ Nearby EV Charging Stations")
            st.dataframe(
                pd.DataFrame(st.session_state["map_charging"])[["name", "operator", "distance_km", "address", "opening_hours"]],
                width="stretch",
                hide_index=True,
            )

        if st.session_state.get("map_parking"):
            st.markdown("#### 🅿️ Nearby Parking Locations")
            st.caption("Live parking availability is not provided by the selected data source. Please confirm availability with the parking operator.")
            st.dataframe(
                pd.DataFrame(st.session_state["map_parking"])[["name", "category", "distance_km", "address", "opening_hours"]],
                width="stretch",
                hide_index=True,
            )

    # TAB 2: TRIP COST, RANGE & BATTERY ESTIMATOR (uses real OSRM road distance when calculated)
    with tabs[1]:
        st.markdown("#### ⚡ Trip Cost, Battery Range & Savings Estimator")
        routes_existing = st.session_state.get("map_routes", [])
        default_km = float(routes_existing[0]["distance_km"]) if routes_existing else 8.5
        if routes_existing:
            st.success(f"Using live road distance from your calculated route: **{default_km:.2f} km**.")
        else:
            st.info("Calculate a live route in **Live Map & Nearby Rentals** to populate actual OSRM road distance automatically, or enter a distance below to estimate.")

        te1, te2, te3 = st.columns(3)
        with te1:
            trip_km = st.number_input("One-way Distance (km)", min_value=0.5, max_value=300.0, value=default_km, step=0.5, key="te_km")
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
            st.error(f"⛔ **Insufficient Battery** — Need {est['required_trip_energy_kwh']} kWh but only {est['available_energy_kwh']} kWh available. Choose a bike with higher charge or a shorter route.")

    # TAB 3: EMERGENCY / UNSERVICEABLE BIKE DROP-OFF SHOWROOM FINDER
    with tabs[2]:
        st.markdown("#### 🆘 Bike Breakdown / Emergency Drop-Off Showroom Finder")
        st.write("If your bike becomes unserviceable or you face an emergency, enter your current coordinates below to find the **nearest authorized showroom** where you can safely leave the bike.")

        showrooms = [s for s in stations if s.get("emergency_dropoff")]
        if not showrooms:
            render_empty_state("No Emergency Showrooms Configured", "Add an emergency drop-off showroom in the Manage Stations tab.", "🏪")
        else:
            ec1, ec2 = st.columns(2)
            with ec1:
                u_lat = st.number_input("Your Current Latitude", value=12.9500, format="%.5f", key="sos_lat")
            with ec2:
                u_lng = st.number_input("Your Current Longitude", value=77.5900, format="%.5f", key="sos_lng")

            ranked = []
            for s in showrooms:
                dist = haversine_km(u_lat, u_lng, float(s["lat"]), float(s["lng"]))
                ranked.append({**s, "distance_km": dist})
            ranked.sort(key=lambda x: x["distance_km"])
            nearest = ranked[0]
            st.session_state["map_nearest_showroom"] = nearest

            st.success(
                f"🏪 **Nearest Emergency Drop-Off Showroom:** **{nearest['name']}** — "
                f"**{nearest['distance_km']} km** away  \n"
                f"📍 {nearest.get('address', 'Address not listed')}  \n"
                f"📞 {nearest.get('phone', 'Contact not listed')}"
            )
            st.dataframe(
                pd.DataFrame(ranked)[["station_id", "name", "distance_km", "address", "phone"]],
                width="stretch",
                hide_index=True,
            )

    # TAB 4: MANAGE STATIONS & SHOWROOMS
    with tabs[3]:
        st.markdown("#### Add Rental Hub or Emergency Drop-Off Showroom (`data/stations.json`)")
        with st.form("add_station_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                st_id = st.text_input("Station ID *", placeholder="e.g. STN-06")
                st_name = st.text_input("Station / Showroom Name *", placeholder="e.g. Malleswaram Service Hub")
                st_addr = st.text_input("Address", placeholder="e.g. Sampige Rd, Malleswaram, Bengaluru")
                st_phone = st.text_input("Emergency Contact Phone", placeholder="e.g. +91 80 4111 2233")
            with c2:
                st_type = st.selectbox("Type", ["Rental Hub & Showroom", "Rental Hub", "Emergency Showroom"])
                st_lat = st.number_input("Latitude *", value=12.9980, format="%.6f")
                st_lng = st.number_input("Longitude *", value=77.5710, format="%.6f")
                st_emerg = st.checkbox("Accepts Emergency / Breakdown Drop-Off", value=True)
            if st.form_submit_button("📍 Save Station", type="primary"):
                if not st_id.strip() or not st_name.strip():
                    st.error("Station ID and Name are required.")
                elif any(s["station_id"].lower() == st_id.strip().lower() for s in stations):
                    st.error(f"Station ID '{st_id.strip()}' already exists.")
                else:
                    stations.append(
                        {
                            "station_id": st_id.strip(),
                            "name": st_name.strip(),
                            "type": st_type,
                            "address": st_addr.strip(),
                            "phone": st_phone.strip(),
                            "lat": float(st_lat),
                            "lng": float(st_lng),
                            "emergency_dropoff": bool(st_emerg),
                        }
                    )
                    try:
                        save_stations(stations)
                        st.success(f"Saved **{st_name.strip()}** to `data/stations.json`.")
                        st.rerun()
                    except StorageError as exc:
                        st.error(str(exc))

        if stations:
            st.dataframe(pd.DataFrame(stations), width="stretch", hide_index=True)

    # TAB 5: API SETUP GUIDE
    with tabs[4]:
        st.markdown("#### Google Maps Platform API Setup (Optional for Live Routing & Parking)")
        st.markdown(
            """
            - Enable **Routes API** (`TWO_WHEELER`), **Places API (New)**, and **Geocoding API** in Google Cloud Console.
            - Set `GOOGLE_MAPS_API_KEY` as an environment variable or in `EcoRide/.streamlit/secrets.toml`.
            - Never hardcode or commit API keys.
            """
        )
