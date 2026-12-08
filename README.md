# APE + ARA + Crystal UHD + SCOT
Private reproducible snapshot of the APE OTT API and Crystal UHD reference policy. Twelve original profiles, Canary Visual SSOT v1.2, five spatial presets and fifteen reference HEVC tiers (thirteen supplied, two added). The reference codec cascade is descriptive, never a codec relabel or forced transcode.
 
## Status
The VPS API and ARA telemetry work; the original OTT player remains independent. The original ARA/SCOT companion acknowledges observation, not live shader application. The separately owned OMEGA 2.3 renderer implements and acknowledges bounded REA spatial GPU processing; it does not inject shaders into OTT Navigator. No pixels are uploaded. The protected/unavailable video plane is not bypassed. The Crystal UHD reference selector is advisory, not a certified live renderer. The Android source is pinned in devices/source-lock.json; a separate client build, signing, authorized provisioning and device verification are required. OTT Navigator is not bundled. JIT, old PHP endpoints and provider-specific infrastructure are dependencies of the original environment, not reproduced by this standalone bridge installer.
 
## Deploy
Windows: extract/clone the repository and run Install-APE.bat. To install on an authorized remote Linux host instead, run Install-APE.bat user@host (or an SSH alias). A Linux systemd host (or WSL with systemd enabled) and Python 3.10+ are required. The installer uses a separate service and port 8875, generates fresh local secrets and never replaces an existing APE service. On Linux use sudo bash install/install-linux.sh. The listener is loopback only; use an authorized HTTPS reverse proxy or secure tunnel to make it reachable by devices. Do not expose raw HTTP or commit secrets. Configure the ARA agent with its dedicated bearer token out of band.
 
## API contract
- GET /ape/ott/osd-health
- GET /ape/ott/config/<read-token> (12-profile master, API configuration, not OTT native backup)
- GET /ape/ott/profiles/<read-token>
- GET /ape/ott/visual-config/<read-token> (Crystal UHD visual reference JSON)
- GET /ape/ott/ara-summary/<read-token>
- POST /ape/ott/ara-feedback (dedicated ARA bearer token, JSON observations)
- POST /ape/ott/omega-renderer (separate OMEGA bearer token, bounded commands and correlated execution receipts)
- POST /ape/ott/visual-plan/<agent-token> (advisory)
- GET /ape/ott/restore/<read-token> (only real native backup if one has been registered)
 
The API computes reference parameters on fresh observations; 10 s is a post-zap objective, not verified zap detection. Reject dark flat or invalid samples; retain native HDR, protected, unknown and UHD sources. Keep source timestamps and real codec metadata. Confirming a transport receipt is not confirmation of image processing. See config/Crystal-UHD-Visual-API.json for the experimental visual contract and the original master under server/.

The corrected 720p60 tier is L120. The 360p30/60 reference levels are L63/L90. No tier is selectable until actual source and device capabilities are independently verified. The offline noise and color proposals are candidates, not certified live processing. Historical Canary files are unchanged.

See docs/Architecture.md for installation boundaries. The pinned ARA Android source can be fetched separately using devices/Fetch-ARA-Source.ps1 with a new destination; it is not installed or rebuilt automatically.

## OMEGA 2.3 — renderer and API

The original master, GRAIN-X, historical Canary recipes and 12 profile IDs are preserved. The separate OMEGA visual manifest records all 84 image-engine stages from the operator's v9.4.2 specification without importing provider credentials or changing the original master. Reference FFmpeg chains ran on a reduced synthetic fixture; that is not a hardware benchmark for the full 4K/6K graph.

The independent Android renderer uses Media3/MediaCodec and the recovered REA shader. The VPS sends session-bound commands over HTTPS; the renderer reports shader draws, visible numeric samples and decoder-drop deltas. Native playback is the fallback. A dedicated credential is required; external-mode authorization defaults off on a fresh installation.

Measured on Xiaomi MiTV-AFMU1 on 2026-12-07:
- OMEGA 2.1 loopback: 24 commands, 20 accepted execution acknowledgments, 496 acknowledged shader draws, zero acknowledged decoder drops.
- OMEGA 2.2 direct VPS HTTPS: 23 commands, 19 accepted acknowledgments, 417 acknowledged draws, zero acknowledged decoder drops.
- OMEGA 2.3 explicit Android ACTION_VIEW of a controlled HTTP synthetic video: 16 commands, one accepted execution acknowledgment, eight acknowledged draws, zero drops in the acknowledged window. Sustained external execution, an actual OTT handoff, IPTV provider playback, exact DNR/MEMC equivalence and optical quality remain unverified.

See [renderer lab](lab/renderer-actuator/README.md) and the versioned JSON receipts. The production OMEGA API was deployed as a narrow update on the existing authorized VPS; the standalone installer remains independent. Merging this repository does not reinstall the 689 device package or replay the GRAIN-X production deployment.

## AURE connectivity control

The independently signed AURE Android application monitors authenticated device connectivity, installed APK hashes, and managed VPS health. See [AURE documentation](devices/aure/README.md) and [physical Xiaomi acceptance evidence](devices/aure/live-connectivity-receipt.json). GitHub validates the desired-state manifest; the authorized VPS timer reconciles official main. Legacy player sessions remain unbound unless explicitly identified.
