[![hacs_badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://hacs.xyz)
[![GitHub release](https://img.shields.io/github/v/release/bairnhard/fishing_assistant)](https://github.com/bairnhard/fishing_assistant/releases)

# Fishing Assistant for Home Assistant

A custom integration for [Home Assistant](https://www.home-assistant.io) that rates each day for fishing at your lakes, rivers, ponds and reservoirs, using weather and solunar theory.

## Features

- One score from 0 to 10 per location and species
- Seven-day forecast with the best three-hour window of each day
- Several locations, 33 species
- English and German

## Installation

In HACS, search for **Fishing Assistant**, download it and restart Home Assistant. Home Assistant 2025.8 or newer is required.

Without HACS, copy `custom_components/fishing_assistant` into your configuration's `custom_components` folder and restart.

## Configuration

Go to **Settings → Devices & services → Add integration → Fishing Assistant**, then enter a name, pick the spot on the map, and choose the species and the type of water.

Use **Configure** on the integration to change species or water type later.

## Sensors

| Attribute | Meaning |
|---|---|
| `forecast` | Score and best window for each of the next seven days |
| `next_top_window` | The next best window, today or tomorrow |
| `window_active` | `true` while that window is running |

```yaml
state: 7
next_top_window: "Today: 17:00 – 20:00"
window_active: false
forecast:
  "2026-12-23":
    score: 7
    best_window: "17:00 – 20:00"
```

| Score | Meaning |
|---|---|
| 0 | Stay home and tie flies |
| 3 | Go if you're bored |
| 6 | Good conditions, worth a shot |
| 8 | Great, pack the rods |
| 10 | Call in sick |

## How the score works

Each hour is rated on air temperature (a proxy for water temperature), cloud cover, wind, precipitation, the pressure change over three hours, twilight, solunar periods (moon transit, underfoot, rise and set) and new moon. The water type changes the weighting. The day's score is the average of its hours.

It is a rule of thumb, not a guarantee.

## Data and privacy

Weather comes from [Open-Meteo](https://open-meteo.com), which receives the coordinates of your fishing spot. Forecasts are fetched every six hours. Sun and moon times are calculated locally with [PyEphem](https://rhodesmill.org/pyephem/).

## Contributing

Issues and pull requests are welcome. Run the tests with:

```bash
pip install pytest-homeassistant-custom-component "ephem==4.1.6"
pytest
```

## License

[MIT](LICENSE)
