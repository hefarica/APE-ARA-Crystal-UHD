# Architecture and verified boundaries

The existing APE deployment and this independently installable release are different environments. The repository contains a sanitized snapshot of the VPS Python API, the original twelve-profile structure and reference visual catalogs. It does not contain an installed OTT Navigator APK, provider catalog, native OTT backup, existing secrets, or a verified source-to-installed-ARA correspondence.

- ARA/SCOT observes device state and sends authenticated JSON to POST /ape/ott/ara-feedback.
- The APE server checks freshness, source geometry, protection and continuity. A uniform dark sample is unavailable, not proof of a black broadcast. An unverified renderer must remain hold_native.
- Crystal UHD selects a reference recipe for 360/480/576/720/1080p on qualifying samples. The reference target is 3840x2160 and the shader reference format is 10-bit YUV. A receipt is not evidence of applied pixels.
- GET /ape/ott/visual-config/<read-token> returns the versioned JSON consumed by the reference selector. GET /ape/ott/config/<read-token> returns the distinct twelve-profile master. Neither is an OTT-native backup. Only /restore returns an actual registered native backup.
- OTT Navigator remains the third-party player and must be installed separately through authorized channels. No protection bypass or interception of its private video surface is included.
- The prior Android ARA source is pinned to an exact commit, not rebuilt or provisioned by the server installer. Fetch-ARA-Source.ps1 obtains it for review on demand. The original JIT and PHP services are separate dependencies, not installed or replaced here.
- Tokens and device authorization are local to each installation. Put the loopback listener behind an authorized HTTPS reverse proxy, avoid logging token-bearing paths, restrict access, and provision the dedicated ARA bearer securely.

## Image quality and codec policy

Keep C00/C00C/C08B as historical references, not a declaration of the currently applied chain. Added grain and artificial contrast are disabled in the new reference; the historic chains are immutable. Source range, matrix, primaries and transfer must be preserved; do not force BT.709/limited on unknown, BT.601 or HDR material. The offline MPEG-2 postprocessing, denoise and anti-ringing candidates require independent testing on authorized unprotected inputs. No real-time throughput or optical quality claim is made. No live encoding or recompression is enabled.

The 15 reference HEVC tiers are not runtime advertisements. Tier 10 is corrected to L120; L90/L63 are added for 360p60/30. An actual compatible source variant, decoder capabilities, picture size, sample rate, bitrate and bitstream constraints must be confirmed first. Unknown decoder capability means hold_native. Main 10 does not imply HDR.

## Install and acceptance

Local Windows: Install-APE.bat (WSL Ubuntu/systemd required). Remote Linux: Install-APE.bat user@host or a configured SSH alias (SSH/SCP and sudo access required). Native Linux: sudo bash install/install-linux.sh. Existing service paths are never overwritten; the independent service binds 127.0.0.1:8875. Health and endpoint acceptance are separate from client-side enrollment, live filtering and panel certification.

Run python tests/test-release.py for isolated API and reference policy tests. Use sudo python3 /opt/ape-crystal-uhd-api/health-check.py after a new installation. The installer itself must be tested on the intended clean host; do not equate a syntax check or a passing isolated API test with full end-to-end deployment.

## Live acceptance
Every change must be evaluated before and after in real OTT playback. No visual claim without a matching optical artifact, no cadence claim without a verified source and presentation measurement. The API exposes live_acceptance in ARA feedback, which remains fail-closed; it cannot grant image certification. GitHub Actions checks code and packages a narrow release artifact; production deployment must be separately verified with authorized VPS access and live A/B evidence.

## Proportional UHD reference 4.1
The common model covers all twelve profile IDs without altering their historic policies. 640x480 is a user-reported anchor, not verified source metadata. Real coded size and SAR are required; square-pixel calculations are reference only. Source geometry determines aspect-preserving active area on a 4K canvas, not a server encode. Candidate luma-only sharpening and spatial denoise caps scale as sqrt(linear scale / 4.5), bounded between 0.4 and 1.2 of the anchor. All values are unvalidated reference candidates, not proof of optical gain. UHD stays native, temporal filtering and chroma sharpening remain off. Feedback exposes equivalent_uhd; hold_native and joint certification guard remain unchanged.

## Adaptive Quality 4.2
Bounded per-session pattern recognition for capture validity, buffer, decoder, timing, memory and thermal risk. A healthy rolling buffer baseline is learned only from fresh, complete, stable native observations with assigned profile and explicitly reported source epoch; it resets on epoch, profile or geometry change. The current ARA does not publish verified source identity, so it cannot train a per-channel baseline yet. Repeated invalid SCOT reports request observation backoff as advice only; no client actuator is claimed. Offline paired-measurement comparison checks identity and every quality/continuity gate without averaging failed gates away. It is not optical authentication, a live filter, or release certification. No unverified training or application.

## Adaptive observer control 4.2.1
ARA 683 consumes a bounded, sequence-matched observer-only lease. Three invalid capture reports select 2000 ms instead of 1000 ms for feedback/SCOT provider queries; valid observations or lease expiry restore normal polling. SCOT MediaProjection capture itself is not changed. No filter, display, player or source setting is altered. Receipts distinguish a consistent client-reported schedule from visual actuation; old clients remain compatible. Device code and its tests are provided as a version-guarded patch to the installed 681 source. A signed-compatible build must pass live before/after checks.

## Neural V6 first measured increment
Pinned trained ESPCN x3 ONNX Model Zoo, CPU-only on historical lab fixture. Tiled inference and local envelope blend are implemented and benchmarked. No live model is admitted: CPU performance fails and OTT renderer access is unverified. The authenticated visual-config route includes an integrated registry and policy hashes while preserving master bytes. A separate HUD evidence bridge transports only recent numeric labels from the existing authorized SCOT observer; it does not claim decoder metadata, width, source FPS or channel identity. Device patches require compatible signing, build and live verification.

Hybrid restoration: 250 grayscale ROI frames with synthetic scoreboard and explicit protection rectangles. The graphic heuristic alone is incomplete; known boxes achieve zero neural modifications relative to the clamped classical branch, not proof of original semantic fidelity. The benchmark fails realtime throughput. Human reference rating is a separate subjective record, not a verified candidate or training label.

## SCOT capture integrity and source label planning
Adaptive Quality 4.2.2 excludes repeated static compositor samples from useful capture evidence without diagnosing a playback freeze or protected content. After three unusable reports the existing ARA 4.2.1 lease can lower provider/API polling to 2000 ms; it does not change SCOT physical capture, the video, or Android permissions. Source Intelligence 6.0.1 computes a conditional height-only scale from fresh progressive HUD labels. Unknown width, SAR, decoder cadence and optical quality remain unverified. No pixel or filter actuator is authorized.

## Crystal HUD reference planner 6.0.2
Fresh progressive OTT labels select candidate historical source-height recipes and list nominal profile matches without fabricating an assigned profile. An observed display rate is compared conditionally to the nominal label, including 59.94/30 and 59.94/60. No change to display, buffer, source, or video is authorized by this planner. Decoder metrics collected separately through authorized ADB are historical unless correlated to the current source. Exact source-to-catalog association is required before any ffprobe of an entitled source. AISR hardware support does not establish a readable or controllable actuator.

## Additive codec and hardware preference 6.0.3
The original master and its twelve profiles remain byte-identical. Effective APE advice prefers HVC1 Main 10, HEV1 Main 10, then verified compatible native AVC, followed by the remaining historical alternatives. AVC High 10 is eligible only with verified hardware support. Native source locking, Dolby Vision, HDR, resolution, bitrate and cadence preservation remain mandatory. The ranking function requires an explicit inventory of verified native variants before playback; OTT closed-player selection is not actuated. Vendor AISR is additive, not a replacement for Crystal/Canary, with no unverified filter stacking. An enabled UI switch is configuration evidence, not per-frame execution proof.

## HEVC family heuristic 6.0.4
Recognize native HEVC/H.265 aliases independently of container signaling. Search Main 10 first using hvc1.2.* and hev1.2.*; a generic native HEVC variant with separately verified profile_idc=2 is eligible before AVC. An alias or decoder name cannot prove a Main 10 source. Preserve the actual codec string; wildcard is a search pattern, not a manufactured codec tag. The authenticated codec-plan endpoint ranks supplied native variants before playback, not provider URLs, and cannot change OTT. Existing profiles, AISR preference, Dolby Vision and source locks remain intact.

## Device-scoped hardware declarations 6.0.5
A read-only MediaCodecList public-API probe on MiTV-AFMU1 firmware V816.0.25.6.13.1.UZFAATK collected 300 format queries across the two nonsecure hardware decoders, ten geometries and five cadences, plus profile-level pairs and bitrate bounds. The optional device_capability_id on codec-plan gates recommendations against this pinned inventory without assuming it belongs to a live caller. Main10 HEVC is declared supported for all 50 grid combinations; AVC High10 for none; AVC High for 48. The scope is SDR and declared capability, not a decoding or optical performance test. Unknown geometry/profile/range remains NOT_TESTED. AISR remains enabled as observed in the previous official UI inspection; no per-frame activation claim. Existing master/profile and native source lock remain intact.
