# Weather-aware truck routing

Helps a truck driver choose the safest of three routes, given the weather they
will meet along each one, their load weight and the travel time.

Enter an origin, destination, departure time and load. The app:

1. finds three route options;
2. places a checkpoint every 10, 25 or 50 miles and works out when the truck gets there;
3. reads the forecast for that place **at that time** and rates it;
4. recommends a route and says what decided it;
5. maps the routes, checkpoints and arrival times over a forecast heatmap with a 0–48 hour slider.

**Stack:** Django, React and TypeScript, Google Maps (map, routes, places),
Open-Meteo (weather), deck.gl (map layers).

## Run it

You need Python 3.14 and Node 26. No Google key is needed for development: with
`MAPS_PROVIDER=open`, routes come from OSRM's public demo server, and Google
shows its map with a "development purposes only" watermark.

```sh
cp .env.example .env          # set DJANGO_DEBUG=true and MAPS_PROVIDER=open

python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt
python backend/manage.py runserver

cd frontend                   # in a second terminal
npm install
npm run dev                   # http://localhost:5173
```

**With Google Maps**, create a Google Cloud project with billing enabled and two
API keys, then set `MAPS_PROVIDER=google` and both keys in `.env`:

| Key | Allow these APIs | Restrict to |
| --- | --- | --- |
| `GOOGLE_MAPS_SERVER_KEY` | Routes API, Places API (New) | The server's IP address |
| `GOOGLE_MAPS_BROWSER_KEY` | Maps JavaScript API | Your site's address |

**Tests:** `cd backend && pytest`, and `cd frontend && npm test`.

**Production:** fill in `.env` and run `make deploy`. One container serves the
API and the built frontend on `127.0.0.1:8240`, ready to sit behind a web server that adds HTTPS.

## How it decides

### Risk at a checkpoint

Wind, rain and snow are each rated with the brief's table, and the worst one is
the checkpoint's level. The load rules move the wind limits: above 30,000 lb No
Travel starts at 45 mph, and above 40,000 lb Severe starts at 35 mph.

### Choosing a route

Each checkpoint speaks for the road halfway to its neighbours, which gives the
miles at each level. Routes are then compared by, in order: No Travel miles,
Severe miles, High miles, average risk, travel time.

### Where the brief left room

| Question | Decision |
| --- | --- |
| The ranking doesn't mention No Travel. Followed literally, 60 mph wind wins with "0 Severe miles". | No Travel miles are compared first, and a route with any is never recommended. If every route has some, the app advises against leaving. |
| Average risk almost never ties exactly, so travel time would never count. | Routes are compared on the rounded numbers shown to the driver. Average risk has two decimals. A difference too small to show is a tie. |
| Bands touch or leave gaps (0.25 in/hr, 34.5 mph). | A level starts at its lower bound, so 0.25 is High and 34.5 is Moderate. Exactly 1.00 in/hr of rain is Severe, since No Travel is "more than 1.00". |
| Rounding could show 34.6 mph as "35" beside a Moderate rating. | Readings are always rounded down. |
| Sustained wind or gusts? | Sustained wind sets the level. Gusts are shown beside it. |
| Where does the slider start? | At departure, labelled with the actual time. |

## How it works

```
backend/trips/
  domain/            The rules, in plain Python with no network or Django
    risk.py            thresholds and load rules
    route.py           position and arrival time at any mile
    checkpoints.py     checkpoint placement, miles at each level
    ranking.py         recommendation
    forecast.py        weather at a moment between two hourly rows
    corridor.py        weather grid along the routes
  providers/         Google Maps, Open-Meteo, and the keyless development provider
  route_options.py   finding three different routes
  planner.py         puts it together
frontend/src/
  lib/heatField.ts   draws the heatmap
  components/        interface
```

**Three routes.** Google often returns fewer than three. The rest are found by
routing through a city that makes a natural detour, or for short trips a point
beside the direct line. A detour is kept only if it takes at most 1.5 times as
long as the fastest route, at least 15% of it is on different roads, and it
doesn't drive up a side road and back. Where water or mountains leave nothing that
different, the most different route available is used, down to 4%.

**Arrival times** follow each road segment's own speed, including traffic, with
no segment faster than 65 mph because routing APIs return car times.

**Hourly rows.** Open-Meteo's rain and snow totals cover the hour *before* their
timestamp, so an arrival at 2:20 uses the 3:00 row. Wind is a reading at the
hour and is interpolated. A missing value is an error, never calm weather.

**Weather requests.** Open-Meteo counts every location as a call and allows 600
a minute, so a plan is capped at 490 locations and forecasts are cached for 30
minutes. When a very long trip has more checkpoints than fit, every second or
third one is looked up, those between are blended from both sides, and the app
says so. A second very long trip within a minute may be asked to wait.

**Heatmap.** A standard heatmap layer colours by how many points are nearby,
which says nothing about wind speed. This one blends the forecast between grid
points and then rates it. The checkpoints' own forecasts are part of that grid, so the
map and the checkpoints agree. All 49 hours arrive with the plan and the blending
weights are computed once, so moving the slider takes a few milliseconds per
frame and no requests.

## Limits

- Routes don't check bridge heights, weight limits or truck bans. Google's truck
  routing is open only to approved customers.
- Arrival times are driving time, without fuel or rest stops.
- Departures can be up to 10 days ahead, and places must be in the US, Canada or Mexico.
- Open-Meteo's free service is for non-commercial use.
