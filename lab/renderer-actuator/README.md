# APE OMEGA renderer lab — REA actuator 2.3

This Android debug project has two distinct entry points. ProbeActivity is the original isolated synthetic A/B experiment. OmegaActivity owns a delegated video session, uses Media3 and a recovered REA shader, and exchanges numerical observations and correlated command receipts with the OMEGA API. It does not attach to the private video surface of another application.

## Reproduce the build

Install JDK 17, Android SDK 34 and Gradle 8.5. Generate the untracked synthetic fixture from the project directory:

```bash
ffmpeg -f lavfi -i testsrc2=size=1280x720:rate=30 -t 22 -c:v libx264 -pix_fmt yuv420p -preset ultrafast -threads 2 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -movflags +faststart -y app/src/main/assets/synthetic.mp4
gradle assembleDebug
```

Install only this separately signed debug APK on an authorized test device. The app has network permission for the API and delegated playback. The built-in lab route is loopback; use HTTPS for a real server. Do not commit tokens, backups, APKs, provider URLs, or raw device logs. The debug-only private bootstrap consumes its file and stores the dedicated token using Android Keystore. It is not a production enrollment mechanism.

## Server and verification

The integrated endpoint is POST /ape/ott/omega-renderer. Provision its own bearer token through APE_OMEGA_TOKEN_FILE (default /etc/ape-ott-omega-device.token) or APE_OMEGA_TOKEN; do not reuse ARA, agent, read or write tokens. APE_OMEGA_ALLOW_LIVE=1 permits explicit owned external sessions; the default is off. This does not authorize modifying OTT itself.

Run the repository's tests/test-omega-renderer.py with PYTHONPATH=server, and this directory's test_receipt_gate.py. The original source hashes are in source-receipt.json. The reduced FFmpeg reference test is tools/omega/reference-smoke.py. The original master and provider headers remain unchanged.

## Evidence

- device-receipt-20261207.json: early PixelCopy measurement was invalid even on native playback; the heavy 1440p candidate dropped frames.
- omega-loopback-receipt-v21.json: 20 accepted acknowledgments, 496 acknowledged draws, zero acknowledged drops.
- omega-vps-receipt-v22.json: direct HTTPS on Xiaomi, 19 accepted acknowledgments, 417 acknowledged draws, zero acknowledged drops.
- omega-external-receipt-v22.json: external startup expired before successful execution.
- omega-external-receipt-v23.json: explicit Android ACTION_VIEW using a controlled HTTP synthetic video, one accepted acknowledgment, eight acknowledged draws, zero acknowledged drops in that window.
- omega-reference-receipt.json: all 12 reference chains executed on reduced synthetic inputs, not full-size real-time rendering.

The 2.3 external startup lease is at most 8 seconds; steady control is at most 2.5 seconds. Native fallback, source-lock, protection and geometry checks stay active. Sustained external processing, real OTT delegation, IPTV provider playback, optical quality, true presentation cadence and exact execution of the complete 84-stage OMEGA reference are not certified. The shader currently implements a bounded native-resolution spatial approximation, not all FFmpeg filters. No video is re-encoded by this renderer or sent to the API.
