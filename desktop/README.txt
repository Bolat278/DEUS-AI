DEUS AI 2.0.8

Automatic danger alerts include the detection frame with object boxes as a
Telegram photo and caption. Photos travel through the authenticated relay.

Fixes cloud connection rejected with HTTP 403, refreshes subscriber counts
every five seconds and shows connection and manual sending errors.

Requires an existing Python installation and the packages listed in requirements.txt.
The installer does not include Python or download dependencies.
On this computer, the existing Python environment has been verified.

Open a camera event and review whether the named object is visible. Reviews
can be corrected. They are stored locally and survive restarts. Repeated
low-confidence mistakes can raise the cutoff for that object type by up to
15 percentage points. Confirmed detections count against raising the cutoff.

Installs for the current user without administrator privileges.
Existing event databases, photos and logs are not included in this package.
An existing installation is updated in place. Existing configuration is retained.
New installations read optional Telegram credentials from DEUS_TELEGRAM_BOT_TOKEN
and DEUS_TELEGRAM_CHAT_ID environment variables.

TELEGRAM QR ALERTS
Run DEUS, then click "QR - Telegram" in the monitoring console, or open
http://127.0.0.1:8000/alerts.html on this computer.
Create a dedicated bot with @BotFather and enter its token on this local page.
Choose the station name, save, and print or download the QR code.
Visitors scan it and press Start in Telegram to explicitly subscribe.
/stop disables their subscription. No location or phone number is requested.
Subscriptions remain active until /stop; leaving the building does not unsubscribe.
WARNING and CRITICAL detections are sent automatically to all active subscribers.
Automatic notifications have a 60-second cooldown; a critical escalation can
bypass a previous warning. Current AI labels include people, phones and bags;
these are potential detections, not confirmation of a dangerous incident.
DEUS and the computer's internet connection must remain running.
Status displays connection, subscriber count and actual send successes/failures.
Telegram credentials and subscriptions are kept in the current user's LocalAppData
under DEUS/alerts and are not bundled in the installer.
Use a separate Telegram bot for each computer to avoid polling conflicts.

CLOUD MODE
Public QR site: https://deus-alerts-station.boxydeck.chatgpt.site
This computer is paired separately using LocalAppData/DEUS/alerts/cloud.json.
The installer does not contain the private device key or the Telegram bot token.
When paired, subscriptions and Telegram delivery run on the hosted server;
the desktop sends authenticated events and heartbeats instead of polling Telegram.
DEUS and its camera must remain running to detect new events. The public website
and Telegram subscription commands remain available when the desktop is off.
Temporary delivery failures are retried on subsequent device heartbeats, up to
three attempts. Stale desktop events older than three minutes are discarded.
Only event labels and timestamps are sent; camera images are not uploaded.

DEVICE MAP
The radar uses device geolocation after the user grants access. Fixed Moscow
coordinates and simulated visitor dots have been removed. Location fixes show
their accuracy and stay in the dashboard window, without being uploaded.
If access is denied or positioning is unavailable, the map shows that state.
An optional OpenStreetMap link sends the coordinates only when opened.

EVENT SCROLLING
The event list and photo archive scroll within their panels. Incoming live
events preserve the visible event when reading older entries. The page itself
also scrolls on smaller screens; the dashboard uses a single column when narrow.
