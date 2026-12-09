package com.ape.crystalagent.quality

import com.ape.crystalagent.Json

/**
 * Guard de congelamiento — watchdog + recibos, sin acciones.
 *
 * QUÉ HACE
 * --------
 * Convierte las observaciones del reproductor (estado de MediaSession, posición y
 * búfer publicados) en un veredicto y en RECIBOS acotados: congelado, arranque
 * que no arranca, buffering que no sale, error del reproductor, pausa legítima.
 * Emite además los HECHOS que el espejo determinista ([QualitySpine]) necesita
 * (`player.freeze`, `publication.buffer_ms`, `playback`).
 *
 * QUÉ NO HACE (por construcción)
 * ------------------------------
 *  - No abre red, no zapea, no cambia de canal, no reinicia el reproductor y no
 *    escribe NINGÚN ajuste del sistema. Solo declara y deja recibo.
 *  - No inventa: sin posición publicada no hay veredicto de congelación (una
 *    pausa del usuario y una congelación no se distinguen sin progreso medido).
 *
 * El motor es puro (recibe el reloj), así que se prueba sin dispositivo.
 */
class PlaybackGuard(initial: GuardConfig = GuardConfig()) {

    data class GuardConfig(
        val enabled: Boolean = true,
        val freezeMs: Long = 4_000L,
        val startupGraceMs: Long = 15_000L,
        val bufferingTimeoutMs: Long = 12_000L,
        val maxReceipts: Int = 32,
        val recoveryBudget: Int = 2,
        val recoveryWindowMs: Long = 30_000L,
    ) {
        fun sanitized(): GuardConfig = copy(
            freezeMs = freezeMs.coerceIn(1_000L, 60_000L),
            startupGraceMs = startupGraceMs.coerceIn(1_000L, 120_000L),
            bufferingTimeoutMs = bufferingTimeoutMs.coerceIn(1_000L, 120_000L),
            maxReceipts = maxReceipts.coerceIn(4, 256),
            recoveryBudget = recoveryBudget.coerceIn(0, 10),
            recoveryWindowMs = recoveryWindowMs.coerceIn(1_000L, 600_000L),
        )
    }

    /** Observación normalizada del reproductor. `-1` = no publicado (no se inventa). */
    data class Observed(
        val state: String,
        val positionMs: Long,
        val bufferedMs: Long,
        val error: String?,
        val sessionSeq: Long,
        val atMs: Long,
    )

    enum class Verdict { IDLE, STARTING, PLAYING, BUFFERING, PAUSED, FROZEN, STALLED, ERROR }

    data class Receipt(
        val kind: String,
        val verdict: Verdict,
        val atMs: Long,
        val state: String,
        val positionMs: Long,
        val bufferedMs: Long,
        val detail: String,
        val recoveryAllowed: Boolean,
        val attemptInWindow: Int,
    )

    var config: GuardConfig = initial.sanitized()
        private set

    private val receipts = ArrayDeque<Receipt>()
    private var verdict: Verdict = Verdict.IDLE
    private var lastPositionMs: Long = -1L
    private var lastProgressAtMs: Long = -1L
    private var stateEnteredAtMs: Long = -1L
    private var sessionSeq: Long = -1L
    private var errorLatched: String? = null
    private var progressSeen = false
    private var freezeEpisode = false
    private var stallEpisode = false
    private var recoveryWindowStartMs: Long = -1L
    private var attemptsInWindow = 0
    private var samples = 0L

    fun applyDirective(directive: QualityDirective) {
        val enabled = directive.guardEnabled ?: config.enabled
        val budget = directive.zapMaxAttempts ?: config.recoveryBudget
        val windowS = directive.zapWindowS
        config = config.copy(
            enabled = enabled,
            recoveryBudget = budget,
            recoveryWindowMs = if (windowS != null) (windowS * 1000L) else config.recoveryWindowMs,
        ).sanitized()
    }

    /**
     * Procesa una observación. Devuelve un recibo SOLO cuando la condición se
     * confirma por primera vez en su episodio (sin inundar de recibos) y `null`
     * cuando el estado es sano o no hay medida suficiente.
     */
    fun observe(observed: Observed): Receipt? {
        samples++
        val state = observed.state.uppercase()
        if (observed.sessionSeq != sessionSeq) {
            sessionSeq = observed.sessionSeq
            stateEnteredAtMs = observed.atMs
            lastProgressAtMs = -1L
            lastPositionMs = -1L
            freezeEpisode = false
            stallEpisode = false
            progressSeen = false
            errorLatched = null
        }
        if (stateEnteredAtMs < 0L) stateEnteredAtMs = observed.atMs

        when (state) {
            "PLAYING", "BUFFERING" -> Unit
            "PAUSED", "STOPPED", "NONE", "ENDED", "IDLE" -> {
                // Pausa legítima: no es congelación. Se desarman los episodios.
                verdict = Verdict.PAUSED
                freezeEpisode = false
                stallEpisode = false
                lastProgressAtMs = observed.atMs
                lastPositionMs = observed.positionMs
                return null
            }
            "ERROR" -> {
                val text = QualitySpine.sanitize(observed.error ?: "")
                if (errorLatched == text) return null
                errorLatched = text
                verdict = Verdict.ERROR
                val receipt = receipt(
                    kind = "PLAYER_ERROR", verdict = Verdict.ERROR, observed = observed,
                    detail = if (text.isEmpty()) "error sin texto" else text,
                    recoveryAllowed = recoveriesAllowed(observed.atMs),
                )
                if (!config.enabled) return null
                return receipt
            }
            else -> {
                // CONNECTING / SKIPPING_* / desconocido: sin veredicto concluyente.
                verdict = Verdict.IDLE
                return null
            }
        }

        // Progreso real: la posición publicada avanzó.
        val progressed = observed.positionMs >= 0L &&
            (lastPositionMs < 0L || observed.positionMs != lastPositionMs)
        if (progressed) {
            lastProgressAtMs = observed.atMs
            lastPositionMs = observed.positionMs
            progressSeen = true
            freezeEpisode = false
            stallEpisode = false
        }

        val sinceProgress = if (lastProgressAtMs >= 0L) observed.atMs - lastProgressAtMs else -1L
        val sinceState = observed.atMs - stateEnteredAtMs

        if (state == "BUFFERING") {
            verdict = if (sinceState >= config.bufferingTimeoutMs) Verdict.STALLED else Verdict.BUFFERING
            if (verdict == Verdict.STALLED && !stallEpisode) {
                stallEpisode = true
                val receipt = receipt(
                    kind = "BUFFERING_STALL", verdict = Verdict.STALLED, observed = observed,
                    detail = "buffering ${sinceState}ms sin salir",
                    recoveryAllowed = recoveriesAllowed(observed.atMs),
                )
                return if (config.enabled) receipt else null
            }
            return null
        }

        // PLAYING: sin posición publicada no se declara congelación (no se inventa).
        if (observed.positionMs < 0L || sinceProgress < 0L) {
            verdict = Verdict.PLAYING
            return null
        }
        // Con progreso real ya no estamos en el arranque: la gracia solo cubre el
        // arranque y una vuelta de pausa/seek, no tapa una congelacion medida.
        val timedOut = progressSeen || sinceState >= config.startupGraceMs
        if (timedOut && sinceProgress >= config.freezeMs) {
            verdict = Verdict.FROZEN
            if (!freezeEpisode) {
                freezeEpisode = true
                val receipt = receipt(
                    kind = "FREEZE", verdict = Verdict.FROZEN, observed = observed,
                    detail = "posicion congelada ${sinceProgress}ms en ${observed.positionMs}ms",
                    recoveryAllowed = recoveriesAllowed(observed.atMs),
                )
                return if (config.enabled) receipt else null
            }
            return null
        }
        verdict = if (timedOut) Verdict.PLAYING else Verdict.STARTING
        return null
    }

    fun verdict(): Verdict = verdict

    fun receipts(): List<Receipt> = receipts.toList()

    fun lastReceipt(): Receipt? = receipts.lastOrNull()

    fun attemptsInWindow(): Int = attemptsInWindow

    fun samples(): Long = samples

    /** Reinicia episodios y contadores (nueva sesión/ canal o directiva nueva). */
    fun reset() {
        verdict = Verdict.IDLE
        lastPositionMs = -1L
        lastProgressAtMs = -1L
        stateEnteredAtMs = -1L
        progressSeen = false
        freezeEpisode = false
        stallEpisode = false
        errorLatched = null
        recoveryWindowStartMs = -1L
        attemptsInWindow = 0
    }

    /**
     * Hechos que consume el espejo determinista. Sin URLs ni credenciales y **sin
     * reloj**: el instante viaja en el advice (`atUnix`), no en los hechos, para que
     * `facts_digest` sea estable mientras los hechos no cambien (T5-B5). Meterlo aquí
     * cambiaba el digest cada segundo y rompía el contrato "facts sin reloj" del
     * cerebro (server/quality_brain.py y facts_from de la plataforma).
     */
    fun facts(
        playback: String,
        bufferMs: Long,
        measurementFresh: Boolean,
        floorMs: Int?,
        profileId: String?,
    ): Json.Obj {
        val published = if (bufferMs >= 0L) bufferMs else null
        val entries = ArrayList<Pair<String, Json>>()
        entries.add("schema" to Json.of(QualitySpine.SCHEMA_FACTS))
        entries.add("playback" to Json.of(playback))
        entries.add("publication" to Json.fromMap(linkedMapOf(
            "state" to Json.of(playback),
            "buffer_ms" to (published?.let { Json.of(it) } ?: Json.Null),
            "measurement_fresh" to Json.of(measurementFresh),
        )))
        entries.add("player" to Json.fromMap(linkedMapOf(
            "path" to Json.of("ott"),
            "freeze" to Json.of(verdict == Verdict.FROZEN),
        )))
        entries.add("session" to Json.fromMap(linkedMapOf(
            "state" to Json.of(playback),
            "error" to (lastReceipt()?.takeIf { it.kind == "PLAYER_ERROR" }
                ?.detail?.let { Json.of(it) } ?: Json.Null),
        )))
        if (floorMs != null) entries.add("buffer_floor_ms" to Json.of(floorMs))
        if (profileId != null) {
            entries.add("profile" to Json.fromMap(linkedMapOf("id" to Json.of(profileId))))
        }
        return Json.fromMap(linkedMapOf(*entries.toTypedArray()))
    }

    private fun recoveriesAllowed(nowMs: Long): Boolean {
        if (recoveryWindowStartMs < 0L || nowMs - recoveryWindowStartMs > config.recoveryWindowMs) {
            recoveryWindowStartMs = nowMs
            attemptsInWindow = 0
        }
        attemptsInWindow++
        return attemptsInWindow <= config.recoveryBudget
    }

    private fun receipt(
        kind: String,
        verdict: Verdict,
        observed: Observed,
        detail: String,
        recoveryAllowed: Boolean,
    ): Receipt {
        val receipt = Receipt(
            kind = kind,
            verdict = verdict,
            atMs = observed.atMs,
            state = observed.state,
            positionMs = observed.positionMs,
            bufferedMs = observed.bufferedMs,
            detail = QualitySpine.sanitize(detail),
            recoveryAllowed = recoveryAllowed,
            attemptInWindow = attemptsInWindow,
        )
        // Con el guard apagado no se acumulan recibos: el veredicto se clasifica,
        // pero no se declara nada que no se haya pedido observar.
        if (config.enabled) {
            receipts.addLast(receipt)
            while (receipts.size > config.maxReceipts) receipts.removeFirst()
        }
        return receipt
    }
}
