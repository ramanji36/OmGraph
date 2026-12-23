# OmGraph

A minimalist node tree. Add nodes in a hierarchy, name them, write in them, and customise everything. One interface (`ui/index.src.html`) runs on Windows, Android and the web.

- `desktop/`: Go. The Windows app, and the same program as the online server when `PORT` is set.
- `android/`: a small WebView shell with the sync code.
- `site/`: the home page and downloads.
- `build.sh`: builds the `.exe` and `.apk` on Ubuntu with Go, `aapt`, `dalvik-exchange`, `apksigner`, `zipalign`, `libandroid-23-java`, `binutils-mingw-w64`, `librsvg2-bin` and ImageMagick.
- `test/`: `e2e.py` (same-network sync and interface) and `cloud.py` (online sync).

## Sync

Every device keeps the whole graph. Each field carries a timestamp and the newest edit wins, so edits made offline combine later. Devices that share a pairing code share a graph, online through the server in `desktop/cloud.txt`, or directly over the same Wi-Fi (encrypted with the code).

The server can lose its disk safely: the next device to connect restores it.

## Your own private server

The server only opens for one person. Set `OMGRAPH_CODE` to the code shown in your desktop app; until then it stays closed. To run your own copy, put its address in `desktop/cloud.txt` and rebuild.

## Signing key

`android/omgraph.jks` is not in this repository. Android only installs an update over the app if it is signed with the same key.
