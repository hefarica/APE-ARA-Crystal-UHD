# Request to the OTT Navigator developer

Subject: Official native video-effects integration for APE (OTT Navigator Android TV)

We maintain APE, an API-controlled image enhancement and playback telemetry system. We use OTT Navigator 1.7.6.1 on Android TV and want to retain its native player, channel navigation, authorization and live playback. The Android application and its protected surfaces will not be modified or intercepted.

The documented external-player handoff does not meet the requirement to retain OTT's native renderer. Is an official extension point, integration SDK or developer-cooperated build available for clear, authorized video sources?

We can supply a preview AAR based on the existing APE REA spatial effect using Media3 1.3.1. The integration must occur in your application's own supported video pipeline, using a compatible Media3 version, explicit clear SDR admission and native no-effect fallback. It must not process DRM or otherwise restricted content.

Required integration:
- Host-owned insertion of video effects before preparation, with safe changes to effect parameters during playback.
- Fresh source dimensions/cadence/color format, buffer and decoder measurements.
- Same-session command acknowledgments, actual GPU completion, output raster and frame presentation/drop counters.
- A supported timeline/live-edge API that distinguishes completed segment presentation from retries.
- Documentation of supported restrictions, version compatibility and authorization conditions.

Could your engineering team confirm whether this interface is available, or whether a developer-supported integration is possible? We will validate only authorized clear test material, keep your app's playback controls, and share numeric evidence rather than media or credentials.

No change to the current player is requested without your approval.
