package com.ape.crystalagent.quality

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.charset.StandardCharsets

/**
 * El asset es la médula que la APK lleva dentro: si no valida, no se aplica nada.
 * Estas pruebas fijan los conteos del Maestro integrado, el piso de búfer por
 * perfil (el MISMO número que usa el cerebro) y el fail-closed ante manipulación.
 */
class QualityMasterTest {

    private fun assetBytes(): ByteArray =
        javaClass.classLoader!!.getResourceAsStream("quality-master.json")!!.use { it.readBytes() }

    @Test
    fun assetValidatesAndCarriesTheWholeMedulla() {
        val bytes = assetBytes()
        val master = QualityMaster.parse(bytes)
        assertNotNull("el asset debe validar", master)
        master!!
        assertEquals(QualityMaster.SCHEMA, master.schema)
        assertEquals(12, master.profiles.size)
        assertEquals(84, master.profiles.sumOf { it.stages.size })
        assertEquals(9, master.allowlist.size)
        assertEquals(12, master.decisions.size)
        assertEquals(3840 to 2160, master.playerCap)
        assertTrue(master.neverUpscale)
        assertEquals(60, master.appFloorPct)
        assertTrue(QualityMaster.verifySelfDigest(bytes))
    }

    @Test
    fun profilesCarryTrackFpsAndStages() {
        val master = QualityMaster.parse(assetBytes())!!
        val p0 = master.byId["P0"]!!
        assertEquals("7680x4320", p0.track)
        assertEquals(30, p0.fps)
        assertEquals(7, p0.stages.size)
        assertTrue(p0.stages[0].filter.isNotEmpty())
        val p3 = master.byId["P3"]!!
        assertEquals("1920x1080", p3.track)
        assertEquals(60, p3.fps)
        // Los `.5` existen y son 6K, pero nunca se autoseleccionan.
        assertEquals("5760x3240", master.byId["P0.5"]!!.track)
    }

    @Test
    fun bufferFloorIsTheSameNumberTheBrainUses() {
        val master = QualityMaster.parse(assetBytes())!!
        // Medido en el maestro APE-Fusion: settings.playerBuffer de cada perfil.
        assertEquals(25333, master.floorMs("P0"))
        assertEquals(16000, master.floorMs("P1"))
        assertEquals(10667, master.floorMs("P3"))
        assertEquals(6667, master.floorMs("P5"))
        // Un perfil inexistente NO tiene piso inventado.
        assertNull(master.floorMs("P9"))
    }

    @Test
    fun anyMutationBreaksTheSelfDigest() {
        val text = String(assetBytes(), StandardCharsets.UTF_8)
        val mutated = text.replaceFirst("\"app_floor_pct\": 60", "\"app_floor_pct\": 61")
        assertTrue("la mutación debe cambiar el texto", mutated != text)
        assertNull(QualityMaster.parse(mutated.toByteArray(StandardCharsets.UTF_8)))
        assertFalse(QualityMaster.verifySelfDigest(mutated.toByteArray(StandardCharsets.UTF_8)))
    }

    @Test
    fun systemKeysAreDetectedAsSystem() {
        val master = QualityMaster.parse(assetBytes())!!
        assertTrue(master.isSystemKey("hdr_conversion_mode"))
        assertTrue(master.isSystemKey("match_content_frame_rate"))
        assertTrue(master.isSystemKey("pq_sharpness_enable"))
        assertTrue(master.isSystemKey("ai_sr_level"))
        assertTrue(master.isSystemKey("aisr_enable"))
        assertTrue(master.isSystemKey("aipq_enable"))
        assertTrue(master.isSystemKey("com.amazon.tv.picture_mode"))
        assertFalse(master.isSystemKey("buffer_target_ms"))
        assertFalse(master.isSystemKey("profile_id"))
    }

    @Test
    fun leverMappingDeclaresTheExistingConsumerAndNeverSystemSettings() {
        val master = QualityMaster.parse(assetBytes())!!
        assertEquals(master.allowlist.keys, master.leverMapping.keys)
        for ((key, mapping) in master.leverMapping) {
            assertEquals("perilla $key sin consumidor app-level", false,
                mapping.member("system_settings")?.asBoolean())
            assertEquals("perilla $key fuera de la superficie app", "app",
                mapping.member("surface")?.asString())
            assertTrue("perilla $key sin componente", !mapping.member("component")?.asString().isNullOrBlank())
        }
    }

    @Test
    fun wiredLeversAreExactlyTheOnesThisBuildApplies() {
        val master = QualityMaster.parse(assetBytes())!!
        // Lo que la 700 mueve de verdad: bufer (PlaybackPolicy→ApePlayer/BitrateGuard),
        // guard (watchdog), presupuesto/vetana de recuperacion y el perfil como
        // entrada del calculo local. El resto se declara y se expone en el panel.
        assertEquals(setOf("buffer_target_ms", "guard_enabled", "profile_id",
            "zap_max_attempts", "zap_window_s"), master.liveLevers)
        assertEquals(setOf("osd_state", "player_hint", "retry_attempts", "retry_backoff_ms"),
            master.declaredLevers)
    }

    @Test
    fun deliveryDoctrineIsCarriedByTheMedulla() {
        val master = QualityMaster.parse(assetBytes())!!
        // Directiva v1.3 + A5/t7: el filtro no se entrega por etiqueta de OTT.
        assertEquals("not_applied", master.filters)
        assertEquals(false, master.videoFilterEmitted)
        assertTrue(master.stagesAreReference)
        assertEquals(1, master.deliveryVppPhase)
    }

    @Test
    fun checkSettingsEnforcesTheClosedCatalog() {
        val master = QualityMaster.parse(assetBytes())!!
        val ok = master.checkSettings(com.ape.crystalagent.Json.fromMap(linkedMapOf(
            "buffer_target_ms" to com.ape.crystalagent.Json.of(10667),
            "guard_enabled" to com.ape.crystalagent.Json.of(true),
            "profile_id" to com.ape.crystalagent.Json.of("P3"),
        )))
        assertTrue(ok.problem ?: "", ok.ok)
        assertEquals(3, ok.values.size)

        val system = master.checkSettings(com.ape.crystalagent.Json.fromMap(linkedMapOf(
            "hdr_conversion_mode" to com.ape.crystalagent.Json.of("auto"),
        )))
        assertFalse(system.ok)
        assertTrue(system.problem!!.contains("sistema"))

        val unknown = master.checkSettings(com.ape.crystalagent.Json.fromMap(linkedMapOf(
            "buffer_target_ms" to com.ape.crystalagent.Json.of(9000),
            "system_brightness" to com.ape.crystalagent.Json.of(5),
        )))
        assertTrue(unknown.ok)
        assertEquals(setOf("system_brightness"), unknown.ignored)

        val outOfRange = master.checkSettings(com.ape.crystalagent.Json.fromMap(linkedMapOf(
            "retry_attempts" to com.ape.crystalagent.Json.of(99),
        )))
        assertFalse(outOfRange.ok)

        val badProfile = master.checkSettings(com.ape.crystalagent.Json.fromMap(linkedMapOf(
            "profile_id" to com.ape.crystalagent.Json.of("P9"),
        )))
        assertFalse(badProfile.ok)
    }

    @Test
    fun missingAssetBytesAreRejectedInsteadOfDefaulted() {
        assertNull(QualityMaster.parse(ByteArray(0)))
        assertNull(QualityMaster.parse("{}".toByteArray(StandardCharsets.UTF_8)))
        assertFalse(QualityMaster.verifySelfDigest("{\"integrity\":{}}".toByteArray(StandardCharsets.UTF_8)))
    }
}
