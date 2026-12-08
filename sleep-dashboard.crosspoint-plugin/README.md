SLEEP DASHBOARD

Weather, a month calendar and your reading progress on the sleep screen.

This plugin needs your own small server (Docker image, runs on a Raspberry Pi
or Orange Pi with 1 GB of RAM). See the project page for setup.

SET UP

1. Start the server and note its address and secret key.
2. Open the reader's web page (File Transfer), go to Plugins, Sleep Dashboard.
3. Enter the server address and key, press Check connection.
4. Search your city, pick it, choose language and blocks, press Save.
5. On the reader: Settings, Display, Sleep Screen: Custom.

HOW IT WORKS

When the reader goes to sleep it joins Wi-Fi for a few seconds and downloads
the picture into /sleep.bmp. If the server cannot be reached, the last
picture stays. The Wi-Fi join needs at least 20% battery.

The reader sends the server: the book's file path, the percent read, and the
length of each reading session. Nothing else, and only to your server.

Opening the plugin's web page again picks up a new reader model or reading
orientation.

Weather data by Open-Meteo (open-meteo.com), CC BY 4.0.
