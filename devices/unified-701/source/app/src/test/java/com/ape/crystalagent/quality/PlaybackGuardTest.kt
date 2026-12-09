package com.ape.crystalagent.quality

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Guard de congelamiento: detecta, declara y deja recibo. Nunca actúa.
 *
 * El reloj se inyecta, así que estas pruebas no dependen del dispositivo ni de
 * esperas reales.
 */
class PlaybackGuardTest {

    private fun observed(
        state: String,
        positionMs: Long,
        bufferedMs: Long = 12_000L,
        error: String? = null,
        sessionSeq: Long = 1L,
        atMs: Long,
    ) = PlaybackGuard.Observed(state, positionMs, bufferedMs, error, sessionSeq, atMs)

    @Test
    fun freezeIsDetectedOnlyWithPublishedProgress() {
        val guard = PlaybackGuard()
        // Arranque: gracia, sin veredicto.
        assertNull(guard.observe(observed("PLAYING", 1_000L, atMs = 0L)))
        guard.observe(observed("PLAYING", 2_000L, atMs = 1_000L))
        // La posición deja de avanzar: se declara congelación tras freezeMs.
        assertNull(guard.observe(observed("PLAYING", 2_000L, atMs = 3_000L)))
        val receipt = guard.observe(observed("PLAYING", 2_000L, atMs = 5_500L))
        assertEquals("FREEZE", receipt!!.kind)
        assertEquals(PlaybackGuard.Verdict.FROZEN, receipt.verdict)
        assertTrue(receipt.detail.contains("congelada"))
        assertEquals(PlaybackGuard.Verdict.FROZEN, guard.verdict())
    }

    @Test
    fun oneReceiptPerEpisodeAndReArmsAfterProgress() {
        val guard = PlaybackGuard()
        guard.observe(observed("PLAYING", 1_000L, atMs = 0L))
        guard.observe(observed("PLAYING", 2_000L, atMs = 1_000L))
        val first = guard.observe(observed("PLAYING", 2_000L, atMs = 6_000L))
        assertEquals("FREEZE", first!!.kind)
        // Sigue congelado: no se repite el recibo del mismo episodio.
        assertNull(guard.observe(observed("PLAYING", 2_000L, atMs = 9_000L)))
        // Vuelve a progresar y se congela de nuevo: nuevo recibo.
        assertNull(guard.observe(observed("PLAYING", 3_000L, atMs = 10_000L)))
        val second = guard.observe(observed("PLAYING", 3_000L, atMs = 16_000L))
        assertEquals("FREEZE", second!!.kind)
        assertEquals(2, guard.receipts().size)
    }

    @Test
    fun pauseIsNotAFreeze() {
        val guard = PlaybackGuard()
        guard.observe(observed("PLAYING", 1_000L, atMs = 0L))
        assertNull(guard.observe(observed("PAUSED", 1_000L, atMs = 2_000L)))
        assertNull(guard.observe(observed("PAUSED", 1_000L, atMs = 30_000L)))
        assertEquals(PlaybackGuard.Verdict.PAUSED, guard.verdict())
        assertEquals(0, guard.receipts().size)
    }

    @Test
    fun withoutPublishedPositionNothingIsDeclared() {
        val guard = PlaybackGuard()
        assertNull(guard.observe(observed("PLAYING", -1L, atMs = 0L)))
        assertNull(guard.observe(observed("PLAYING", -1L, atMs = 60_000L)))
        assertEquals(0, guard.receipts().size)
    }

    @Test
    fun bufferingThatNeverLeavesLeavesAStallReceipt() {
        val guard = PlaybackGuard()
        guard.observe(observed("BUFFERING", 5_000L, atMs = 0L))
        assertNull(guard.observe(observed("BUFFERING", 5_000L, atMs = 5_000L)))
        val receipt = guard.observe(observed("BUFFERING", 5_000L, atMs = 13_000L))
        assertEquals("BUFFERING_STALL", receipt!!.kind)
        assertEquals(PlaybackGuard.Verdict.STALLED, receipt.verdict)
        assertEquals(1, guard.receipts().size)
    }

    @Test
    fun playerErrorIsLatchedOnce() {
        val guard = PlaybackGuard()
        guard.observe(observed("PLAYING", 1_000L, atMs = 0L))
        val receipt = guard.observe(observed("ERROR", -1L, error = "decoder init failed", atMs = 1_000L))
        assertEquals("PLAYER_ERROR", receipt!!.kind)
        assertEquals("decoder init failed", receipt.detail)
        assertNull(guard.observe(observed("ERROR", -1L, error = "decoder init failed", atMs = 2_000L)))
        assertEquals(1, guard.receipts().size)
    }

    @Test
    fun errorTextIsSanitizedBeforeItBecomesAReceipt() {
        val guard = PlaybackGuard()
        val receipt = guard.observe(observed("ERROR", -1L,
            error = "failed on https://provider.example/live/index.m3u8?token=abc", atMs = 0L))
        assertFalse(receipt!!.detail.contains("http"))
        assertTrue(receipt.detail.contains("[url]"))
    }

    @Test
    fun receiptsAreBounded() {
        val guard = PlaybackGuard(PlaybackGuard.GuardConfig(maxReceipts = 4))
        var t = 0L
        var session = 1L
        repeat(20) {
            guard.observe(observed("ERROR", -1L, error = "err $it", sessionSeq = session, atMs = t))
            t += 1_000L
            session++
        }
        assertEquals(4, guard.receipts().size)
        assertEquals(20L, guard.samples())
    }

    @Test
    fun disabledGuardStillClassifiesButEmitsNoReceipt() {
        val guard = PlaybackGuard(PlaybackGuard.GuardConfig(enabled = false))
        guard.observe(observed("PLAYING", 1_000L, atMs = 0L))
        guard.observe(observed("PLAYING", 2_000L, atMs = 1_000L))
        assertNull(guard.observe(observed("PLAYING", 2_000L, atMs = 8_000L)))
        assertEquals(0, guard.receipts().size)
        assertEquals(PlaybackGuard.Verdict.FROZEN, guard.verdict())
    }

    @Test
    fun directiveMovesTheGuardPolicyWithoutASecondStateMachine() {
        val guard = PlaybackGuard()
        guard.applyDirective(QualityDirective(
            state = QualityDirective.STATE_FRESH,
            guardEnabled = false,
            zapMaxAttempts = 0,
            zapWindowS = 5,
        ))
        assertFalse(guard.config.enabled)
        assertEquals(0, guard.config.recoveryBudget)
        assertEquals(5_000L, guard.config.recoveryWindowMs)
    }

    @Test
    fun recoveryBudgetIsDeclaredNotExecuted() {
        val guard = PlaybackGuard(PlaybackGuard.GuardConfig(recoveryBudget = 1))
        guard.observe(observed("PLAYING", 1_000L, atMs = 0L))
        guard.observe(observed("PLAYING", 2_000L, atMs = 1_000L))
        val first = guard.observe(observed("PLAYING", 2_000L, atMs = 6_000L))
        assertTrue(first!!.recoveryAllowed)
        assertEquals(1, first.attemptInWindow)
        // Nuevo episodio dentro de la ventana: el presupuesto ya está gastado.
        guard.observe(observed("PLAYING", 3_000L, atMs = 7_000L))
        val second = guard.observe(observed("PLAYING", 3_000L, atMs = 12_000L))
        assertFalse(second!!.recoveryAllowed)
        assertEquals(2, second.attemptInWindow)
        // El guard NUNCA ejecuta la recuperación: solo declara si está permitida.
        assertEquals(2, guard.receipts().size)
    }

    @Test
    fun factsCarryFreezeAndBufferWithoutInventingValues() {
        val guard = PlaybackGuard()
        guard.observe(observed("PLAYING", 1_000L, atMs = 0L))
        guard.observe(observed("PLAYING", 2_000L, atMs = 1_000L))
        guard.observe(observed("PLAYING", 2_000L, atMs = 6_000L))
        val frozen = guard.facts("PLAYING", 4_000L, true, 10667, "P3")
        assertEquals(true, frozen.member("player")!!.member("freeze")!!.asBoolean())
        assertEquals(4_000L, frozen.member("publication")!!.member("buffer_ms")!!.asLong())
        assertEquals(10667, frozen.member("buffer_floor_ms")!!.asInt())
        assertEquals("P3", frozen.member("profile")!!.member("id")!!.asString())

        val unknown = PlaybackGuard().facts("UNKNOWN", -1L, false, null, null)
        assertEquals(com.ape.crystalagent.Json.Null,
            unknown.member("publication")!!.member("buffer_ms"))
        assertNull(unknown.member("buffer_floor_ms"))
        assertNull(unknown.member("profile"))
    }

    /**
     * T5-B5 (reviewer t5): los hechos NO llevan reloj. Meter `at_unix` en `facts()`
     * cambiaba `facts_digest` y el digest del advice local cada segundo y rompía el
     * contrato "facts sin reloj" del cerebro. El instante vive en el advice (`atUnix`).
     */
    @Test
    fun factsHaveNoClockSoTheDigestIsStable() {
        val guard = PlaybackGuard()
        guard.observe(observed("PLAYING", 1_000L, atMs = 0L))
        guard.observe(observed("PLAYING", 2_000L, atMs = 1_000L))
        val first = guard.facts("PLAYING", 4_000L, true, 10667, "P3")
        val second = guard.facts("PLAYING", 4_000L, true, 10667, "P3")
        assertNull("los hechos no llevan at_unix", first.member("at_unix"))
        assertEquals(com.ape.crystalagent.CanonicalJson.write(first),
            com.ape.crystalagent.CanonicalJson.write(second))
        assertEquals(com.ape.crystalagent.CanonicalJson.sha256(first),
            com.ape.crystalagent.CanonicalJson.sha256(second))
    }

    @Test
    fun rateLimitedRecoveryWindowResetsAfterTheWindow() {
        val guard = PlaybackGuard(PlaybackGuard.GuardConfig(
            recoveryBudget = 1, recoveryWindowMs = 10_000L, freezeMs = 1_000L,
            startupGraceMs = 1_000L,
        ))
        guard.observe(observed("PLAYING", 1L, atMs = 0L))
        guard.observe(observed("PLAYING", 2L, atMs = 1_000L))
        val a = guard.observe(observed("PLAYING", 2L, atMs = 3_000L))!!
        assertTrue(a.recoveryAllowed)
        guard.observe(observed("PLAYING", 3L, atMs = 4_000L))
        val b = guard.observe(observed("PLAYING", 3L, atMs = 6_000L))!!
        assertFalse(b.recoveryAllowed)
        // Fuera de la ventana: el presupuesto vuelve.
        guard.observe(observed("PLAYING", 4L, atMs = 20_000L))
        val c = guard.observe(observed("PLAYING", 4L, atMs = 22_000L))!!
        assertTrue(c.recoveryAllowed)
    }
}
