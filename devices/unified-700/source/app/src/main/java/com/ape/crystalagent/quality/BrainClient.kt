package com.ape.crystalagent.quality

import android.os.SystemClock
import android.util.Log
import com.ape.crystalagent.AraStatus
import com.ape.crystalagent.Config
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient
import okhttp3.Request
import java.util.concurrent.TimeUnit

/**
 * BrainClient — consumidor MÍNIMO de `GET /ape/ott/brain/advice` (APK 700).
 *
 * QUÉ ES
 * ------
 * Un GET de solo lectura, por dispositivo, con la credencial de instalación AURE
 * (`Authorization: Bearer <token de instalación>`) y `X-APE-Device-ID` = el id de
 * esa misma instalación (32 hex). Devuelve la directiva determinista que el
 * cerebro del VPS ya decide; este objeto NO decide, solo valida y entrega.
 *
 * QUÉ NO ES (por construcción)
 * ----------------------------
 *  - No abre SSE: el bus `ape-feedforward-stream.php` sigue siendo el único canal
 *    de device_settings del VPS (`FeedForwardClient`), sin duplicar.
 *  - No toca `/sync` (`SyncLoop` sigue siendo el único consumidor del contrato D3).
 *  - No escribe settings de Android: `AdviceValidator` rechaza las claves de
 *    sistema y el catálogo cerrado es app-level. Aquí no hay `Settings.put*`.
 *  - No aplica nada si la directiva no es fresca, de otro dispositivo, alterada o
 *    incoherente: en ese caso se CONSERVA la última configuración app válida y se
 *    declara N/D con su motivo.
 *
 * El tamaño de respuesta está acotado (64 KiB) y el bucle respeta el TTL del
 * servidor: ni martillea ni deja caducar la directiva.
 */
class BrainClient(
    private val cfg: Config,
    private val master: QualityMaster?,
    private val deviceIdProvider: () -> String?,
    private val tokenProvider: () -> String?,
    private val clockUnix: () -> Long = { System.currentTimeMillis() / 1000L },
) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(3500, TimeUnit.MILLISECONDS)
        .readTimeout(6500, TimeUnit.MILLISECONDS)
        .retryOnConnectionFailure(false)
        .build()

    @Volatile private var job: Job? = null
    @Volatile private var failures = 0
    @Volatile private var lastHttp = 0
    @Volatile private var lastAtMs = 0L
    @Volatile private var polls = 0L

    fun start(scope: CoroutineScope) {
        if (job?.isActive == true) return
        job = scope.launch(Dispatchers.IO) {
            while (isActive) {
                val delayMs = try {
                    poll()
                } catch (t: Throwable) {
                    // Un fallo del cliente NUNCA afecta a la reproducción (autopista).
                    Log.w(TAG, "poll: ${t.javaClass.simpleName}: ${t.message}")
                    failures++
                    AdviceValidator.nextDelayMs(null, null, failures)
                }
                delay(delayMs)
            }
        }
    }

    fun stop() {
        job?.cancel()
        job = null
    }

    /** Un ciclo: pide, valida, entrega. Devuelve cuánto esperar antes del siguiente. */
    fun poll(): Long {
        polls++
        val token = tokenProvider()
        val deviceId = deviceIdProvider()
        if (token.isNullOrBlank() || deviceId.isNullOrBlank()) {
            QualityDirectiveStore.markNotAvailable("NOT_ENROLLED", 0)
            failures++
            return AdviceValidator.nextDelayMs(null, null, failures)
        }
        val qualityMaster = master
        if (qualityMaster == null) {
            QualityDirectiveStore.markNotAvailable("MASTER_INVALID", 0)
            failures++
            return AdviceValidator.nextDelayMs(null, null, failures)
        }
        val url = cfg.vpsBase.trimEnd('/') + PATH
        val request = Request.Builder()
            .url(url)
            .get()
            .header("Authorization", "Bearer $token")
            .header("X-APE-Device-ID", deviceId)
            .header("Accept", "application/json")
            .header("Cache-Control", "no-store")
            .build()
        lastAtMs = SystemClock.elapsedRealtime()
        var http = 0
        var body = ByteArray(0)
        try {
            client.newCall(request).execute().use { response ->
                http = response.code
                val stream = response.body?.byteStream()
                if (stream != null && http == 200) {
                    body = stream.readAtMost(MAX_BODY)
                }
            }
        } catch (t: Throwable) {
            lastHttp = 0
            AraStatus.qualityHttp = 0
            AraStatus.qualityAtMs = lastAtMs
            QualityDirectiveStore.markNotAvailable("UNREACHABLE", 0)
            failures++
            return AdviceValidator.nextDelayMs(null, null, failures)
        }
        lastHttp = http
        AraStatus.qualityHttp = http
        AraStatus.qualityAtMs = lastAtMs
        AraStatus.qualityPolls = polls

        val now = clockUnix()
        when (val verdict = AdviceValidator.validate(http, body, deviceId, now, qualityMaster)) {
            is AdviceValidator.Verdict.Fresh -> {
                failures = 0
                QualityDirectiveStore.apply(verdict.receipt, System.currentTimeMillis())
                AraStatus.qualityLastReceipt = receiptSummary(verdict.receipt)
                Log.i(TAG, "advice FRESH ${verdict.receipt.decision}/${verdict.receipt.reasonCode} " +
                    "claves=${verdict.receipt.settings.keys.sorted()} ttl=${verdict.receipt.ttlS}s " +
                    "ignoradas=${verdict.receipt.ignoredKeys.sorted()}")
                return AdviceValidator.nextDelayMs(
                    verdict.receipt.ttlS, verdict.receipt.remainingS(now), 0)
            }
            is AdviceValidator.Verdict.NoData -> {
                failures++
                QualityDirectiveStore.markNotAvailable(verdict.reason, verdict.http)
                Log.i(TAG, "advice N/D ${verdict.reason} (se conserva la ultima config app)")
                return AdviceValidator.nextDelayMs(null, null, failures)
            }
            is AdviceValidator.Verdict.Unavailable -> {
                failures++
                QualityDirectiveStore.markNotAvailable(verdict.why, http)
                return AdviceValidator.nextDelayMs(null, null, failures)
            }
            is AdviceValidator.Verdict.Refused -> {
                failures++
                QualityDirectiveStore.markNotAvailable("REFUSED_${verdict.why}", http)
                Log.w(TAG, "advice REFUSED ${verdict.why} (no se aplica nada)")
                return AdviceValidator.nextDelayMs(null, null, failures)
            }
        }
    }

    fun lastStatus(): Pair<Int, Long> = lastHttp to lastAtMs

    private fun receiptSummary(receipt: AdviceValidator.Receipt): String =
        "${receipt.decision}/${receipt.reasonCode} digest=${receipt.digest.take(12)} " +
            "dedupe=${receipt.dedupeKey?.take(12) ?: "N/D"} seen=${receipt.dedupeSeen} " +
            "expira=${receipt.expiresAtUnix}"

    private fun java.io.InputStream.readAtMost(limit: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buffer = ByteArray(8 * 1024)
        while (out.size() < limit) {
            val read = read(buffer, 0, minOf(buffer.size, limit - out.size()))
            if (read <= 0) break
            out.write(buffer, 0, read)
        }
        return out.toByteArray()
    }

    companion object {
        const val TAG = "ApeBrainClient"
        const val PATH = "/ape/ott/brain/advice"
        const val MAX_BODY = 65536
    }
}
