const MOCK_MODE = new URLSearchParams(window.location.search).get("mock") === "1";

const HOSTNAME = window.location.hostname;

const IS_LOCAL_NETWORK =
  HOSTNAME === "localhost" ||
  HOSTNAME === "127.0.0.1" ||
  HOSTNAME.startsWith("192.168.") ||
  HOSTNAME.startsWith("10.") ||
  HOSTNAME.startsWith("172.");

const BACKEND_BASE_URL = IS_LOCAL_NETWORK
  ? `http://${HOSTNAME}:8000`
  : "";

const API_URL = MOCK_MODE
  ? `${BACKEND_BASE_URL}/api/aircraft/n51zw?mock=true`
  : `${BACKEND_BASE_URL}/api/aircraft/n51zw`;

const POLL_INTERVAL_MS = MOCK_MODE ? 5000 : 30000;

console.log("N51ZW MOCK_MODE:", MOCK_MODE);
console.log("N51ZW API_URL:", API_URL);
console.log("N51ZW POLL_INTERVAL_MS:", POLL_INTERVAL_MS);

const mockBanner = document.getElementById("mockBanner");

if (mockBanner && MOCK_MODE) {
  mockBanner.classList.remove("hidden");
}

let lastStatus = null;
let map = null;
let marker = null;
let flightPath = null;

const eventLog = [];
const pathPoints = [];

const els = {
  statusBadge: document.getElementById("statusBadge"),
  message: document.getElementById("message"),
  source: document.getElementById("source"),
  time: document.getElementById("time"),

  aircraft: document.getElementById("aircraft"),
  aircraftStatus: document.getElementById("aircraftStatus"),
  icao24: document.getElementById("icao24"),
  callsign: document.getElementById("callsign"),
  country: document.getElementById("country"),

  altitude: document.getElementById("altitude"),
  speed: document.getElementById("speed"),
  heading: document.getElementById("heading"),
  verticalRate: document.getElementById("verticalRate"),

  latitude: document.getElementById("latitude"),
  longitude: document.getElementById("longitude"),

  eventLog: document.getElementById("eventLog"),
  map: document.getElementById("map"),
  mapWaiting: document.getElementById("mapWaiting"),
};

function formatTime(value) {
  if (!value) return "-";

  try {
    return new Date(value).toLocaleString("de-DE");
  } catch {
    return value;
  }
}

function valueOrDash(value, suffix = "") {
  if (value === null || value === undefined || value === "") {
    return "-";
  }

  return `${value}${suffix}`;
}

function statusLabel(status) {
  if (status === "no_data") return "STANDBY";
  if (status === "on_ground") return "ON GROUND";
  if (status === "airborne") return "AIRBORNE";
  if (status === "error") return "ERROR";
  return (status || "UNKNOWN").toUpperCase();
}

function detectEventType(previousStatus, currentStatus) {
  if (!previousStatus) {
    return statusLabel(currentStatus);
  }

  if (previousStatus !== "airborne" && currentStatus === "airborne") {
    return "🛫 TAKEOFF";
  }

  if (previousStatus === "airborne" && currentStatus === "on_ground") {
    return "🛬 LANDING";
  }

  if (previousStatus !== currentStatus) {
    return statusLabel(currentStatus);
  }

  return null;
}

function hasValidPosition(data) {
  return typeof data.latitude === "number" && typeof data.longitude === "number";
}

function setStatus(status) {
  const clean = status || "unknown";

  els.statusBadge.className = `status-badge ${clean}`;
  els.statusBadge.textContent = statusLabel(clean);

  document.body.dataset.status = clean;
}

function addEvent(label, message) {
  const time = new Date().toLocaleTimeString("de-DE");

  eventLog.unshift(`[${time}] ${label} - ${message}`);

  if (eventLog.length > 30) {
    eventLog.pop();
  }

  els.eventLog.innerHTML = eventLog
    .map(item => `<li>${item}</li>`)
    .join("");
}

function initMap(lat, lon) {
  els.mapWaiting.classList.add("hidden");
  els.map.classList.remove("hidden");

  if (!map) {
    map = L.map("map").setView([lat, lon], 8);

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap"
    }).addTo(map);

    flightPath = L.polyline([], {
      weight: 3
    }).addTo(map);

    setTimeout(() => {
      map.invalidateSize();
    }, 200);
  }
}

function updateMap(data) {
  if (!hasValidPosition(data)) {
    els.map.classList.add("hidden");
    els.mapWaiting.classList.remove("hidden");
    els.mapWaiting.textContent = "Karte wartet auf echte Live-Koordinaten";
    return;
  }

  const lat = data.latitude;
  const lon = data.longitude;

  initMap(lat, lon);

  const popup = `
    <strong>N51ZW / P-51D Mustang</strong><br>
    Status: ${statusLabel(data.status)}<br>
    Quelle: ${data.source}<br>
    Höhe: ${valueOrDash(data.baro_altitude_ft, " ft")}<br>
    Speed: ${valueOrDash(data.speed_knots, " kt")}<br>
    Heading: ${valueOrDash(data.heading, "°")}
  `;

  if (!marker) {
    marker = L.marker([lat, lon]).addTo(map);
  } else {
    marker.setLatLng([lat, lon]);
  }

  marker.bindPopup(popup);

  if (data.status === "airborne") {
    pathPoints.push([lat, lon]);
  }

  if (pathPoints.length > 100) {
    pathPoints.shift();
  }

  if (flightPath) {
    flightPath.setLatLngs(pathPoints);
  }

  map.setView([lat, lon], map.getZoom() || 8);
}

async function loadAircraft() {
  try {
    const response = await fetch(API_URL);
    const data = await response.json();

    console.log("N51ZW DATA:", data);

    const status = data.status || "unknown";
    const message = data.message || "Live-Daten empfangen";

    setStatus(status);

    els.message.textContent = message;
    els.source.textContent = valueOrDash(data.source);
    els.time.textContent = formatTime(data.time_utc);

    els.aircraft.textContent = valueOrDash(data.aircraft);
    els.icao24.textContent = valueOrDash(data.icao24);
    els.callsign.textContent = valueOrDash(data.callsign);
    els.country.textContent = valueOrDash(data.origin_country);

    if (els.aircraftStatus) {
      els.aircraftStatus.textContent = statusLabel(status);
    }

    els.altitude.textContent = valueOrDash(data.baro_altitude_ft, " ft");

    if (data.speed_knots !== null && data.speed_knots !== undefined) {
      els.speed.textContent = `${data.speed_knots} kt / ${data.speed_kmh} km/h`;
    } else {
      els.speed.textContent = "-";
    }

    els.heading.textContent = valueOrDash(data.heading, "°");
    els.verticalRate.textContent = valueOrDash(data.vertical_rate, " m/s");

    els.latitude.textContent = valueOrDash(data.latitude);
    els.longitude.textContent = valueOrDash(data.longitude);

    updateMap(data);

    const eventType = detectEventType(lastStatus, status);

    if (eventType) {
      addEvent(eventType, message);
    }

    lastStatus = status;

  } catch (error) {
    console.error("N51ZW ERROR:", error);

    setStatus("error");

    els.message.textContent = "Backend nicht erreichbar oder Frontend-Fehler";
    els.source.textContent = "local";
    els.time.textContent = new Date().toLocaleString("de-DE");

    if (els.aircraftStatus) {
      els.aircraftStatus.textContent = "ERROR";
    }

    els.map.classList.add("hidden");
    els.mapWaiting.classList.remove("hidden");
    els.mapWaiting.textContent = "Backend nicht erreichbar";

    const eventType = detectEventType(lastStatus, "error");

    if (eventType) {
      addEvent(eventType, "Backend nicht erreichbar");
    }

    lastStatus = "error";
  }
}

loadAircraft();
setInterval(loadAircraft, POLL_INTERVAL_MS);


