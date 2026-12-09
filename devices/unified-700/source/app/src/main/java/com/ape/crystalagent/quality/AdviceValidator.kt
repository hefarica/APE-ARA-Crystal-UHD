package com.ape.crystalagent.quality

import com.ape.crystalagent.Json
import com.ape.crystalagent.parseJsonStrict

/**
 * Validador del recibo `ape.brain.advice.receipt/1` — el consumidor de la APK 700.
 *
 * Todo lo que entra por la red se trata como dato no confiable. El validador es
 * puro (bytes + reloj + máster) para poder probarlo sin dispositivo, sin red y
 * sin relojes reales.
 *
 * Reglas que impone (docs/BRAIN-ADVICE-CONTRACT.md §3-§4):
 *  1. `200` + `state == FRESH` + `device_id` == el propio. Cualquier otro caso = N/D.
 *  2. El `digest` device-bound se RECALCULA: una publicación alterada no se aplica.
 *  3. Solo `settings` app-level del catálogo cerrado. Una clave de sistema
 *     Android/PQ ⇒ se rechaza el recibo entero (fail-closed); una clave
 *     desconocida para la app ⇒ se ignora y se declara, nunca se mapea a sistema.
 *  4. `effect.system_settings` debe ser `false` y `effect.policy_deltas`
 *     `NOT_WRITTEN`: una directiva que declare escritura de sistema no se aplica.
 *  5. La caducidad se toma del servidor (`expires_at_unix`/`ttl_s`), con 5 s de
 *     tolerancia de reloj, el mismo margen que aplica el publicador.
 */
object AdviceValidator {

    const val SCHEMA_RECEIPT = "ape.brain.advice.receipt/1"
    const val SCHEMA_NODATA = "ape.brain.advice.nodata/1"
    const val STATE_FRESH = "FRESH"
    const val MIN_TTL_S = 5
    const val MAX_TTL_S = 300
    const val CLOCK_SKEW_S = 5L
    const val POLICY_DELTAS_NOT_WRITTEN = "NOT_WRITTEN"
    const val SETTINGS_SCOPE = "app_level"

    private val DEVICE = Regex("[a-f0-9]{32}")
    private val DIGEST = Regex("[a-f0-9]{64}")
    private val REASON = Regex("[A-Z][A-Z0-9_]{0,40}")

    data class Receipt(
        val deviceId: String,
        val decision: String,
        val reasonCode: String,
        val factsDigest: String,
        val adviceDigest: String,
        val digest: String,
        val dedupeKey: String?,
        val dedupeSeen: Int,
        val dedupeRepeat: Boolean,
        val atUnix: Long,
        val issuedAtUnix: Long,
        val expiresAtUnix: Long,
        val ttlS: Int,
        val totalTtlS: Int,
        val deterministic: Boolean,
        val tokenCost: Int,
        val vppPhase: Int,
        val policyDeltas: String,
        val settings: LinkedHashMap<String, Json>,
        val ignoredKeys: Set<String>,
    ) {
        fun remainingS(nowUnix: Long): Long = expiresAtUnix - nowUnix
        fun isFresh(nowUnix: Long): Boolean = remainingS(nowUnix) >= 0L
    }

    sealed class Verdict {
        /** Directiva fresca y coherente: se puede aplicar. */
        data class Fresh(val receipt: Receipt) : Verdict()

        /** Sin publicación o caducada: se conserva la última configuración app válida. */
        data class NoData(val reason: String, val http: Int) : Verdict()

        /** El servicio no está disponible: se conserva la configuración y se declara. */
        data class Unavailable(val why: String) : Verdict()

        /** El recibo no es de fiar: no se aplica nada y se declara el motivo. */
        data class Refused(val why: String) : Verdict()
    }

    fun validate(
        http: Int,
        body: ByteArray,
        ownDeviceId: String,
        nowUnix: Long,
        master: QualityMaster,
    ): Verdict {
        if (http == 404) {
            val root = parseJsonStrict(body)?.asObject()
            val reason = if (root?.member("schema")?.asString() == SCHEMA_NODATA) {
                root.member("reason")?.asString() ?: "NO_PUBLICATION"
            } else {
                "NO_PUBLICATION"
            }
            return Verdict.NoData(reason, http)
        }
        if (http != 200) return Verdict.Unavailable("HTTP_$http")

        val root = parseJsonStrict(body)?.asObject() ?: return Verdict.Refused("json")
        if (root.member("schema")?.asString() != SCHEMA_RECEIPT) return Verdict.Refused("schema")
        if (root.member("state")?.asString() != STATE_FRESH) return Verdict.Refused("state")
        val deviceId = root.member("device_id")?.asString() ?: return Verdict.Refused("device_id")
        if (!DEVICE.matches(deviceId)) return Verdict.Refused("device_id")
        if (deviceId != ownDeviceId) return Verdict.Refused("device_scope")

        val decision = root.member("decision")?.asString() ?: return Verdict.Refused("decision")
        if (decision !in master.decisions || decision !in QualitySpine.DECISIONS) {
            return Verdict.Refused("decision")
        }
        val reasonCode = root.member("reason_code")?.asString()
            ?: return Verdict.Refused("reason_code")
        if (!REASON.matches(reasonCode)) return Verdict.Refused("reason_code")

        val factsDigest = root.member("facts_digest")?.asString()
            ?: return Verdict.Refused("facts_digest")
        val adviceDigest = root.member("advice_digest")?.asString()
            ?: return Verdict.Refused("advice_digest")
        val digest = root.member("digest")?.asString() ?: return Verdict.Refused("digest")
        if (!DIGEST.matches(factsDigest) || !DIGEST.matches(adviceDigest) || !DIGEST.matches(digest)) {
            return Verdict.Refused("digest")
        }

        val ttlS = root.member("ttl_s")?.asInt() ?: return Verdict.Refused("ttl_s")
        if (ttlS !in MIN_TTL_S..MAX_TTL_S) return Verdict.Refused("ttl_s")
        val totalTtlS = root.member("ttl_total_s")?.asInt() ?: ttlS
        val issuedAt = root.member("issued_at_unix")?.asLong() ?: return Verdict.Refused("issued_at_unix")
        val expiresAt = root.member("expires_at_unix")?.asLong() ?: return Verdict.Refused("expires_at_unix")
        val atUnix = root.member("at_unix")?.asLong() ?: issuedAt
        if (issuedAt < 0L || expiresAt < 0L || atUnix < 0L) return Verdict.Refused("time")
        if (issuedAt - nowUnix > CLOCK_SKEW_S) return Verdict.Refused("issued_in_future")
        if (expiresAt - issuedAt > MAX_TTL_S.toLong() + CLOCK_SKEW_S) {
            return Verdict.Refused("ttl_window")
        }
        // La caducidad es estricta: la tolerancia de reloj solo aplica a `issued_at`
        // (contrato §4.8: el publicador rechaza issued_at > 5 s en el futuro).
        if (expiresAt < nowUnix) return Verdict.Refused("expired")

        if (root.member("settings_scope")?.asString() != SETTINGS_SCOPE) {
            return Verdict.Refused("settings_scope")
        }

        val effect = root.member("effect")?.asObject() ?: return Verdict.Refused("effect")
        if (effect.member("system_settings")?.asBoolean() != false) {
            return Verdict.Refused("effect.system_settings")
        }
        val policyDeltas = effect.member("policy_deltas")?.asString()
            ?: return Verdict.Refused("effect.policy_deltas")
        if (policyDeltas != POLICY_DELTAS_NOT_WRITTEN) {
            return Verdict.Refused("effect.policy_deltas")
        }
        val vppPhase = effect.member("vpp_phase")?.asInt() ?: 1
        if (vppPhase != 1) return Verdict.Refused("effect.vpp_phase")

        val settingsObj = root.member("settings")?.asObject() ?: return Verdict.Refused("settings")
        val check = master.checkSettings(settingsObj)
        if (!check.ok) return Verdict.Refused(check.problem ?: "settings")

        val allowed = root.member("allowed_settings")?.asArray()?.mapNotNull { it.asString() }
        if (allowed != null && !allowed.containsAll(check.values.keys)) {
            return Verdict.Refused("allowed_settings")
        }

        val recomputed = QualitySpine.deviceDigest(
            deviceId, adviceDigest, decision, reasonCode, factsDigest,
            Json.fromMap(check.values),
        ) ?: return Verdict.Refused("digest")
        if (recomputed != digest) return Verdict.Refused("digest")

        val dedupe = root.member("dedupe")?.asObject()
        var dedupeKey: String? = null
        var seen = 1
        var repeat = false
        if (dedupe != null) {
            dedupeKey = dedupe.member("key")?.asString() ?: return Verdict.Refused("dedupe.key")
            if (!Regex("[a-f0-9]{32}").matches(dedupeKey)) return Verdict.Refused("dedupe.key")
            val expected = QualitySpine.dedupeKey(deviceId, decision, reasonCode,
                Json.fromMap(check.values)) ?: return Verdict.Refused("dedupe.key")
            if (expected != dedupeKey) return Verdict.Refused("dedupe.key")
            seen = dedupe.member("seen")?.asInt() ?: return Verdict.Refused("dedupe.seen")
            if (seen < 1) return Verdict.Refused("dedupe.seen")
            repeat = dedupe.member("repeat")?.asBoolean() ?: return Verdict.Refused("dedupe.repeat")
        }

        return Verdict.Fresh(Receipt(
            deviceId = deviceId,
            decision = decision,
            reasonCode = reasonCode,
            factsDigest = factsDigest,
            adviceDigest = adviceDigest,
            digest = digest,
            dedupeKey = dedupeKey,
            dedupeSeen = seen,
            dedupeRepeat = repeat,
            atUnix = atUnix,
            issuedAtUnix = issuedAt,
            expiresAtUnix = expiresAt,
            ttlS = ttlS,
            totalTtlS = totalTtlS,
            deterministic = root.member("deterministic")?.asBoolean() ?: true,
            tokenCost = root.member("token_cost")?.asInt() ?: 0,
            vppPhase = vppPhase,
            policyDeltas = policyDeltas,
            settings = LinkedHashMap(check.values),
            ignoredKeys = check.ignored,
        ))
    }

    /**
     * Cadencia de consulta (contrato §4.1): como máximo cada `ttl_s`, como mínimo
     * cada `ttl_total_s`. Sin directiva (N/D) se reintenta con backoff acotado y
     * nunca más de `MAX_TTL_S` para no perder frescura cuando vuelva la publicación.
     */
    fun nextDelayMs(
        ttlS: Int?,
        remainingS: Long?,
        failures: Int,
        minMs: Long = 5_000L,
        maxMs: Long = 30_000L,
    ): Long {
        if (ttlS == null) {
            val backoff = minMs * (1L shl failures.coerceIn(0, 3))
            return backoff.coerceIn(minMs, maxMs)
        }
        val ttlMs = (ttlS * 1000L).coerceIn(minMs, maxMs)
        if (remainingS == null) return ttlMs
        // Renovar al 80 % del TTL restante: ni se caduca ni se martillea.
        val refreshMs = (remainingS * 800L).coerceAtLeast(minMs)
        return refreshMs.coerceIn(minMs, maxMs)
    }
}

