"use strict";

const $ = (selector) => document.querySelector(selector);
const weatherCache = new Map();
const weatherRequests = new Map();
const worldCities = [
  { city: "New York", country: "US", photo: "photo-1494526585095-c41746248156" },
  { city: "Toronto", country: "CA" },
  { city: "Mexico City", country: "MX" },
  { city: "Sao Paulo", country: "BR" },
  { city: "Buenos Aires", country: "AR" },
  { city: "London", country: "GB", photo: "photo-1513635269975-59663e0ac1ad" },
  { city: "Paris", country: "FR" },
  { city: "Cairo", country: "EG" },
  { city: "Cape Town", country: "ZA" },
  { city: "Mumbai", country: "IN" },
  { city: "Dubai", country: "AE" },
  { city: "Singapore", country: "SG" },
  { city: "Tokyo", country: "JP", photo: "photo-1540959733332-eab4deabeeaf" },
  { city: "Sydney", country: "AU" }
];
let currentLocation = {
  city: document.body.dataset.defaultCity || "Vijayawada",
  country: document.body.dataset.defaultCountry || "IN"
};
let favorites = [];
let editingId = null;
let dialogReturnFocus = null;
let locationLoadRequest = 0;
let locationSearchTimer = null;
let locationSearchRequest = 0;
let locationSearchController = null;
const locationSuggestionCache = new Map();
let locationSuggestions = [];
let activeLocationSuggestion = -1;
let currentTimezoneOffset = 0;

function escapeHtml(value) {
  return String(value == null ? "" : value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[character]));
}

function iconUrl(icon) {
  return /^[0-9]{2}[dn]$/.test(String(icon || "")) ?
    `https://openweathermap.org/img/wn/${encodeURIComponent(icon)}@2x.png` : "";
}

function showToast(message, type = "success") {
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.setAttribute("role", "status");
  toast.textContent = message;
  $("#toastRegion").appendChild(toast);
  window.setTimeout(() => toast.remove(), 4200);
}

async function requestJson(url, options = {}) {
  let response;
  try {
    response = await fetch(url, {
      ...options,
      cache: "no-store",
      headers: { "Accept": "application/json", ...(options.headers || {}) }
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error("Could not reach WeatherHub. Check your connection and try again.");
  }
  let body;
  try {
    body = await response.json();
  } catch (error) {
    throw new Error("The server returned an invalid response.");
  }
  if (!response.ok) {
    throw new Error(body && typeof body.error === "string" ? body.error : `Request failed (${response.status}).`);
  }
  return body;
}

function closeLocationSuggestions() {
  window.clearTimeout(locationSearchTimer);
  locationSearchTimer = null;
  if (locationSearchController) {
    locationSearchController.abort();
    locationSearchController = null;
  }
  locationSearchRequest += 1;
  locationSuggestions = [];
  activeLocationSuggestion = -1;
  $("#locationSuggestionList").replaceChildren();
  $("#locationSuggestionStatus").hidden = true;
  $("#locationSuggestions").hidden = true;
  $("#cityInput").setAttribute("aria-expanded", "false");
  $("#cityInput").removeAttribute("aria-activedescendant");
}

function showLocationSuggestionStatus(message) {
  $("#locationSuggestionList").replaceChildren();
  $("#locationSuggestionStatus").textContent = message;
  $("#locationSuggestionStatus").hidden = false;
  $("#locationSuggestions").hidden = false;
  $("#cityInput").setAttribute("aria-expanded", "true");
}

function renderLocationSuggestions(locations) {
  const list = $("#locationSuggestionList");
  const status = $("#locationSuggestionStatus");
  list.replaceChildren();
  locationSuggestions = locations;
  activeLocationSuggestion = -1;
  $("#cityInput").removeAttribute("aria-activedescendant");

  if (!locations.length) {
    showLocationSuggestionStatus("No matching cities or villages found.");
    return;
  }

  status.hidden = true;
  locations.forEach((location, index) => {
    const option = document.createElement("button");
    option.type = "button";
    option.id = `location-option-${index}`;
    option.className = "location-option";
    option.setAttribute("role", "option");
    option.setAttribute("aria-selected", "false");
    option.dataset.locationIndex = String(index);

    const details = document.createElement("span");
    const name = document.createElement("strong");
    name.textContent = location.name;
    const region = document.createElement("small");
    region.textContent = [location.state, location.country].filter(Boolean).join(", ");
    details.append(name, region);

    const icon = document.createElement("i");
    icon.className = "bi bi-geo-alt";
    icon.setAttribute("aria-hidden", "true");
    option.append(details, icon);
    list.appendChild(option);
  });
  $("#locationSuggestions").hidden = false;
  $("#cityInput").setAttribute("aria-expanded", "true");
}

function setActiveLocationSuggestion(index) {
  if (!locationSuggestions.length) return;
  activeLocationSuggestion = (index + locationSuggestions.length) % locationSuggestions.length;
  const options = $("#locationSuggestionList").querySelectorAll('[role="option"]');
  options.forEach((option, optionIndex) => {
    const selected = optionIndex === activeLocationSuggestion;
    option.setAttribute("aria-selected", String(selected));
    if (selected) {
      $("#cityInput").setAttribute("aria-activedescendant", option.id);
      option.scrollIntoView({ block: "nearest" });
    }
  });
}

async function fetchLocationSuggestions(query, country, requestId) {
  const params = new URLSearchParams({ q: query, country });
  const controller = new AbortController();
  locationSearchController = controller;
  try {
    const data = await requestJson(`/api/weather/locations?${params}`, { signal: controller.signal });
    if (requestId !== locationSearchRequest) return;
    if (!Array.isArray(data.locations)) throw new Error("The locations response was not a list.");
    locationSuggestionCache.set(`${country.toLowerCase()}|${query.toLowerCase()}`, {
      at: Date.now(),
      locations: data.locations
    });
    if (locationSuggestionCache.size > 50) {
      locationSuggestionCache.delete(locationSuggestionCache.keys().next().value);
    }
    renderLocationSuggestions(data.locations);
  } catch (error) {
    if (requestId === locationSearchRequest && error.name !== "AbortError") {
      showLocationSuggestionStatus(error.message);
    }
  } finally {
    if (locationSearchController === controller) locationSearchController = null;
  }
}

function queueLocationSuggestions() {
  closeLocationSuggestions();
  const query = $("#cityInput").value.trim();
  const country = $("#countryInput").value.trim().toUpperCase();
  if (query.length < 2) return;

  const requestId = locationSearchRequest;
  const cacheKey = `${country.toLowerCase()}|${query.toLowerCase()}`;
  const cached = locationSuggestionCache.get(cacheKey);
  if (cached && Date.now() - cached.at < 5 * 60 * 1000) {
    renderLocationSuggestions(cached.locations);
    return;
  }
  if (cached) locationSuggestionCache.delete(cacheKey);
  showLocationSuggestionStatus("Searching locations…");
  locationSearchTimer = window.setTimeout(
    () => fetchLocationSuggestions(query, country, requestId),
    100
  );
}

function selectLocationSuggestion(index) {
  const location = locationSuggestions[index];
  if (!location) return;
  closeLocationSuggestions();
  $("#countryInput").value = location.country;
  loadLocation(location.name, location.country, {
    lat: location.lat,
    lon: location.lon
  });
}

function weatherParams(location) {
  const params = new URLSearchParams({
    city: location.city,
    country: location.country
  });
  if (Number.isFinite(location.lat) && Number.isFinite(location.lon)) {
    params.set("lat", String(location.lat));
    params.set("lon", String(location.lon));
  }
  return params;
}

function weatherCacheKey(city, country, location = null) {
  const key = `${city.toLowerCase()}|${country.toLowerCase()}`;
  return location && Number.isFinite(location.lat) && Number.isFinite(location.lon) ?
    `${key}|${location.lat},${location.lon}` : key;
}

function countryName(code) {
  if (!code) return "Weather worldwide";
  try {
    const names = new Intl.DisplayNames(["en"], { type: "region" });
    return names.of(code.toUpperCase()) || code.toUpperCase();
  } catch (error) {
    return code.toUpperCase();
  }
}

function formatWeatherDate(timestamp, timezone) {
  if (!timestamp) return new Date().toLocaleString(undefined, { dateStyle: "full", timeStyle: "short" });
  const localDate = new Date((timestamp + (timezone || 0)) * 1000);
  return new Intl.DateTimeFormat(undefined, {
    weekday: "long", day: "numeric", month: "long", hour: "numeric", minute: "2-digit", timeZone: "UTC"
  }).format(localDate);
}

function updateClock() {
  const now = new Date((Date.now() / 1000 + currentTimezoneOffset) * 1000);
  $("#todayDate").textContent = new Intl.DateTimeFormat(undefined, {
    weekday: "long", day: "numeric", month: "short", year: "numeric", timeZone: "UTC"
  }).format(now);
  $("#todayTime").textContent = new Intl.DateTimeFormat(undefined, {
    hour: "numeric", minute: "2-digit"
    , timeZone: "UTC"
  }).format(now);
}

function renderCurrentWeather(data) {
  const timezoneOffset = Number.isFinite(Number(data.timezone)) ? Number(data.timezone) : 0;
  currentTimezoneOffset = timezoneOffset;
  $("#heroCity").innerHTML = `${escapeHtml(data.city)}, <span>${escapeHtml(data.country)}</span>`;
  $("#heroLocation").textContent = countryName(data.country);
  $("#weatherDate").textContent = formatWeatherDate(data.datetime, data.timezone);
  $("#temperature").textContent = Number(data.temp).toFixed(1);
  $("#description").textContent = data.description;
  $("#heroFeels").textContent = Number(data.feels_like).toFixed(1);
  $("#statFeels").textContent = `${Number(data.feels_like).toFixed(1)}°C`;
  $("#statHumidity").textContent = `${data.humidity}%`;
  $("#statWind").textContent = `${Number(data.wind_speed).toFixed(1)} m/s`;
  $("#statPressure").textContent = `${data.pressure} hPa`;
  $("#statVisibility").textContent = data.visibility == null ? "— km" : `${(Number(data.visibility) / 1000).toFixed(0)} km`;
  const image = $("#heroIcon");
  const imageSource = iconUrl(data.icon);
  if (imageSource) image.src = imageSource;
  else image.removeAttribute("src");
  image.alt = data.description;
  image.hidden = !imageSource;
  $("#weatherError").hidden = true;
}

function renderForecast(data) {
  const list = Array.isArray(data.forecast) ? data.forecast : [];
  if (!list.length) {
    $("#forecastList").innerHTML = '<div class="empty-state">No forecast information is available for this location.</div>';
    return;
  }
  $("#forecastList").innerHTML = list.map((day, index) => {
    const date = new Date(`${day.date}T12:00:00Z`);
    const icon = iconUrl(day.icon);
    const dayName = new Intl.DateTimeFormat(undefined, { weekday: "short", timeZone: "UTC" }).format(date);
    const dayDate = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", timeZone: "UTC" }).format(date);
    const probability = Number(day.pop);
    const pop = Number.isFinite(probability) ?
      `<p class="forecast-pop"><i class="bi bi-droplet-fill"></i> Rain chance at ${escapeHtml(day.pop_time || "forecast time")}: ${Math.round(probability * 100)}%</p>` : "";
    return `<article class="forecast-card${index === 0 ? " today" : ""}">
      <h3>${escapeHtml(dayName)}</h3><time>${escapeHtml(dayDate)}</time>
      ${icon ? `<img src="${icon}" alt="${escapeHtml(day.description)}" loading="lazy">` : ""}
      <div class="forecast-temperatures"><span class="high">${Number(day.temp_max).toFixed(0)}°</span><span class="low">/ ${Number(day.temp_min).toFixed(0)}°</span></div>
      <p class="forecast-description">${escapeHtml(day.description)}</p>${pop}
    </article>`;
  }).join("");
}

async function getCurrentWeather(city, country, location = null) {
  const key = weatherCacheKey(city, country, location);
  const cached = weatherCache.get(key);
  if (cached && Date.now() - cached.at < 5 * 60 * 1000) return cached.data;
  if (weatherRequests.has(key)) return weatherRequests.get(key);
  const params = weatherParams({ city, country, ...(location || {}) });
  const pending = requestJson(`/api/weather/current?${params}`).then((data) => {
    weatherCache.set(key, { data, at: Date.now() });
    return data;
  }).finally(() => weatherRequests.delete(key));
  weatherRequests.set(key, pending);
  return pending;
}

async function loadLocation(city, country, coordinates = null) {
  const next = { city: city.trim(), country: country.trim().toUpperCase() };
  if (coordinates) {
    next.lat = coordinates.lat;
    next.lon = coordinates.lon;
  }
  if (!next.city) {
    showToast("Enter a city name to search.", "error");
    return;
  }
  const requestId = ++locationLoadRequest;
  closeLocationSuggestions();
  currentLocation = next;
  $("#cityInput").value = next.city;
  $("#countryInput").value = next.country;
  $("#weatherError").hidden = true;
  $("#forecastError").hidden = true;
  $("#forecastList").innerHTML = '<div class="loading-state"><span class="spinner"></span> Loading forecast…</div>';
  try {
    const [current, forecast] = await Promise.all([
      getCurrentWeather(next.city, next.country, next),
      requestJson(`/api/weather/forecast?${weatherParams(next)}`)
    ]);
    if (requestId !== locationLoadRequest) return;
    renderCurrentWeather(current);
    renderForecast(forecast);
    loadFavoriteWeather();
  } catch (error) {
    if (requestId !== locationLoadRequest) return;
    $("#weatherError").textContent = error.message;
    $("#weatherError").hidden = false;
    $("#forecastError").textContent = error.message;
    $("#forecastError").hidden = false;
    $("#forecastList").innerHTML = '<div class="empty-state">Forecast is unavailable right now.</div>';
    showToast(error.message, "error");
  }
}

function renderFavorites() {
  const container = $("#favoriteList");
  if (!favorites.length) {
    container.innerHTML = '<div class="empty-state"><i class="bi bi-heart"></i><br>No favourite cities yet.<br>Add a city to keep its weather close.</div>';
    return;
  }
  container.innerHTML = favorites.map((favorite) => {
    const weather = weatherCache.get(`${favorite.city.toLowerCase()}|${favorite.country.toLowerCase()}`)?.data;
    const icon = weather ? iconUrl(weather.icon) : "";
    const label = favorite.nickname || favorite.city;
    return `<article class="favorite-row" data-favorite-id="${Number(favorite.id)}">
      ${icon ? `<img class="favorite-weather-icon" src="${icon}" alt="" loading="lazy">` : '<i class="bi bi-cloud-sun favorite-weather-icon" aria-hidden="true"></i>'}
      <button class="favorite-place favorite-select" type="button" data-city="${escapeHtml(favorite.city)}" data-country="${escapeHtml(favorite.country)}" aria-label="Show weather for ${escapeHtml(label)}">
        <strong>${escapeHtml(label)}</strong><small>${escapeHtml(favorite.country)}</small>
      </button>
      <div class="favorite-metrics"><strong>${weather ? `${Number(weather.temp).toFixed(1)}°C` : "—"}</strong><small>${weather ? escapeHtml(weather.description) : "Weather"}</small></div>
      <div class="favorite-actions">
        <button class="mini-button edit-favorite" type="button" aria-label="Edit ${escapeHtml(label)}" title="Edit"><i class="bi bi-pencil-fill"></i></button>
        <button class="mini-button delete delete-favorite" type="button" aria-label="Delete ${escapeHtml(label)}" title="Delete"><i class="bi bi-trash-fill"></i></button>
      </div>
      ${favorite.nickname ? `<small class="favorite-summary">${escapeHtml(favorite.city)}</small>` : ""}
    </article>`;
  }).join("");
}

async function loadFavoriteWeather() {
  const locations = [...favorites];
  await Promise.all(locations.map(async (favorite) => {
    try {
      await getCurrentWeather(favorite.city, favorite.country);
    } catch (error) {
      // Keep the saved location visible when an individual weather lookup fails.
    }
  }));
  renderFavorites();
}

async function loadFavorites() {
  try {
    favorites = await requestJson("/api/favorites");
    if (!Array.isArray(favorites)) throw new Error("The favourites response was not a list.");
    renderFavorites();
    loadFavoriteWeather();
  } catch (error) {
    $("#favoriteList").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}<br>Favourites cannot be loaded right now.</div>`;
  }
}

function renderWorldRow(city, weather) {
  const icon = iconUrl(weather.icon);
  const photoUrl = city.photo ?
    `https://images.unsplash.com/${city.photo}?auto=format&fit=crop&w=120&h=120&q=75` :
    "/static/images/hero-city.jpg";
  return `<button type="button" class="world-row" data-city="${escapeHtml(city.city)}" data-country="${escapeHtml(city.country)}">
    <img class="world-photo" src="${photoUrl}" alt="" loading="lazy">
    <span class="world-city"><strong>${escapeHtml(city.city)}, ${escapeHtml(city.country)}</strong><small>${escapeHtml(weather.description)}</small></span>
    ${icon ? `<img class="world-weather-icon" src="${icon}" alt="" loading="lazy">` : ""}
    <span class="world-temp"><strong>${Number(weather.temp).toFixed(1)}°C</strong></span>
  </button>`;
}

function renderWorldError(city, error) {
  return `<div class="world-row world-row-unavailable" role="status">
    <img class="world-photo" src="/static/images/hero-city.jpg" alt="" loading="lazy">
    <span class="world-city"><strong>${escapeHtml(city.city)}, ${escapeHtml(city.country)}</strong><small>${escapeHtml(error.message)}</small></span>
    <span class="world-temp"><strong>—</strong></span>
  </div>`;
}

async function loadWorldWeather() {
  const container = $("#worldList");
  const results = await Promise.all(worldCities.map(async (city) => {
    try {
      return { city, weather: await getCurrentWeather(city.city, city.country) };
    } catch (error) {
      return { city, error };
    }
  }));
  container.innerHTML = results.map(({ city, weather, error }) => (
    error ? renderWorldError(city, error) : renderWorldRow(city, weather)
  )).join("");
}

function openFavoriteDialog(favorite = null) {
  editingId = favorite ? favorite.id : null;
  dialogReturnFocus = document.activeElement;
  $("#dialogTitle").textContent = favorite ? "Edit favourite city" : "Add favourite city";
  $("#favoriteCity").value = favorite ? favorite.city : "";
  $("#favoriteCountry").value = favorite ? favorite.country : "";
  $("#favoriteNickname").value = favorite ? (favorite.nickname || "") : "";
  $("#formError").hidden = true;
  $("#favoriteDialog").showModal();
  $("#favoriteCity").focus();
}

function closeFavoriteDialog() {
  $("#favoriteDialog").close();
  if (dialogReturnFocus && typeof dialogReturnFocus.focus === "function") dialogReturnFocus.focus();
}

async function submitFavorite(event) {
  event.preventDefault();
  const button = $("#saveFavorite");
  button.disabled = true;
  $("#formError").hidden = true;
  const payload = {
    city: $("#favoriteCity").value.trim(),
    country: $("#favoriteCountry").value.trim().toUpperCase(),
    nickname: $("#favoriteNickname").value.trim() || null
  };
  try {
    await requestJson(editingId ? `/api/favorites/${editingId}` : "/api/favorites", {
      method: editingId ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    closeFavoriteDialog();
    $("#favoriteForm").reset();
    showToast(editingId ? "Favourite city updated." : "City added to your favourites.");
    await loadFavorites();
  } catch (error) {
    $("#formError").textContent = error.message;
    $("#formError").hidden = false;
  } finally {
    button.disabled = false;
  }
}

function setTheme(theme) {
  const light = theme === "light";
  document.body.classList.toggle("light-theme", light);
  $("#themeToggle").innerHTML = `<i class="bi ${light ? "bi-moon-fill" : "bi-sun-fill"}"></i>`;
  $("#themeToggle").setAttribute("aria-label", light ? "Switch to dark mode" : "Switch to light mode");
  try {
    localStorage.setItem("weatherhub-theme", light ? "light" : "dark");
  } catch (error) {
    // Theme still works for this page when browser storage is disabled.
  }
}

const navigationViews = new Set(["home", "current", "forecast", "favorites", "about"]);

function showView(view, addHistory = true) {
  const activeView = navigationViews.has(view) ? view : "home";
  $(".workspace").dataset.view = activeView;
  document.querySelectorAll(".side-nav .nav-link").forEach((link) => {
    const isActive = link.hash === `#${activeView}`;
    link.classList.toggle("active", isActive);
    if (isActive) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  $("#sidebar").classList.remove("open");
  if (addHistory && window.location.hash !== `#${activeView}`) {
    window.history.pushState({ view: activeView }, "", `#${activeView}`);
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function attachEvents() {
  const cityInput = $("#cityInput");
  cityInput.addEventListener("input", queueLocationSuggestions);
  $("#countryInput").addEventListener("input", queueLocationSuggestions);
  cityInput.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" && locationSuggestions.length) {
      event.preventDefault();
      setActiveLocationSuggestion(activeLocationSuggestion + 1);
    } else if (event.key === "ArrowUp" && locationSuggestions.length) {
      event.preventDefault();
      setActiveLocationSuggestion(
        activeLocationSuggestion < 0 ? locationSuggestions.length - 1 : activeLocationSuggestion - 1
      );
    } else if (event.key === "Enter" && activeLocationSuggestion >= 0) {
      event.preventDefault();
      selectLocationSuggestion(activeLocationSuggestion);
    } else if (event.key === "Escape" && !$("#locationSuggestions").hidden) {
      event.preventDefault();
      closeLocationSuggestions();
    }
  });
  $("#locationSuggestionList").addEventListener("click", (event) => {
    const option = event.target.closest("[data-location-index]");
    if (option) selectLocationSuggestion(Number(option.dataset.locationIndex));
  });
  $("#searchArea").addEventListener("focusout", (event) => {
    if (!$("#searchArea").contains(event.relatedTarget)) closeLocationSuggestions();
  });
  document.addEventListener("pointerdown", (event) => {
    if (!event.target.closest("#searchArea")) closeLocationSuggestions();
  });
  $("#searchForm").addEventListener("submit", (event) => {
    event.preventDefault();
    closeLocationSuggestions();
    loadLocation($("#cityInput").value, $("#countryInput").value);
  });
  $("#addFavorite").addEventListener("click", () => openFavoriteDialog());
  $("#favoriteForm").addEventListener("submit", submitFavorite);
  $("#cancelDialog").addEventListener("click", closeFavoriteDialog);
  $("#closeDialog").addEventListener("click", closeFavoriteDialog);
  $("#favoriteDialog").addEventListener("click", (event) => {
    if (event.target === $("#favoriteDialog")) closeFavoriteDialog();
  });
  $("#themeToggle").addEventListener("click", () => {
    setTheme(document.body.classList.contains("light-theme") ? "dark" : "light");
  });
  $("#menuToggle").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
  $("#sidebar").addEventListener("click", (event) => {
    if (event.target.closest(".nav-link")) $("#sidebar").classList.remove("open");
  });
  document.querySelectorAll(".side-nav .nav-link").forEach((link) => {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      showView(link.hash.slice(1));
    });
  });
  window.addEventListener("popstate", () => showView(window.location.hash.slice(1), false));
  $("#favoriteList").addEventListener("click", async (event) => {
    const row = event.target.closest(".favorite-row");
    if (!row) return;
    const id = Number(row.dataset.favoriteId);
    const favorite = favorites.find((item) => Number(item.id) === id);
    if (event.target.closest(".favorite-select")) {
      loadLocation(event.target.closest(".favorite-select").dataset.city, event.target.closest(".favorite-select").dataset.country);
    } else if (event.target.closest(".edit-favorite") && favorite) {
      openFavoriteDialog(favorite);
    } else if (event.target.closest(".delete-favorite") && favorite) {
      if (!window.confirm(`Remove ${favorite.city}, ${favorite.country} from favourites?`)) return;
      try {
        await requestJson(`/api/favorites/${id}`, { method: "DELETE" });
        showToast("Favourite city deleted.");
        await loadFavorites();
      } catch (error) {
        showToast(error.message, "error");
      }
    }
  });
  $("#worldList").addEventListener("click", (event) => {
    const button = event.target.closest(".world-row");
    if (button) loadLocation(button.dataset.city, button.dataset.country);
  });
}

function init() {
  attachEvents();
  showView(window.location.hash.slice(1), false);
  updateClock();
  window.setInterval(updateClock, 1000);
  try {
    setTheme(localStorage.getItem("weatherhub-theme") || "dark");
  } catch (error) {
    setTheme("dark");
  }
  loadFavorites();
  loadLocation(currentLocation.city, currentLocation.country);
  loadWorldWeather();
}

init();
