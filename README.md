# APE + ARA + Crystal UHD + SCOT
Private reproducible snapshot of the APE OTT API and Crystal UHD reference policy. Twelve original profiles, Canary Visual SSOT v1.2, five spatial presets and fifteen reference HEVC tiers (thirteen supplied, two added). The reference codec cascade is descriptive, never a codec relabel or forced transcode.
 
## Status
The VPS API and ARA telemetry work; the original OTT player remains independent. The current client acknowledges observation, not live shader application. No pixels are uploaded. The protected/unavailable video plane is not bypassed. The Crystal UHD reference selector is advisory, not a certified live renderer. The Android source is pinned in devices/source-lock.json; a separate client build, signing, authorized provisioning and device verification are required. OTT Navigator is not bundled. JIT, old PHP endpoints and provider-specific infrastructure are dependencies of the original environment, not reproduced by this standalone bridge installer.
 
## Deploy
Windows: extract/clone the repository and run Install-APE.bat. To install on an authorized remote Linux host instead, run Install-APE.bat user@host (or an SSH alias). A Linux systemd host (or WSL with systemd enabled) and Python 3.10+ are required. The installer uses a separate service and port 8875, generates fresh local secrets and never replaces an existing APE service. On Linux use sudo bash install/install-linux.sh. The listener is loopback only; use an authorized HTTPS reverse proxy or secure tunnel to make it reachable by devices. Do not expose raw HTTP or commit secrets. Configure the ARA agent with its dedicated bearer token out of band.
 
## API contract
- GET /ape/ott/osd-health
- GET /ape/ott/config/<read-token> (12-profile master, API configuration, not OTT native backup)
- GET /ape/ott/profiles/<read-token>
- GET /ape/ott/visual-config/<read-token> (Crystal UHD visual reference JSON)
- GET /ape/ott/ara-summary/<read-token>
- POST /ape/ott/ara-feedback (dedicated ARA bearer token, JSON observations)
- POST /ape/ott/visual-plan/<agent-token> (advisory)
- GET /ape/ott/restore/<read-token> (only real native backup if one has been registered)
 
The API computes reference parameters on fresh observations; 10 s is a post-zap objective, not verified zap detection. Reject dark flat or invalid samples; retain native HDR, protected, unknown and UHD sources. Keep source timestamps and real codec metadata. Confirming a transport receipt is not confirmation of image processing. See config/Crystal-UHD-Visual-API.json for the experimental visual contract and the original master under server/.

The corrected 720p60 tier is L120. The 360p30/60 reference levels are L63/L90. No tier is selectable until actual source and device capabilities are independently verified. The offline noise and color proposals are candidates, not certified live processing. Historical Canary files are unchanged.

See docs/Architecture.md for installation boundaries. The pinned ARA Android source can be fetched separately using devices/Fetch-ARA-Source.ps1 with a new destination; it is not installed or rebuilt automatically.
