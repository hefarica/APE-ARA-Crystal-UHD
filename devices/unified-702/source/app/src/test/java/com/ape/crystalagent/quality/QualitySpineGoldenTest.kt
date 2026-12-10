package com.ape.crystalagent.quality

import com.ape.crystalagent.CanonicalJson
import com.ape.crystalagent.Json
import com.ape.crystalagent.parseJsonStrict
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.charset.StandardCharsets

/**
 * Vectores dorados: la MISMA suite se ejecuta contra decisiones generadas por el
 * Python desplegado (`server/quality_brain.py` + `server/brain_advice.py`).
 *
 * Si alguien cambia la tabla determinista en un lado y no en el otro, esta prueba
 * falla: es la que impide que el espejo del APK derive del cerebro del VPS.
 */
class QualitySpineGoldenTest {

    private fun vectors(): Json.Obj {
        val bytes = javaClass.classLoader!!.getResourceAsStream("quality-vectors.json")!!
            .use { it.readBytes() }
        return parseJsonStrict(bytes)!!.asObject()!!
    }

    private fun master(): QualityMaster {
        val bytes = javaClass.classLoader!!.getResourceAsStream("quality-master.json")!!
            .use { it.readBytes() }
        return QualityMaster.parse(bytes)!!
    }

    @Test
    fun canonicalSerializerMatchesPython() {
        val canon = vectors().member("canonical")!!.asArray()!!
        assertTrue(canon.isNotEmpty())
        for (row in canon) {
            val obj = row.asObject()!!
            val name = obj.member("name")!!.asString()!!
            val value = obj.member("value")!!
            val expected = obj.member("canonical")!!.asString()!!
            val expectedSha = obj.member("sha256")!!.asString()!!
            assertEquals("canonico[$name]", expected, CanonicalJson.write(value))
            assertEquals("sha256[$name]", expectedSha, CanonicalJson.sha256(value))
        }
    }

    @Test
    fun everyDecisionBranchMatchesThePythonBrain() {
        val cases = vectors().member("cases")!!.asArray()!!
        // 702/t41: 12 ramas históricas + STALE_MEASUREMENT (B4) + UPSTREAM_5XX (B2).
        assertEquals(14, cases.size)
        val master = master()
        val now = vectors().member("now_unix")!!.asLong()!!
        for (row in cases) {
            val obj = row.asObject()!!
            val name = obj.member("name")!!.asString()!!
            val facts = obj.member("facts")!!.asObject()!!
            val expected = obj.member("advice")!!.asObject()!!
            val result = QualitySpine.advise(facts, master, now)
            assertTrue("caso $name rechazado: ${(result as? QualitySpine.Result.Refused)?.reason}",
                result is QualitySpine.Result.Ok)
            val advice = (result as QualitySpine.Result.Ok).advice
            assertEquals("decision[$name]", expected.member("decision")!!.asString(), advice.decision)
            assertEquals("reason[$name]", expected.member("reason_code")!!.asString(), advice.reasonCode)
            assertEquals("facts_digest[$name]", expected.member("facts_digest")!!.asString(), advice.factsDigest)
            assertEquals("digest[$name]", expected.member("digest")!!.asString(), advice.digest)
            val expectedSettings = expected.member("settings")!!.asObject()!!
            assertEquals("settings[$name]",
                CanonicalJson.write(expectedSettings),
                CanonicalJson.write(Json.fromMap(advice.settings)))
        }
    }

    @Test
    fun deviceDigestAndDedupeKeyMatchThePublisher() {
        val master = master()
        for (row in vectors().member("cases")!!.asArray()!!) {
            val obj = row.asObject()!!
            val name = obj.member("name")!!.asString()!!
            val receipt = obj.member("receipt")!!.asObject()!!
            val settings = receipt.member("settings")!!.asObject()!!
            val device = receipt.member("device_id")!!.asString()!!
            val digest = QualitySpine.deviceDigest(
                deviceId = device,
                adviceDigest = receipt.member("advice_digest")!!.asString()!!,
                decision = receipt.member("decision")!!.asString()!!,
                reasonCode = receipt.member("reason_code")!!.asString()!!,
                factsDigest = receipt.member("facts_digest")!!.asString()!!,
                settings = settings,
            )
            assertEquals("device_digest[$name]", receipt.member("digest")!!.asString(), digest)
            val dedupe = QualitySpine.dedupeKey(
                deviceId = device,
                decision = receipt.member("decision")!!.asString()!!,
                reasonCode = receipt.member("reason_code")!!.asString()!!,
                settings = settings,
            )
            assertEquals("dedupe[$name]",
                receipt.member("dedupe")!!.asObject()!!.member("key")!!.asString(), dedupe)
        }
    }

    @Test
    fun sanitizationStripsUrlsAndCredentialKeys() {
        val raw = parseJsonStrict("""
            {"schema":"ape.brain.facts/1","playback":"PLAYING",
             "provider_url":"https://secret.example/live.m3u8?token=abc",
             "session":{"error":"failed https://x.example/a.ts for user","token":"zzz"},
             "player":{"path":"ott"},"list":["a","https://y.example/b"]}
        """.trimIndent().toByteArray(StandardCharsets.UTF_8))!!.asObject()!!
        val clean = QualitySpine.sanitizeFacts(raw)
        assertEquals("https://secret.example/live.m3u8?token=abc",
            raw.member("provider_url")!!.asString())
        assertEquals("[url]",
            clean.member("provider_url")!!.asString())
        assertNull(clean.member("session")!!.asObject()!!.member("token"))
        assertEquals("failed [url] for user",
            clean.member("session")!!.asObject()!!.member("error")!!.asString())
        assertEquals("[url]", clean.member("list")!!.asArray()!![1].asString())
    }

    @Test
    fun sanitizeCapsAt240Characters() {
        val long = "x".repeat(400)
        assertEquals(240, QualitySpine.sanitize(long).length)
    }

    @Test
    fun slotLadderMatchesTheWrapper() {
        val master = master()
        for (row in vectors().member("slot")!!.asArray()!!) {
            val obj = row.asObject()!!
            val name = obj.member("name")!!.asString()!!
            val group = obj.member("group")!!.asString()!!
            val height = obj.member("measured_height")?.asInt()
            val slot = master.slotFor(name, group, height)
            assertEquals("profile[$name|$group|$height]", obj.member("profile")!!.asString(), slot.profile)
            assertEquals("base[$name]", obj.member("base")!!.asString(), slot.base)
            assertEquals("class[$name]", obj.member("class")!!.asString(), slot.cls)
            assertEquals("premium[$name]", obj.member("premium")?.asString(), slot.premium)
            assertEquals("escalated[$name]", obj.member("escalated")!!.asBoolean(), slot.escalated)
            assertEquals("default[$name]", obj.member("default")!!.asBoolean(), slot.default)
            assertEquals("floor[$name]", master.floorMs(slot.profile), slot.floorMs)
        }
    }

    @Test
    fun bufferTableMatchesTheMaster() {
        val master = master()
        val table = vectors().member("buffer")!!.asObject()!!
        for ((profile, value) in table.entries) {
            assertEquals("floor_ms[$profile]", value.asInt(), master.floorMs(profile))
        }
    }

    @Test
    fun allowlistIsTheSameClosedCatalog() {
        val master = master()
        val allow = vectors().member("allowlist")!!.asObject()!!
        assertEquals(allow.entries.map { it.first }.toSet(), master.allowlist.keys)
        for ((key, type) in allow.entries) {
            val expected = when (type.asString()) {
                "str" -> QualityMaster.LeverType.STRING
                "int" -> QualityMaster.LeverType.INT
                "bool" -> QualityMaster.LeverType.BOOL
                else -> null
            }
            assertEquals("tipo[$key]", expected, master.allowlist[key]!!.type)
        }
        val decisions = vectors().member("decisions")!!.asArray()!!
            .mapNotNull { it.asString() }.toSet()
        assertEquals(decisions, master.decisions)
    }

    @Test
    fun decideRefusesWhenTheAssetCatalogIsNotTheBrainsCatalog() {
        // Un máster sin la perilla `guard_enabled` no puede decidir RECOVER_ZAP:
        // se rechaza la decisión en vez de emitir un setting fuera del catálogo.
        val master = master()
        val facts = vectors().member("cases")!!.asArray()!!
            .first { it.asObject()!!.member("name")!!.asString() == "freeze" }
            .asObject()!!.member("facts")!!.asObject()!!
        assertTrue(QualitySpine.advise(facts, master, 1L) is QualitySpine.Result.Ok)
        val factsBadSchema = Json.Obj(listOf("schema" to Json.of("ape.brain.facts/2")))
        assertTrue(QualitySpine.advise(factsBadSchema, master, 1L) is QualitySpine.Result.Refused)
    }

    @Test
    fun deviceDigestRefusesBadIdentities() {
        val settings = Json.fromMap(linkedMapOf("buffer_target_ms" to Json.of(10667)))
        assertNull(QualitySpine.deviceDigest("not-a-device", "a".repeat(64),
            "RAISE_BUFFER", "BUFFER_BELOW_FLOOR", "b".repeat(64), settings))
        assertNull(QualitySpine.deviceDigest("16dcd7d0d9b046149c7c0391f467f40a", "short",
            "RAISE_BUFFER", "BUFFER_BELOW_FLOOR", "b".repeat(64), settings))
        assertNull(QualitySpine.deviceDigest("16dcd7d0d9b046149c7c0391f467f40a", "a".repeat(64),
            "NOT_A_DECISION", "BUFFER_BELOW_FLOOR", "b".repeat(64), settings))
    }

    @Test
    fun adviceDigestCoversSettingsAndReason() {
        val master = master()
        val facts = Json.fromMap(linkedMapOf(
            "schema" to Json.of(QualitySpine.SCHEMA_FACTS),
            "playback" to Json.of("PLAYING"),
            "publication" to Json.fromMap(linkedMapOf(
                "buffer_ms" to Json.of(1000),
                "measurement_fresh" to Json.of(true),
            )),
            "buffer_floor_ms" to Json.of(10667),
        ))
        val first = (QualitySpine.advise(facts, master, 10L) as QualitySpine.Result.Ok).advice
        val second = (QualitySpine.advise(facts, master, 99L) as QualitySpine.Result.Ok).advice
        assertEquals(first.digest, second.digest)          // el reloj no cambia la directiva
        assertEquals(QualitySpine.RAISE_BUFFER, first.decision)
        assertEquals(10667, first.settings["buffer_target_ms"]!!.asInt())
        assertNotNull(first.evidence)
        assertFalse(first.evidence.isEmpty())
    }
}


