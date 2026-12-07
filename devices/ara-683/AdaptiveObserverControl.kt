package com.ape.crystalagent

/** A short-lived lease controls only ARA observation scheduling. */
internal data class ObserverGrant(
    val sequence: Long, val pollMs: Long, val mode: String, val expiresMs: Long
) {
    fun active(nowMs: Long): Boolean = nowMs >= 0L && nowMs < expiresMs
}

internal object AdaptiveObserverControl {
    fun accept(schema: String, revision: String, sequence: Long, expectedSequence: Long,
               mode: String, pollMs: Long, ttlMs: Long, responseTtlMs: Long,
               scope: String, observerAuthorized: Boolean, videoAction: String,
               videoAuthorized: Boolean, startedMs: Long, receivedMs: Long): ObserverGrant? {
        if (schema != "ape.ara.observer-control/1" || revision != "4.2.1" ||
            sequence != expectedSequence || sequence < 1L ||
            scope != "ara_api_and_scot_provider_queries_only" ||
            !observerAuthorized || videoAuthorized || videoAction != "unchanged") return null
        if ((mode != "normal" || pollMs != 1000L) &&
            (mode != "backoff_invalid_capture" || pollMs != 2000L)) return null
        if (ttlMs != 2500L || responseTtlMs !in 2000L..2500L ||
            startedMs < 0L || receivedMs < startedMs ||
            startedMs > Long.MAX_VALUE - ttlMs) return null
        val expiresMs = startedMs + minOf(ttlMs, responseTtlMs)
        if (receivedMs >= expiresMs) return null
        return ObserverGrant(sequence, pollMs, mode, expiresMs)
    }
}
