package com.ape.crystalagent.quality

import com.ape.crystalagent.AraStatus
import com.ape.crystalagent.Json

/**
 * Directiva app-level vigente en el dispositivo.
 *
 * Es la ÚNICA configuración que el cerebro puede mover en la app, y solo dentro
 * del catálogo cerrado de perillas. Nada de aquí se traduce a `settings put
 * global|system|secure`: las claves de sistema Android/PQ se rechazan antes de
 * llegar a este objeto ([AdviceValidator]).
 *
 * POLÍTICA ANTE FALLO (contrato §4.6-§4.7): si no hay publicación fresca
 * (`404`/`503`), se CONSERVA la última directiva válida y se declara el estado
 * N/D con su motivo. Nunca se resetea a valores por defecto y nunca se zapea.
 */
data class QualityDirective(
    val state: String = STATE_NEVER,
    val decision: String = "",
    val reasonCode: String = "",
    val digest: String = "",
    val dedupeKey: String = "",
    val dedupeSeen: Int = 0,
    val issuedAtUnix: Long = 0L,
    val expiresAtUnix: Long = 0L,
    val appliedAtMs: Long = 0L,
    val ttlS: Int = 0,
    val http: Int = 0,
    val detail: String = "",
    val profileId: String? = null,
    val bufferTargetMs: Int? = null,
    val guardEnabled: Boolean? = null,
    val retryAttempts: Int? = null,
    val retryBackoffMs: Int? = null,
    val zapMaxAttempts: Int? = null,
    val zapWindowS: Int? = null,
    val osdState: String? = null,
    val playerHint: String? = null,
    val ignoredKeys: Set<String> = emptySet(),
    val appliedKeys: Set<String> = emptySet(),
    val deterministic: Boolean = true,
    val tokenCost: Int = 0,
) {
    fun isFresh(nowUnix: Long): Boolean = state == STATE_FRESH && expiresAtUnix >= nowUnix - CLOCK_SKEW_S

    fun summary(): String = when (state) {
        STATE_FRESH -> "FRESH ${digest.take(12)} $decision/$reasonCode ${appliedKeys.size} claves"
        STATE_ND -> "N/D $detail"
        else -> "sin directiva"
    }

    companion object {
        const val STATE_FRESH = "FRESH"
        const val STATE_ND = "N/D"
        const val STATE_NEVER = "NEVER"
        private const val CLOCK_SKEW_S = 5L

        /** Construye la directiva desde un recibo validado: solo claves del catálogo. */
        fun fromReceipt(receipt: AdviceValidator.Receipt, nowMs: Long): QualityDirective {
            fun int(key: String): Int? = receipt.settings[key]?.asInt()
            fun bool(key: String): Boolean? = receipt.settings[key]?.asBoolean()
            fun text(key: String): String? = receipt.settings[key]?.asString()
            return QualityDirective(
                state = STATE_FRESH,
                decision = receipt.decision,
                reasonCode = receipt.reasonCode,
                digest = receipt.digest,
                dedupeKey = receipt.dedupeKey.orEmpty(),
                dedupeSeen = receipt.dedupeSeen,
                issuedAtUnix = receipt.issuedAtUnix,
                expiresAtUnix = receipt.expiresAtUnix,
                appliedAtMs = nowMs,
                ttlS = receipt.ttlS,
                http = 200,
                detail = receipt.decision,
                profileId = text("profile_id"),
                bufferTargetMs = int("buffer_target_ms"),
                guardEnabled = bool("guard_enabled"),
                retryAttempts = int("retry_attempts"),
                retryBackoffMs = int("retry_backoff_ms"),
                zapMaxAttempts = int("zap_max_attempts"),
                zapWindowS = int("zap_window_s"),
                osdState = text("osd_state"),
                playerHint = text("player_hint"),
                ignoredKeys = receipt.ignoredKeys,
                appliedKeys = receipt.settings.keys,
                deterministic = receipt.deterministic,
                tokenCost = receipt.tokenCost,
            )
        }

        /** Sin datos: conserva los valores de [previous] y solo cambia el estado declarado. */
        fun notAvailable(previous: QualityDirective?, reason: String, http: Int): QualityDirective =
            (previous ?: QualityDirective()).copy(
                state = STATE_ND,
                http = http,
                detail = reason,
            )
    }
}

/**
 * Almacén de la directiva vigente. En memoria + preferencias app-level.
 *
 * Se escribe `ape/quality_directive_*` en las MISMAS prefs que ya usa el agente
 * (`Config`/`PlaybackPolicy`), nunca en ajustes del sistema. El volcado a
 * [AraStatus] es lo que ve el panel: no es telemetría inventada, es lo que se
 * aplicó con su procedencia y su caducidad.
 */
object QualityDirectiveStore {

    @Volatile
    private var current: QualityDirective = QualityDirective()

    fun directive(): QualityDirective = current

    /** Última configuración app válida, esté fresca o no (para conservar, no resetear). */
    fun lastValid(): QualityDirective? =
        current.takeIf { it.state == QualityDirective.STATE_FRESH }

    fun apply(receipt: AdviceValidator.Receipt, nowMs: Long): QualityDirective {
        val next = QualityDirective.fromReceipt(receipt, nowMs)
        current = next
        publish(next)
        return next
    }

    fun markNotAvailable(reason: String, http: Int): QualityDirective {
        val next = QualityDirective.notAvailable(current, reason, http)
        current = next
        publish(next)
        return next
    }

    fun reset() {
        current = QualityDirective()
        publish(current)
    }

    private fun publish(directive: QualityDirective) {
        AraStatus.qualityState = directive.state
        AraStatus.qualityDecision = directive.decision
        AraStatus.qualityReason = directive.reasonCode
        AraStatus.qualityDetail = directive.detail
        AraStatus.qualityDigest = directive.digest
        AraStatus.qualityDedupeKey = directive.dedupeKey
        AraStatus.qualityExpiresAtUnix = directive.expiresAtUnix
        AraStatus.qualityAppliedKeys = directive.appliedKeys.toList().sorted()
        AraStatus.qualityIgnoredKeys = directive.ignoredKeys.toList().sorted()
        AraStatus.qualityProfile = directive.profileId.orEmpty()
        AraStatus.qualityBufferTargetMs = directive.bufferTargetMs ?: -1
    }

    /** Búfer app-level objetivo (ms), o null si la directiva no lo trae. */
    fun bufferTargetMs(): Int? = current.bufferTargetMs?.takeIf { it > 0 }

    /** Segundos de búfer derivados de la directiva, acotados al rango del player. */
    fun bufferMinSeconds(): Int? =
        bufferTargetMs()?.let { (it / 1000).coerceIn(5, 300) }
}
