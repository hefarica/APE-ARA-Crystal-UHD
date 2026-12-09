package com.ape.crystalagent.quality

import android.content.Context
import android.os.SystemClock
import android.util.Log
import com.ape.crystalagent.AraStatus
import com.ape.crystalagent.OttCompanionMonitor
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

/**
 * Runner del guard de congelamiento (lado Android).
 *
 * Lee las observaciones que `OttCompanionMonitor` ya publica desde la
 * MediaSession de OTT (estado, posición, búfer y error), las pasa al motor puro
 * [PlaybackGuard] y deja recibo. **No ejecuta recuperación**: no zapea, no
 * reinicia el reproductor y no cambia ajustes. La recuperación, si el cerebro la
 * autoriza, es app-level y queda declarada en la directiva.
 *
 * También calcula la decisión determinista LOCAL con [QualitySpine] sobre esos
 * mismos hechos: sirve como evidencia de que el espejo y el cerebro coinciden, y
 * como veredicto cuando no hay red. Lo que se aplica a la app sigue siendo la
 * directiva validada del servidor; el veredicto local nunca escribe settings.
 */
object PlaybackGuardRunner {

    const val TAG = "ApePlaybackGuard"
    private const val TICK_MS = 1_000L

    private val guard = PlaybackGuard()
    @Volatile private var job: Job? = null
    @Volatile private var master: QualityMaster? = null
    @Volatile private var lastDirective: QualityDirective? = null
    @Volatile private var ticks = 0L

    @Synchronized
    fun start(context: Context, scope: CoroutineScope) {
        if (job?.isActive == true) return
        master = QualityMasterAsset.load(context)
        job = scope.launch(Dispatchers.Default) {
            while (isActive) {
                try {
                    tick()
                } catch (t: Throwable) {
                    Log.w(TAG, "tick: ${t.javaClass.simpleName}: ${t.message}")
                }
                delay(TICK_MS)
            }
        }
    }

    fun stop() {
        job?.cancel()
        job = null
    }

    fun guard(): PlaybackGuard = guard

    fun tick(nowMs: Long = SystemClock.elapsedRealtime()) {
        ticks++
        val directive = QualityDirectiveStore.directive()
        if (directive !== lastDirective) {
            guard.applyDirective(directive)
            lastDirective = directive
        }
        val observed = PlaybackGuard.Observed(
            state = OttCompanionMonitor.lastStateName,
            positionMs = OttCompanionMonitor.lastPositionMs,
            bufferedMs = OttCompanionMonitor.lastBufferMs,
            error = OttCompanionMonitor.lastError,
            sessionSeq = OttCompanionMonitor.lastSessionSeq,
            atMs = nowMs,
        )
        val receipt = guard.observe(observed)
        if (receipt != null) {
            AraStatus.qualityGuard = "${receipt.kind}/${receipt.verdict} " +
                "pos=${receipt.positionMs} buf=${receipt.bufferedMs} " +
                "recuperacion=${receipt.recoveryAllowed} intento=${receipt.attemptInWindow}"
            Log.i(TAG, "recibo ${receipt.kind} verdict=${receipt.verdict} " +
                "estado=${receipt.state} pos=${receipt.positionMs} buf=${receipt.bufferedMs} " +
                "recuperacion_permitida=${receipt.recoveryAllowed} intento=${receipt.attemptInWindow}")
        }
        AraStatus.qualityGuardVerdict = guard.verdict().name
        AraStatus.qualityGuardReceipts = guard.receipts().size
        AraStatus.qualityGuardSamples = guard.samples()
        publishLocalDecision(observed)
    }

    /**
     * Decisión determinista local sobre los hechos observados. Solo se declara:
     * si el espejo no puede decidir (sin máster) o el cerebro ya decidió lo mismo,
     * el estado lo dice. Nunca se traduce en una escritura.
     */
    private fun publishLocalDecision(observed: PlaybackGuard.Observed) {
        val qualityMaster = master ?: return
        val bucket = observed.bufferedMs
        val floor = qualityMaster.floorMs(QualityDirectiveStore.directive().profileId ?: "")
        val facts = guard.facts(
            playback = playbackName(observed.state),
            bufferMs = bucket,
            measurementFresh = observed.positionMs >= 0L && observed.atMs > 0L,
            floorMs = floor,
            profileId = QualityDirectiveStore.directive().profileId,
        )
        // T5-B5: el reloj NO entra en los hechos (facts_digest estable); el instante
        // se pasa aparte al advice, que es donde vive `atUnix`.
        when (val result = QualitySpine.advise(facts, qualityMaster, System.currentTimeMillis() / 1000L)) {
            is QualitySpine.Result.Ok -> {
                AraStatus.qualityLocalDecision = result.advice.decision
                AraStatus.qualityLocalReason = result.advice.reasonCode
                AraStatus.qualityLocalDigest = result.advice.digest.take(12)
                val remote = QualityDirectiveStore.directive()
                AraStatus.qualityAgreement = when {
                    remote.state != QualityDirective.STATE_FRESH -> "sin_directiva"
                    remote.decision == result.advice.decision &&
                        remote.reasonCode == result.advice.reasonCode -> "coincide"
                    else -> "difiere"
                }
            }
            is QualitySpine.Result.Refused -> {
                AraStatus.qualityLocalDecision = "N/D"
                AraStatus.qualityLocalReason = result.reason
                AraStatus.qualityAgreement = "no_decidido"
            }
        }
    }

    private fun playbackName(stateName: String): String = when (stateName) {
        "PLAYING" -> "PLAYING"
        "BUFFERING" -> "BUFFERING"
        "PAUSED" -> "PAUSED"
        "STOPPED", "NONE", "ENDED" -> "INACTIVE"
        "ERROR" -> "ERROR"
        "CONNECTING", "IDLE" -> "UNKNOWN"
        else -> "UNKNOWN"
    }

    fun ticks(): Long = ticks
}
