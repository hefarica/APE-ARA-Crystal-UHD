# Unified 689 — GRAIN-X readback

Base official Unified 688 software ZIP SHA-256: 0cf603989fb284a6af71d22fbd6accdd77d7ee9128a006121614485df4270af4.
Package com.ape.crystalagent; original signing identity retained.
Patch only introduces the authenticated GRAIN-X configuration readback, version increment and explicit UI status. SCOT and all permissions remain unchanged. A configuration receipt is not evidence of OTT video transformation. The official private release must only advance after APK signer verification, local unit tests and the GRAIN-X GitHub Actions deployment pass. No APK, private bundle, tokens or keys are stored in this repository.
Build: 15/15 unit tests, matching signer, both APKs hashed in Build evidence.json. Missing source files in the official 688 ZIP were restored unchanged: TokenBucket.kt from canonical blob, TokenVaultClient.kt from original 688 build tree. GRAIN-X API is deployed via CI/CD; LED measures fresh signals and does not certify active filters without execution receipts.
