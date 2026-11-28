# MILES: local API analysis

The old MILES app endpoint (`https://api.app.miles-mobility.com/mobile/Vehicles`) answers every
method except OPTIONS with HTTP 405 (checked 2026-11-28). The current app uses another request
form. APK download sites are blocked in the Claude workspace, so this analysis runs on a local
machine.

The goal is one request that returns MILES vehicle positions in Hamburg without a login. The
result goes into `core/miles.py` as a client like `core/cambio.py`.

Unofficial use probably breaks the MILES app terms. Keep the request rate low: one request every
few minutes for the area around home.

## Path A: static analysis (no phone needed)

1. Install the tools: `brew install apkeep jadx` (or download them from their GitHub releases).
2. Download the APK: `apkeep -a com.driveby.app .` (APKPure source). If the package
   name differs, check the Play Store page URL (Similarweb lists com.driveby.app).
3. Decompile it: `jadx -d miles-src com.driveby.app.apk`.
4. Search for the API: `grep -rn "miles-mobility.com" miles-src | grep -i http`.
5. Search for the vehicle call: `grep -rn "Vehicles\|MapScreen\|deviceKey" miles-src`.
6. Note the HTTP method, the path, the headers (look for interceptors that add a signature,
   an app version or a token) and the body.
7. Try the request with `curl` from your machine.

## Path B: traffic capture (if the request is signed)

1. Start an Android emulator (Android Studio, image without Google Play, API 33).
2. Install the APK: `adb install com.driveby.app.apk`.
3. Start `mitmproxy` and set the emulator proxy to it. Install the mitmproxy CA in the emulator.
4. If the app uses certificate pinning, start it with Frida and a pinning bypass script
   (`frida -U -f com.driveby.app -l unpin.js`).
5. Open the map in the app. Copy the vehicle request from mitmproxy as `curl`.

## What to send back

Paste the working `curl` command (remove any personal token) and one response sample.
The client, tests and map layer follow from that.
