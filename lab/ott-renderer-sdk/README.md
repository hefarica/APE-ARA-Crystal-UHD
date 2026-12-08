# APE REA host integration SDK — preview

Purpose: provide a cooperating Android player developer with the actual APE
spatial effect, not obtain access to an unrelated application. The public
canonical effect, state and shaders in ../renderer-actuator are compiled directly
into a reusable AAR. The AAR has no activities, services, network permissions,
capture permissions, credentials, signing material or video content. It is not
an APK or an installed OTT integration.

## Build

Run gradle 8.5 testReleaseUnitTest assembleRelease from this directory with JDK 17,
Android SDK 34 and AGP 8.3.2. The output is build/outputs/aar/ape-ott-renderer-sdk-release.aar.
Use exactly Media3 1.3.1 or rebuild and validate against the host's matching
Media3 version. The AAR does not bundle Media3 itself.

## Native host example

Inside the cooperating host's own application process, add the AAR and matching
media3-effect and media3-exoplayer dependencies. The host must explicitly verify
that its decoder/effect path supports clear SDR media and that the source permits
processing. Unknown, protected, HDR and HLG sources are excluded by this preview.
The host must gate source/format changes before any effect is invoked.

    ReaState state = new ReaState();
    state.quality = 0;
    state.qualityCeiling = 0;
    state.scaleLevel = 0;
    // Illustrative initial spatial pilot, not a certified upscale.
    player.setVideoEffects(ApeSpatialHostAdapter.create(
        context, state, developerIntegrated, processingPermitted,
        compatibleRenderer, verifiedSource, false));
    // Set media and prepare only after admission and the effect graph are ready.

Do not add this to the current OTT APK, intercept a decoder, or modify a protected
surface. These host booleans are preconditions, never proof of vendor approval.
The official OTT API does not expose this insertion point; developer cooperation
or an explicitly authorized host build is required.

The REA geometry limits, shader and state remain the canonical existing ones.
The library implements spatial reconstruction/denoise/sharpen controls; it does
not implement exact NLMeans/HQDN3D, temporal MEMC, a trained AISR model, or the
complete Crystal/MPEG pipeline. This does not change the APE runtime or OSD.
CPU submission timing and renderedFrames are not GPU completion or presentation.

## Evidence required before a host integration can be activated

- Bind session, source epoch, host version, selected profile and command sequence.
- Verify actual decoded source dimensions, color/DRM state, effect graph,
  completed GPU work, output raster/active image and corresponding presentation.
- Report buffer freshness, PTS/cadence, dropped frames and uninterrupted
  presentation; keep source and HDMI geometry separate.
- Compare the same permitted fixture with/without effects; zero additional
  freezes, underruns, drops or interruptions. Never treat a capability declaration,
  AAR build, screenshot or HTTP acknowledgment as live filter execution.
- Keep HLS/TS live timeline checkpoints; do not replay consumed segments.
- Reject unavailable/unsupported stages; do not set the OSD flags to true.

The native integration requires an official host extension point from the OTT
Navigator developer. The separate OMEGA ACTION_VIEW route exists but is not
selected here, since the requested host remains OTT Navigator.
