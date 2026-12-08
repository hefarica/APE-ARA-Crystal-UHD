package com.ape.rea.partner;

/** The host application, not APE, determines permission to process its own video.
 * These inputs are local preconditions, not an authorization credential or receipt.
 */
public final class HostAdmission {
    private HostAdmission() {}
    public enum Source { VERIFIED_CLEAR_SDR, UNKNOWN, PROTECTED, HDR_OR_HLG }
    public static boolean allows(boolean developerIntegrated, boolean processingPermitted,
                                 boolean compatibleRenderer, Source source) {
        return developerIntegrated && processingPermitted && compatibleRenderer
            && source == Source.VERIFIED_CLEAR_SDR;
    }
}
