package com.ape.crystalagent.quality

import com.ape.crystalagent.CanonicalJson
import com.ape.crystalagent.Json

/**
 * Espina de calidad determinista — espejo Kotlin de `server/quality_brain.py`.
 *
 * POR QUÉ EXISTE UN ESPEJO Y NO UN SEGUNDO CEREBRO
 * ------------------------------------------------
 * El cerebro del VPS decide con los hechos que mide y publica una directiva
 * (`GET /ape/ott/brain/advice`). En el dispositivo hace falta la MISMA decisión
 * para dos cosas que no pueden esperar a la red:
 *   1. el guard de congelamiento, que debe reaccionar en segundos y sin red, y
 *   2. comprobar que la directiva recibida es coherente con lo que la propia
 *      app mediría (si no puede, no aplica).
 * Este objeto no abre red, no escribe settings, no zapea y no toca módulos: solo
 * convierte hechos en decisión + settings app-level, exactamente como el Python.
 *
 * DIVERGENCIA CERO: la suite `QualitySpineGoldenTest` compara cada rama contra
 * vectores generados por el Python desplegado (`devices/unified-700/
 * make-brain-vectors.py`): decisión, reason_code, settings, `facts_digest`,
 * `digest`, digest device-bound y clave de dedupe.
 */
object QualitySpine {

    const val SCHEMA_FACTS = "ape.brain.facts/1"
    const val SCHEMA_ADVICE = "ape.brain.advice/1"

    const val HOLD = "HOLD"
    const val OBSERVE = "OBSERVE"
    const val RAISE_BUFFER = "RAISE_BUFFER"
    const val RETRY_BACKOFF = "RETRY_BACKOFF"
    const val FAILOVER_TS = "FAILOVER_TS"
    const val FAILOVER_SOURCE = "FAILOVER_SOURCE"
    const val DOWNGRADE_PROFILE = "DOWNGRADE_PROFILE"
    const val RECOVER_ZAP = "RECOVER_ZAP"
    const val HOLD_AUDIO_ROUTE = "HOLD_AUDIO_ROUTE"
    const val HOLD_NATIVE = "HOLD_NATIVE"
    const val SURFACE_ERROR = "SURFACE_ERROR"
    const val TRIAGE = "TRIAGE"

    val DECISIONS = setOf(HOLD, OBSERVE, RAISE_BUFFER, RETRY_BACKOFF, FAILOVER_TS,
        FAILOVER_SOURCE, DOWNGRADE_PROFILE, RECOVER_ZAP, HOLD_AUDIO_ROUTE, HOLD_NATIVE,
        SURFACE_ERROR, TRIAGE)

    private val AUDIO_ROUTE = Regex(
        "(bluetooth|a2dp|audio\\s*route|audio\\s*por|dispositivo\\s*de\\s*audio)",
        RegexOption.IGNORE_CASE)
    private val URL = Regex("https?://[^\\s\"']+", RegexOption.IGNORE_CASE)
    private val SECRET_KEYS = Regex("(token|secret|password|authorization|cookie|bearer)",
        RegexOption.IGNORE_CASE)
    private val FORBIDDEN_KEY = Regex("(token_hash|credential|api[_-]?key)", RegexOption.IGNORE_CASE)
    private val SETTING_NAME = Regex("[a-z][a-z0-9_]{1,40}")
    private val DIGEST = Regex("[a-f0-9]{64}")
    private val REASON = Regex("[A-Z][A-Z0-9_]{0,40}")

    /** Texto saneado: sin URLs (el cerebro nunca necesita una URL de proveedor), máx 240. */
    fun sanitize(text: String?): String {
        if (text == null) return ""
        return URL.replace(text, "[url]").take(240)
    }

    /**
     * Claves que NO son hechos: el reloj. t41/B5 (y T5-B5 en el APK) exigen que
     * los hechos sean "sin reloj", porque el digest se calcula sobre ellos y no
     * puede cambiar segundo a segundo. `at_unix` se descarta en cualquier nivel,
     * igual que hace `quality_brain.CLOCK_FACT_KEYS`.
     */
    private val CLOCK_FACT_KEYS = setOf("at_unix")

    /** Medición más vieja que esto es stale para el cerebro (t41/B4). */
    const val DEFAULT_MEASUREMENT_TTL_S = 30L

    /**
     * Limpia hechos: elimina claves con pinta de credencial, descarta el reloj y
     * recorta URLs. Idéntico a `quality_brain.sanitize_facts` (incluido el tope de
     * 32 por lista y el descarte de `at_unix`).
     */
    fun sanitizeFacts(facts: Json.Obj): Json.Obj {
        val out = ArrayList<Pair<String, Json>>()
        for ((key, value) in facts.entries) {
            if (SECRET_KEYS.containsMatchIn(key) || FORBIDDEN_KEY.containsMatchIn(key)) continue
            if (key in CLOCK_FACT_KEYS) continue
            out.add(key to sanitizeValue(value))
        }
        return Json.Obj(out)
    }

    private fun sanitizeValue(value: Json): Json = when (value) {
        is Json.Obj -> sanitizeFacts(value)
        is Json.Arr -> Json.Arr(value.items.take(32).map { item ->
            if (item is Json.Str) Json.Str(sanitize(item.value)) else item
        })
        is Json.Str -> Json.Str(sanitize(value.value))
        else -> value
    }

    data class Advice(
        val schema: String,
        val atUnix: Long,
        val decision: String,
        val reasonCode: String,
        val deterministic: Boolean,
        val tokenCost: Int,
        val factsDigest: String,
        val evidence: List<String>,
        val settings: LinkedHashMap<String, Json>,
        val digest: String,
    )

    sealed class Result {
        data class Ok(val advice: Advice) : Result()
        data class Refused(val reason: String) : Result()
    }

    /** La decisión determinista: mismos hechos ⇒ misma decisión, motivo y settings. */
    fun advise(facts: Json.Obj, master: QualityMaster, nowUnix: Long): Result {
        val schema = facts.member("schema")?.asString()
        if (schema != null && schema != SCHEMA_FACTS) return Result.Refused("schema")
        val source = sanitizeFacts(facts)

        val playback = (source.member("playback")?.asString()?.takeIf { it.isNotEmpty() }
            ?: "UNKNOWN").uppercase()
        val publication = source.member("publication")?.asObject()
        val session = source.member("session")?.asObject()
        val probe = source.member("probe")?.asObject()
        val player = source.member("player")?.asObject()

        val bufferMs = publication?.member("buffer_ms")?.asInt()
        val fresh = publication?.member("measurement_fresh")?.asBoolean() == true
        val floor = source.member("buffer_floor_ms")?.asInt()?.takeIf { it >= 0 }
        val attempt = source.member("attempt")?.asInt()?.takeIf { it >= 0 } ?: 0
        val error = session?.member("error")?.asString()?.takeIf { it.isNotEmpty() }
            ?: player?.member("error")?.asString()?.takeIf { it.isNotEmpty() }
            ?: ""

        // t41/B4: la frescura se envejece con el reloj. Un estado más viejo que el
        // TTL no manda subir búfer ni reintentar: se observa y se declara.
        val publishedAt = publication?.member("updated_at_unix")?.asLong()
        val ageS = if (publishedAt != null && publishedAt > 0L) {
            (nowUnix - publishedAt).coerceAtLeast(0L)
        } else {
            null
        }
        val stale = ageS != null && ageS > DEFAULT_MEASUREMENT_TTL_S

        var decision: String
        var reason: String
        var settings: LinkedHashMap<String, Json>

        if (player?.member("freeze")?.asBoolean() == true) {
            decision = RECOVER_ZAP
            reason = "FREEZE_DETECTED"
            settings = linkedMapOf(
                "guard_enabled" to Json.of(true),
                "zap_max_attempts" to Json.of(2),
                "zap_window_s" to Json.of(30),
            )
        } else if (stale) {
            decision = OBSERVE
            reason = "STALE_MEASUREMENT"
            settings = linkedMapOf()
        } else if (playback == "PLAYING" || playback == "ACTIVE") {
            if (!fresh) {
                decision = OBSERVE
                reason = "NO_FRESH_MEASUREMENT"
                settings = linkedMapOf()
            } else if (bufferMs != null && floor != null && bufferMs < floor) {
                decision = RAISE_BUFFER
                reason = "BUFFER_BELOW_FLOOR"
                settings = linkedMapOf("buffer_target_ms" to Json.of(floor))
            } else {
                decision = HOLD
                reason = "STEADY"
                settings = linkedMapOf()
            }
        } else if (playback in setOf("INACTIVE", "ERROR", "UNKNOWN", "PAUSED", "BUFFERING")) {
            val segment4xx = is4xx(probe?.member("segment_status"))
            val manifest4xx = is4xx(probe?.member("manifest_status"))
            val ts2xx = is2xx(probe?.member("ts_status"))
            val upstream5xx = is5xx(probe?.member("manifest_status")) ||
                is5xx(probe?.member("segment_status")) ||
                is5xx(probe?.member("ts_status"))
            if (error.isNotEmpty() && AUDIO_ROUTE.containsMatchIn(error)) {
                decision = HOLD_AUDIO_ROUTE
                reason = "AUDIO_ROUTE_ERROR"
                settings = linkedMapOf("osd_state" to Json.of("AUDIO_ROUTE"))
            } else if (upstream5xx) {
                // t41/B2: 5xx se CLASIFICA. No hay reintento ni failover cableados
                // en la app: no se emiten settings que prometan recuperación.
                decision = TRIAGE
                reason = "UPSTREAM_5XX"
                settings = linkedMapOf()
            } else if (segment4xx && ts2xx) {
                decision = FAILOVER_TS
                reason = "HLS_CHAIN_UNPLAYABLE"
                settings = linkedMapOf(
                    "retry_attempts" to Json.of(1),
                    "retry_backoff_ms" to Json.of(500),
                )
            } else if (segment4xx || manifest4xx) {
                if (attempt < 2) {
                    decision = RETRY_BACKOFF
                    reason = "SOURCE_4XX"
                    settings = linkedMapOf(
                        "retry_attempts" to Json.of(2),
                        "retry_backoff_ms" to Json.of(1000 * (1 shl attempt)),
                    )
                } else {
                    decision = FAILOVER_SOURCE
                    reason = "SOURCE_4XX_PERSISTENT"
                    settings = linkedMapOf(
                        "retry_attempts" to Json.of(1),
                        "retry_backoff_ms" to Json.of(2000),
                    )
                }
            } else if (error.isNotEmpty()) {
                decision = TRIAGE
                reason = "UNCLASSIFIED_ERROR"
                settings = linkedMapOf()
            } else if (!fresh) {
                decision = OBSERVE
                reason = "NO_FRESH_MEASUREMENT"
                settings = linkedMapOf()
            } else {
                decision = HOLD
                reason = "INACTIVE_STEADY"
                settings = linkedMapOf()
            }
        } else {
            decision = OBSERVE
            reason = "UNKNOWN_PLAYBACK_STATE"
            settings = linkedMapOf()
        }

        if (decision !in DECISIONS) return Result.Refused("decision")
        if (!REASON.matches(reason)) return Result.Refused("reason")

        val check = master.checkSettings(Json.fromMap(settings))
        if (!check.ok || check.ignored.isNotEmpty()) {
            // El cerebro solo emite su propio catálogo: si el asset no lo admite,
            // la médula y el cerebro no están alineados y no se decide nada.
            return Result.Refused(check.problem ?: "settings fuera del catálogo")
        }
        if (check.values.keys != settings.keys) return Result.Refused("settings")

        val factsDigest = CanonicalJson.sha256(source)
        val adviceDigest = CanonicalJson.sha256(Json.fromMap(linkedMapOf(
            "decision" to Json.of(decision),
            "reason_code" to Json.of(reason),
            "facts_digest" to Json.of(factsDigest),
            "settings" to Json.fromMap(settings),
        )))
        return Result.Ok(Advice(
            schema = SCHEMA_ADVICE,
            atUnix = nowUnix,
            decision = decision,
            reasonCode = reason,
            deterministic = true,
            tokenCost = 0,
            factsDigest = factsDigest,
            evidence = evidence(source),
            settings = settings,
            digest = adviceDigest,
        ))
    }

    /** `digest` device-bound de la directiva, igual que `brain_advice.device_advice_digest`. */
    fun deviceDigest(
        deviceId: String,
        adviceDigest: String,
        decision: String,
        reasonCode: String,
        factsDigest: String,
        settings: Json.Obj,
    ): String? {
        if (!DIAGNOSTIC_DEVICE.matches(deviceId)) return null
        if (!DIGEST.matches(adviceDigest) || !DIGEST.matches(factsDigest)) return null
        if (decision !in DECISIONS || !REASON.matches(reasonCode)) return null
        val material = Json.fromMap(linkedMapOf(
            "device_id" to Json.of(deviceId),
            "advice_digest" to Json.of(adviceDigest),
            "decision" to Json.of(decision),
            "reason_code" to Json.of(reasonCode),
            "facts_digest" to Json.of(factsDigest),
            "settings" to settings,
        ))
        return CanonicalJson.sha256(material)
    }

    /** Identidad de la directiva (32 hex), igual que `brain_advice.dedupe_key`. */
    fun dedupeKey(
        deviceId: String,
        decision: String,
        reasonCode: String,
        settings: Json.Obj,
    ): String? {
        if (!DIAGNOSTIC_DEVICE.matches(deviceId)) return null
        if (decision !in DECISIONS || !REASON.matches(reasonCode)) return null
        val material = Json.fromMap(linkedMapOf(
            "device_id" to Json.of(deviceId),
            "decision" to Json.of(decision),
            "reason_code" to Json.of(reasonCode),
            "settings" to settings,
        ))
        return CanonicalJson.sha256(material).take(32)
    }

    /** ¿El nombre de perilla respeta el espacio de nombres app-level del cerebro? */
    fun validSettingName(key: String): Boolean = SETTING_NAME.matches(key)

    private val DIAGNOSTIC_DEVICE = Regex("[a-f0-9]{32}")

    private fun evidence(facts: Json.Obj): List<String> {
        val out = ArrayList<String>()
        out.add("playback")
        for (key in listOf("publication", "probe", "session", "player", "profile")) {
            val obj = facts.member(key)?.asObject() ?: continue
            obj.entries.forEach { (name, _) -> out.add("$key.$name") }
        }
        return out.take(16)
    }

    private fun status(value: Json?): Int? = value?.asInt()?.takeIf { it in 0..599 }

    private fun is4xx(value: Json?): Boolean = status(value)?.let { it in 400..499 } == true

    /** t41/B2: 5xx se clasifica (TRIAGE) pero no promete recuperación. */
    private fun is5xx(value: Json?): Boolean = status(value)?.let { it in 500..599 } == true

    private fun is2xx(value: Json?): Boolean = status(value)?.let { it in 200..299 } == true
}
