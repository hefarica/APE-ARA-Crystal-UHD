package com.ape.crystalagent.quality

import com.ape.crystalagent.Json
import com.ape.crystalagent.parseJsonStrict
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.charset.StandardCharsets

/**
 * El consumidor trata la respuesta como dato no confiable. Los negativos de esta
 * prueba salen del publicador real (`server/brain_advice.py`) y cada uno debe ser
 * rechazado por su motivo, no "porque sí": el mensaje dice cuál.
 */
class AdviceValidatorTest {

    private fun vectors(): Json.Obj =
        parseJsonStrict(javaClass.classLoader!!.getResourceAsStream("quality-vectors.json")!!
            .use { it.readBytes() })!!.asObject()!!

    private fun master(): QualityMaster =
        QualityMaster.parse(javaClass.classLoader!!.getResourceAsStream("quality-master.json")!!
            .use { it.readBytes() })!!

    private fun device(): String = "16dcd7d0d9b046149c7c0391f467f40a"

    private fun now(): Long = vectors().member("now_unix")!!.asLong()!!

    private fun bytes(value: Json): ByteArray =
        value.let { com.ape.crystalagent.CanonicalJson.write(it) }.toByteArray(StandardCharsets.UTF_8)

    private fun body(name: String): Json =
        vectors().member("cases")!!.asArray()!!
            .first { it.asObject()!!.member("name")!!.asString() == name }
            .asObject()!!.member("receipt")!!

    @Test
    fun freshReceiptIsAcceptedAndKeepsTheWholeProvenance() {
        val verdict = AdviceValidator.validate(200, bytes(body("raise_buffer")), device(), now(), master())
        assertTrue(verdict.toString(), verdict is AdviceValidator.Verdict.Fresh)
        val receipt = (verdict as AdviceValidator.Verdict.Fresh).receipt
        assertEquals("RAISE_BUFFER", receipt.decision)
        assertEquals("BUFFER_BELOW_FLOOR", receipt.reasonCode)
        assertEquals(10667, receipt.settings["buffer_target_ms"]!!.asInt())
        assertEquals(30, receipt.ttlS)
        assertEquals(1, receipt.dedupeSeen)
        assertEquals(false, receipt.dedupeRepeat)
        assertTrue(receipt.digest.matches(Regex("[a-f0-9]{64}")))
        assertTrue(receipt.dedupeKey!!.matches(Regex("[a-f0-9]{32}")))
        assertEquals("NOT_WRITTEN", receipt.policyDeltas)
        assertEquals(1, receipt.vppPhase)
        assertTrue(receipt.ignoredKeys.isEmpty())
    }

    @Test
    fun everyNegativeReceiptIsRefusedWithItsOwnReason() {
        val negatives = vectors().member("negatives")!!.asObject()!!
        // Cada negativo debe rechazarse por un motivo CONCRETO (no "porque sí").
        // `settings_tampered` cae primero en el rango del catálogo: el valor
        // inyectado (999999 ms) está fuera del máximo permitido, así que el
        // rechazo es por rango antes que por digest. Ambos son fail-closed.
        val expected = mapOf(
            "settings_tampered" to listOf("máximo", "rango"),
            "digest_tampered" to listOf("digest"),
            "foreign_device" to listOf("device_scope"),
            "expired" to listOf("expired"),
            "unknown_setting" to null,          // se ignora y se declara (contrato §4.4)
            "system_setting" to listOf("sistema"),
            "effect_claims_system_write" to listOf("effect.system_settings"),
            "scope_not_app_level" to listOf("settings_scope"),
            "wrong_schema" to listOf("schema"),
            "not_fresh" to listOf("state"),
        )
        assertEquals(expected.keys, negatives.entries.map { it.first }.toSet())
        for ((name, row) in negatives.entries) {
            val receipt = row.asObject()!!.member("receipt")!!
            val verdict = AdviceValidator.validate(200, bytes(receipt), device(), now(), master())
            val wanted = expected[name]
            when (wanted) {
                null -> {
                    // La clave desconocida se ignora y se declara; el resto se aplica.
                    assertTrue("$name -> $verdict", verdict is AdviceValidator.Verdict.Fresh)
                    val fresh = verdict as AdviceValidator.Verdict.Fresh
                    assertEquals(setOf("system_brightness"), fresh.receipt.ignoredKeys)
                    assertEquals(setOf("buffer_target_ms"), fresh.receipt.settings.keys)
                }
                else -> {
                    assertTrue("$name debe rechazarse, fue $verdict",
                        verdict is AdviceValidator.Verdict.Refused)
                    val why = (verdict as AdviceValidator.Verdict.Refused).why
                    assertTrue("$name motivo='$why' (se esperaba $wanted)",
                        wanted.any { why.contains(it, ignoreCase = true) })
                }
            }
        }
    }

    @Test
    fun noDataAndUnavailableAreDistinctFromRefused() {
        val nodata = """{"schema":"ape.brain.advice.nodata/1","state":"N/D","reason":"STALE"}"""
            .toByteArray(StandardCharsets.UTF_8)
        val stale = AdviceValidator.validate(404, nodata, device(), now(), master())
        assertTrue(stale is AdviceValidator.Verdict.NoData)
        assertEquals("STALE", (stale as AdviceValidator.Verdict.NoData).reason)

        val absent = AdviceValidator.validate(404, "Not found".toByteArray(StandardCharsets.UTF_8),
            device(), now(), master())
        assertTrue(absent is AdviceValidator.Verdict.NoData)
        assertEquals("NO_PUBLICATION", (absent as AdviceValidator.Verdict.NoData).reason)

        val down = AdviceValidator.validate(503, ByteArray(0), device(), now(), master())
        assertTrue(down is AdviceValidator.Verdict.Unavailable)
        assertEquals("HTTP_503", (down as AdviceValidator.Verdict.Unavailable).why)
    }

    @Test
    fun everyDecisionCaseInTheVectorsIsAccepted() {
        val cases = vectors().member("cases")!!.asArray()!!
        for (row in cases) {
            val obj = row.asObject()!!
            val name = obj.member("name")!!.asString()!!
            val verdict = AdviceValidator.validate(200, bytes(obj.member("receipt")!!), device(), now(), master())
            assertTrue("$name -> $verdict", verdict is AdviceValidator.Verdict.Fresh)
        }
    }

    @Test
    fun clockSkewIsBoundedAndDoesNotResurrectExpiredDirectives() {
        val body = bytes(body("raise_buffer"))
        // Reloj del dispositivo 4 s por DETRÁS del servidor: tolerado (mismo margen
        // de 5 s que aplica el publicador a issued_at).
        assertTrue(AdviceValidator.validate(200, body, device(), now() - 4, master())
            is AdviceValidator.Verdict.Fresh)
        // 6 s por detrás: para ese reloj la publicación aún no era válida.
        val ahead = AdviceValidator.validate(200, body, device(), now() - 6, master())
        assertTrue(ahead.toString(), ahead is AdviceValidator.Verdict.Refused)
        assertEquals("issued_in_future", (ahead as AdviceValidator.Verdict.Refused).why)
        // Un segundo después de caducar NO se resucita: la caducidad es estricta.
        val expired = AdviceValidator.validate(200, body, device(), now() + 31, master())
        assertTrue(expired is AdviceValidator.Verdict.Refused)
        assertEquals("expired", (expired as AdviceValidator.Verdict.Refused).why)
    }

    @Test
    fun truncatedOrNonUtf8BodiesAreRefused() {
        val body = bytes(body("raise_buffer"))
        assertTrue(AdviceValidator.validate(200, body.copyOf(body.size - 10), device(), now(), master())
            is AdviceValidator.Verdict.Refused)
        assertTrue(AdviceValidator.validate(200, byteArrayOf(0xC3.toByte(), 0x28), device(), now(), master())
            is AdviceValidator.Verdict.Refused)
    }

    @Test
    fun scheduleRespectsTheServerTtlAndBacksOffWhenThereIsNoDirective() {
        // TTL 30 s sin restante conocido: se consulta en 30 s como máximo.
        assertEquals(30_000L, AdviceValidator.nextDelayMs(30, null, 0))
        // Renovación al 80 % del restante, nunca por debajo del mínimo.
        assertEquals(8_000L, AdviceValidator.nextDelayMs(30, 10, 0))
        assertEquals(5_000L, AdviceValidator.nextDelayMs(30, 1, 0))
        // TTL corto (5 s) no baja del mínimo de cortesía.
        assertEquals(5_000L, AdviceValidator.nextDelayMs(5, null, 0))
        // Sin publicación: backoff acotado y con techo.
        assertEquals(5_000L, AdviceValidator.nextDelayMs(null, null, 0))
        assertEquals(10_000L, AdviceValidator.nextDelayMs(null, null, 1))
        assertEquals(30_000L, AdviceValidator.nextDelayMs(null, null, 9))
    }
}
