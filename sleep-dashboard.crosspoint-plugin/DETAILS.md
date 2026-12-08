# Sleep Dashboard

Weather, a month calendar and your reading progress on CrossPoint's sleep screen, drawn by a small server you run yourself.

## What it shows

- Today's date and your city
- Current weather, the next four hours and a three-day forecast (Open-Meteo)
- The current month with today marked
- The book you are reading, percent read, minutes today, the last seven days and your reading streak

Portrait and landscape layouts, X4 and X3 screens, four grey levels. Languages: English, Ukrainian, Polish, German, French, Spanish, Italian, Czech, Portuguese.

## Requirements

- A server the reader can reach on your network: the Docker image runs on a Raspberry Pi or Orange Pi with 1 GB of RAM (about 60 MB used).
- Sleep Screen set to **Custom** on the reader.

## Setup

1. Run the server (see the project README) and note its address and secret key.
2. Open the reader's web page, Plugins, Sleep Dashboard: enter the address and key, pick a city, choose blocks, Save.
3. Optional: press **Read titles from EPUB files** so the screen shows real titles and authors.

## Privacy

The reader sends only the book's file path, percent read and reading-session lengths, and only to the server you enter. The server asks Open-Meteo for the forecast of the saved coordinates.

Weather data by [Open-Meteo](https://open-meteo.com/), CC BY 4.0.
