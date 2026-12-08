# Unified OSD: exclusive rendering ownership

**Scope:** application source only. No TV settings, permission grants, OTT modifications,
ADB installation, server changes, or release promotion.

## Defect addressed
The exact Unified 690 source and standalone LiveOSD 8 both contain a renderer
whose window title is APE-OTT-Live-Linked. The 690 listener previously used
the legacy SCOT provider's trust/compatibility result as its HUD ownership
decision. That predicate concerns capture compatibility, not exclusive
rendering. At first channel entry two eligible listeners are a plausible
source of duplicate panels. Physical reproduction is still required to
certify the root cause and final optical result.

## Correction
- If the legacy OSD listener is installed, enabled and configured, it retains
  rendering ownership; the integrated copy suppresses its panel from the
  first entry, independently of SCOT mode or API status.
- When the legacy OSD listener is absent or unregistered, the integrated
  implementation is eligible. Unknown ownership is fail-closed.
- The integrated listener checks ownership at zap and asynchronous status
  delivery; the panel rechecks at creation, update and rendering.
- A main-looper process owner prevents an old and a replacement integrated
  panel from mounting concurrently. A failed removal retains its reference
  and blocks a second mount. Stale generation callbacks do not clear the
  replacement generation's in-flight flag.
- Existing 10-second detail/banner cycle, SCOT consent, API contracts,
  renderer, LAB profiles and permissions are not changed.

## Reproduction
Run prepare-osd-owner-fix.py with the pinned private 690 project directory
and a NEW private destination. It validates the 690 APK digest and the exact
input source hashes before modifying a copy. It creates candidate 692;
691 is reserved for the previously recorded recovery artifact.
The recipe is versioned here without publishing the private source,
signing key, credentials or APK.

Run the public policy regression with python tests/test-osd-owner.py.
For the private project, run gradlew :app:testReleaseUnitTest :app:assembleRelease.
Check package, version, non-debuggable release status, and signing certificate
against the pinned 690. A successful compile is not release promotion.
Before a production update, require a verified forward recovery candidate
and the normal signed-artifact promotion flow.

## Physical acceptance (not run by this change)
After an explicitly authorized application update, test multiple OTT cold
starts, first-channel entries and subsequent zaps: one panel per cycle,
unchanged display timing, no orphan windows, preserved SCOT authorization
and API telemetry. Do not certify device behavior from JVM tests alone.
