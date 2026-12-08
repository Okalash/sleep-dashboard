# Sleep Dashboard for CrossPoint

Weather, a month calendar and your reading progress on the sleep screen of a CrossPoint e-reader (Xteink X4, X3), drawn by a small server you run yourself.

<p align="center">
  <img src="docs/photo-x4.jpg" alt="Sleep Dashboard on an Xteink X4" width="420">
</p>

| Portrait, X4 | Portrait, X3 (German) |
|---|---|
| <img src="docs/portrait-en.png" alt="Portrait layout in English" width="300"> | <img src="docs/portrait-de-x3.png" alt="Portrait layout in German on X3" width="300"> |

**Landscape** (follows the reader's reading orientation):

<img src="docs/landscape-uk.png" alt="Landscape layout in Ukrainian" width="600">

- Current weather, the next four hours and a three-day forecast from [Open-Meteo](https://open-meteo.com/)
- The month with today marked
- The book you are reading, percent read, minutes today, the last 7 days and your reading streak
- Portrait or landscape, following the reader's reading orientation
- Four grey levels, rendered as a 2-bit BMP the reader shows without dithering
- Languages: English, Ukrainian, Polish, German, French, Spanish, Italian, Czech, Portuguese

## How it works

```
reader goes to sleep ──► joins Wi-Fi for a few seconds
   │  POST /v1/session   (each reading session: length, progress)
   │  GET  /v1/sleep.bmp (with the book path and percent read)
   ▼
server ──► Open-Meteo forecast (cached, refreshed in the background)
       ──► draws the screen with Pillow, about 50 ms, ~96 KB 2-bit BMP
   ▼
reader shows /sleep.bmp (Sleep Screen: Custom)
```

The server is plain Python with Pillow (no browser). It uses about 40 MB of RAM on an Orange Pi Zero 2W (limit 128 MB in `docker-compose.yml`), so it fits next to other services on a 1 GB board.

## 1. Run the server (Docker)

On any machine on the same network as the reader (Raspberry Pi, Orange Pi, NAS, PC):

```sh
git clone https://github.com/Okalash/sleep-dashboard.git
cd sleep-dashboard
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # put this in .env as SDASH_KEY
docker compose up -d --build
```

Check it: `curl http://localhost:8787/healthz` prints `ok`.

Give the machine a fixed address in your router (DHCP reservation): the reader keeps the address in its plugin settings.

Without Compose:

```sh
docker build -t sleep-dashboard server
docker volume create sdash-data
docker run -d --name sleep-dashboard --restart unless-stopped \
  -p 8787:8787 -e SDASH_KEY=your-secret -v sdash-data:/data \
  --memory 128m sleep-dashboard
```

Settings (environment variables):

| Variable | Default | |
|---|---|---|
| `SDASH_KEY` | required | Shared secret, 12+ characters |
| `SDASH_PORT` | `8787` | |
| `SDASH_WEATHER_TTL` | `1800` | Seconds between forecast refreshes (min 600) |
| `SDASH_LOG` | `INFO` | |

## 2. Install the plugin

Requires CrossPoint with the plugin system (2.0 RC or nightly at the time of writing), with Settings › Connectivity › Plugins enabled.

- From **Plugin Hub**, or
- copy `sleep-dashboard.crosspoint-plugin/` to `/plugins/sleep-dashboard/` on the SD card.

Then open the reader's web page (File Transfer), **Plugins › Sleep Dashboard**:

1. Server address (`http://192.168.x.x:8787`) and key, **Check connection**.
2. Search your city and pick it; language, units, blocks; **Save**.
3. **Preview** shows the screen with a sample book.
4. Optional: **Read titles from EPUB files** stores each book's title and author next to it (`.meta.json`), so the screen shows real titles instead of file names.
5. On the reader: Settings › Display › Sleep Screen › **Custom**.

Opening the plugin page again picks up a different reader model or reading orientation.

## Limits

- The reader fetches the picture only when it goes to sleep, not on a timer.
- The sleep-time Wi-Fi join needs at least 20% battery and the last Wi-Fi network the reader used; it gives up after 10 seconds and keeps the previous picture.
- Away from home the last picture stays.

## API

| | |
|---|---|
| `GET /v1/sleep.bmp?lang&lat&lon&city&cc&unit&tf&ws&dev&orient&ro&blocks` | The image. Headers: `X-Key`, `X-Device`, `X-Book`, `X-Percent`, `X-End-Percent`, `X-Title`, `X-Author` |
| `POST /v1/session` | JSON `{id, start, end, secs, from, to}`; always answers 200 for unreadable bodies so the reader's event queue never blocks |
| `GET /v1/preview.png?key=…&sample=1&…` | PNG preview |
| `GET /v1/ping` | Key check |
| `GET /healthz` | Liveness |

## Adding a language

Copy `server/sleepdash/locales/en.json` to `<code>.json` and translate the strings. Dates, month and weekday names and plural rules come from CLDR through Babel. Add the language to `LANGS` in `plugin.js`. Inter covers Latin, Cyrillic, Greek and Vietnamese scripts.

## Publishing to Plugin Hub

1. Repository topic `crosspoint-plugin`.
2. Keep `version` equal in `manifest.json` and `device.json`.
3. Publish a GitHub Release (not draft or prerelease) tagged `v<version>`.

## Credits and licenses

- Code: MIT, see `LICENSE`.
- Weather: [Open-Meteo](https://open-meteo.com/), CC BY 4.0.
- Font: [Inter](https://rsms.me/inter/), SIL Open Font License (`server/sleepdash/fonts/Inter-LICENSE.txt`).
- Icons: [Lucide](https://lucide.dev/), ISC (`server/sleepdash/fonts/Lucide-LICENSE.txt`), subset to the glyphs used.
