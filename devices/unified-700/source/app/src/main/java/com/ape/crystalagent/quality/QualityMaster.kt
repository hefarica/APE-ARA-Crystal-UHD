package com.ape.crystalagent.quality

import com.ape.crystalagent.CanonicalJson
import com.ape.crystalagent.Json
import com.ape.crystalagent.parseJsonStrict

/**
 * `quality-master.json` — la médula compacta que la APK 700 lleva dentro.
 *
 * QUÉ ES
 * ------
 * El asset se genera con `devices/unified-700/make-quality-master.py` desde las
 * fuentes que ya son SSOT en el repositorio: el Maestro integrado (12 perfiles /
 * 84 etapas / 60 celdas / 13 normas), la tabla de slots del envoltorio real
 * (`server/channel_master.py`), el piso de buffer por perfil del maestro
 * APE-Fusion (`settings.playerBuffer`, el MISMO número que usa el cerebro) y el
 * catálogo cerrado de perillas (`server/quality_brain.py`).
 *
 * QUÉ NO ES
 * ---------
 * No es un segundo cerebro: no decide. Es la tabla de referencia que el espejo
 * determinista ([QualitySpine]) y el consumidor ([AdviceValidator]) consultan.
 * Si el asset no valida (schema, conteos, digest propio, perillas) el objeto no
 * existe y todo lo que dependa de él declara N/D: no hay valores por defecto
 * inventados.
 *
 * INTEGRIDAD: `integrity.self_sha256` se recalcula con el canónico compartido
 * ([CanonicalJson]) sustituyendo ese mismo campo por "" — el mismo algoritmo del
 * `HomologationValidator`, reutilizado en vez de duplicado.
 */
class QualityMaster private constructor(private val root: Json.Obj, val selfSha256: String) {

    val version: String = root.member("version")?.asString().orEmpty()
    val schema: String = root.member("schema")?.asString().orEmpty()

    val profiles: List<Profile> = buildProfiles()
    val byId: Map<String, Profile> = profiles.associateBy { it.id }

    val decisions: Set<String> = root.member("levers")?.member("decisions")
        ?.asArray()?.mapNotNull { it.asString() }?.toSet() ?: emptySet()

    val allowlist: Map<String, LeverSpec> = buildAllowlist()
    val forbiddenSystem: List<String> = root.member("levers")?.member("forbidden_system")
        ?.asArray()?.mapNotNull { it.asString() } ?: emptyList()
    val leverMapping: Map<String, Json.Obj> = buildMapping()

    /** Perillas que la APK 700 YA mueve en el dispositivo. */
    val liveLevers: Set<String> =
        leverMapping.filterValues { it.member("wired")?.asString() == "live" }.keys

    /** Perillas que solo se declaran y se exponen en el panel (deuda explícita). */
    val declaredLevers: Set<String> =
        leverMapping.filterValues { it.member("wired")?.asString() == "declared" }.keys

    val playerCap: Pair<Int, Int> = run {
        val cap = root.member("player")?.member("cap")?.member("ott")?.asArray()
        val width = cap?.getOrNull(0)?.asInt() ?: 0
        val height = cap?.getOrNull(1)?.asInt() ?: 0
        width to height
    }

    val neverUpscale: Boolean = root.member("player")?.member("never_upscale")?.asBoolean() == true
    val appFloorPct: Int = root.member("buffer")?.member("app_floor_pct")?.asInt() ?: -1

    /**
     * Doctrina de entrega (directiva v1.3 + hallazgo A5/t7): las etapas del LAB
     * son plantilla de referencia y NUNCA se declaran aplicadas. El parser de OTT
     * ignora `video-filter` (lista blanca de 4 claves EXTVLCOPT) y `#KODIPROP`
     * está cerrado, así que la APK 700 no emite la etiqueta ni la declara.
     */
    val filters: String = root.member("delivery")?.member("filters")?.asString().orEmpty()
    val videoFilterEmitted: Boolean =
        root.member("delivery")?.member("video_filter_emitted")?.asBoolean() == true
    val stagesAreReference: Boolean =
        root.member("delivery")?.member("stages_are_reference")?.asBoolean() == true
    val deliveryVppPhase: Int = root.member("delivery")?.member("vpp_phase")?.asInt() ?: -1

    val premiumTokens: List<String> = root.member("slot")?.member("premium_tokens")
        ?.asArray()?.mapNotNull { it.asString() } ?: emptyList()

    private val slotRules: List<SlotRule> = root.member("slot")?.member("rules")?.asArray()
        ?.mapNotNull { row ->
            val items = row.asArray() ?: return@mapNotNull null
            if (items.size != 3) return@mapNotNull null
            val pattern = items[0].asString() ?: return@mapNotNull null
            val profile = items[1].asString() ?: return@mapNotNull null
            val label = items[2].asString() ?: return@mapNotNull null
            SlotRule(Regex(pattern, RegexOption.IGNORE_CASE), profile, label)
        } ?: emptyList()

    private val escalation: Map<String, String> = root.member("slot")?.member("escalation")
        ?.asObject()?.entries?.mapNotNull { (key, value) ->
            val target = value.asString() ?: return@mapNotNull null
            key to target
        }?.toMap() ?: emptyMap()

    private val heightSlot: List<HeightSlot> = root.member("slot")?.member("height_slot")
        ?.asArray()?.mapNotNull { row ->
            val items = row.asArray() ?: return@mapNotNull null
            if (items.size != 3) return@mapNotNull null
            HeightSlot(items[0].asInt() ?: return@mapNotNull null,
                items[1].asString() ?: return@mapNotNull null,
                items[2].asString() ?: return@mapNotNull null)
        } ?: emptyList()

    val defaultProfile: String = root.member("slot")?.member("default")?.asString() ?: ""

    private val premiumRegex: Regex? =
        if (premiumTokens.isEmpty()) null else Regex(
            "\\b(" + premiumTokens.joinToString("|") { Regex.escape(it) } + ")\\b",
            RegexOption.IGNORE_CASE)

    data class Stage(val stage: String, val role: String, val filter: String)

    data class Profile(
        val id: String,
        val name: String,
        val cls: String,
        val width: Int,
        val height: Int,
        val fps: Int,
        val threshold: Double,
        val stages: List<Stage>,
    ) {
        val track: String get() = "${width}x$height"
    }

    /** Tipo de perilla tal como lo declara el catálogo del cerebro. */
    enum class LeverType { STRING, INT, BOOL }

    data class LeverSpec(
        val name: String,
        val type: LeverType,
        val min: Int?,
        val max: Int?,
        val regex: Regex?,
    )

    data class SlotRule(val pattern: Regex, val profile: String, val label: String)
    data class HeightSlot(val minHeight: Int, val profile: String, val label: String)

    /** Resultado del slot determinista para un canal sintonizado. */
    data class Slot(
        val profile: String,
        val base: String,
        val cls: String,
        val rule: String?,
        val premium: String?,
        val escalated: Boolean,
        val measuredHeight: Int?,
        val default: Boolean,
        val floorMs: Int?,
    )

    /** Piso de buffer determinista del perfil: `settings.playerBuffer` del maestro. */
    fun floorMs(profileId: String): Int? =
        root.member("buffer")?.member("by_profile")?.member(profileId)
            ?.member("floor_ms")?.asInt()?.takeIf { it > 0 }

    fun bufferTargetMs(profileId: String): Int? =
        root.member("buffer")?.member("by_profile")?.member(profileId)
            ?.member("target_ms")?.asInt()?.takeIf { it > 0 }

    /**
     * Slot determinista del canal — espejo de `channel_master.resolve_profile`.
     *
     * La altura MEDIDA del manifiesto manda sobre el nombre; si no hay medida se
     * busca en "<nombre> <grupo>" con `\b`, en este orden: 8K/4320 → 4K/UHD/2160
     * → FHD/1080 → HD/720 → SD/480/360/240. Un token premium (DAZN, ESPN, SKY…)
     * sube un escalón. Los perfiles `.5` son elección explícita y no se
     * autoseleccionan nunca. Sin coincidencia: P3 y se declara `default=true`.
     */
    fun slotFor(name: String, group: String, measuredHeight: Int? = null): Slot {
        val text = "$name $group"
        val premium = premiumRegex?.find(text)?.groupValues?.getOrNull(1)?.uppercase()
        val base: String
        val cls: String
        val rule: String?
        val isDefault: Boolean
        if (measuredHeight != null && measuredHeight > 0) {
            val hit = heightSlot.firstOrNull { measuredHeight >= it.minHeight }
            base = hit?.profile ?: defaultProfile
            cls = hit?.label ?: "sin_coincidencia"
            rule = "measured:${measuredHeight}p"
            isDefault = false
        } else {
            val hit = slotRules.firstOrNull { it.pattern.containsMatchIn(text) }
            base = hit?.profile ?: defaultProfile
            cls = hit?.label ?: "sin_coincidencia"
            rule = hit?.pattern?.pattern
            isDefault = hit == null
        }
        val escalated = premium != null && escalation[base] != null && escalation[base] != base
        val final = if (escalated) escalation.getValue(base) else base
        return Slot(
            profile = final,
            base = base,
            cls = cls,
            rule = rule,
            premium = premium,
            escalated = escalated,
            measuredHeight = measuredHeight?.takeIf { it > 0 },
            default = isDefault,
            floorMs = floorMs(final),
        )
    }

    /** ¿La clave es del espacio de sistema Android/PQ que el cerebro nunca publica? */
    fun isSystemKey(key: String): Boolean {
        for (pattern in forbiddenSystem) {
            if (pattern.endsWith("*")) {
                if (key.startsWith(pattern.dropLast(1))) return true
            } else if (key == pattern) {
                return true
            }
            // `pq_*` también cubre `pq_sharpness_enable` sin comodín explícito.
            if (pattern == "com.amazon.tv.*" && key.startsWith("com.amazon.tv.")) return true
        }
        return false
    }

    /** Validación de un objeto `settings` contra el catálogo cerrado. */
    data class SettingsCheck(
        val ok: Boolean,
        val values: Map<String, Json>,
        val ignored: Set<String>,
        val problem: String?,
    )

    fun checkSettings(settings: Json.Obj?): SettingsCheck {
        if (settings == null) return SettingsCheck(false, emptyMap(), emptySet(), "settings ausente")
        val accepted = LinkedHashMap<String, Json>()
        val ignored = LinkedHashSet<String>()
        for ((key, value) in settings.entries) {
            if (isSystemKey(key)) return SettingsCheck(false, accepted, ignored, "clave de sistema: $key")
            val spec = allowlist[key]
            if (spec == null) {
                // Contrato §4.4: una clave que la app no conoce se ignora y se declara.
                ignored.add(key)
                continue
            }
            when (spec.type) {
                LeverType.BOOL -> if (value.asBoolean() == null) {
                    return SettingsCheck(false, accepted, ignored, "$key no es booleano")
                }
                LeverType.INT -> {
                    val n = value.asInt()
                        ?: return SettingsCheck(false, accepted, ignored, "$key no es entero")
                    if (spec.min != null && n < spec.min) {
                        return SettingsCheck(false, accepted, ignored, "$key por debajo del mínimo")
                    }
                    if (spec.max != null && n > spec.max) {
                        return SettingsCheck(false, accepted, ignored, "$key por encima del máximo")
                    }
                }
                LeverType.STRING -> {
                    val text = value.asString()
                        ?: return SettingsCheck(false, accepted, ignored, "$key no es cadena")
                    val pattern = spec.regex
                    if (pattern != null && !pattern.matches(text)) {
                        return SettingsCheck(false, accepted, ignored, "$key no casa con ${pattern.pattern}")
                    }
                }
            }
            accepted[key] = value
        }
        return SettingsCheck(true, accepted, ignored, null)
    }

    private fun buildProfiles(): List<Profile> {
        val rows = root.member("profiles")?.asArray() ?: return emptyList()
        return rows.mapNotNull { row ->
            val obj = row.asObject() ?: return@mapNotNull null
            val id = obj.member("id")?.asString() ?: return@mapNotNull null
            val track = obj.member("track")?.asString() ?: return@mapNotNull null
            val match = Regex("^(\\d{2,4})x(\\d{2,4})$").find(track) ?: return@mapNotNull null
            val stages = obj.member("stages")?.asArray()?.mapNotNull { stage ->
                val so = stage.asObject() ?: return@mapNotNull null
                Stage(
                    stage = so.member("stage")?.asString() ?: "",
                    role = so.member("role")?.asString() ?: "",
                    filter = so.member("filter")?.asString() ?: "",
                )
            } ?: emptyList()
            Profile(
                id = id,
                name = obj.member("name")?.asString() ?: "",
                cls = obj.member("class")?.asString() ?: "",
                width = match.groupValues[1].toInt(),
                height = match.groupValues[2].toInt(),
                fps = obj.member("fps")?.asInt() ?: 0,
                threshold = obj.member("threshold")?.asDouble() ?: 0.0,
                stages = stages,
            )
        }
    }

    private fun buildAllowlist(): Map<String, LeverSpec> {
        val obj = root.member("levers")?.member("allowlist")?.asObject() ?: return emptyMap()
        return obj.entries.mapNotNull { (key, value) ->
            val spec = value.asObject() ?: return@mapNotNull null
            val type = when (spec.member("type")?.asString()) {
                "string" -> LeverType.STRING
                "int" -> LeverType.INT
                "bool" -> LeverType.BOOL
                else -> return@mapNotNull null
            }
            val regex = spec.member("regex")?.asString()?.let { runCatching { Regex(it) }.getOrNull() }
            key to LeverSpec(key, type, spec.member("min")?.asInt(), spec.member("max")?.asInt(), regex)
        }.toMap()
    }

    private fun buildMapping(): Map<String, Json.Obj> {
        val obj = root.member("levers")?.member("mapping")?.asObject() ?: return emptyMap()
        return obj.entries.mapNotNull { (key, value) ->
            val spec = value.asObject() ?: return@mapNotNull null
            key to spec
        }.toMap()
    }

    companion object {
        const val SCHEMA = "ape.quality.master/1"
        const val ASSET = "quality-master.json"
        const val SELF_PATH = "integrity.self_sha256"
        const val EXPECTED_PROFILES = 12
        const val EXPECTED_STAGES = 84
        const val EXPECTED_CANVAS_CELLS = 60
        const val EXPECTED_NORMS = 13
        const val LEVER_COUNT = 9

        /**
         * Valida el asset y devuelve el objeto, o null. Fail-closed: cualquier
         * desviación (schema, conteos, digest, perillas, mapeo) invalida el asset
         * en vez de aplicar una tabla a medias.
         */
        fun parse(bytes: ByteArray): QualityMaster? {
            val root = parseJsonStrict(bytes)?.asObject() ?: return null
            if (root.member("schema")?.asString() != SCHEMA) return null
            val integrity = root.member("integrity")?.asObject() ?: return null
            val declared = integrity.member("self_sha256")?.asString() ?: return null
            if (!declared.matches(Regex("^[0-9a-f]{64}$"))) return null
            if (CanonicalJson.sha256(root, setOf(SELF_PATH)) != declared) return null
            val master = QualityMaster(root, declared)
            if (!master.internallyConsistent()) return null
            return master
        }

        /** Verifica un asset ya serializado contra el `self_sha256` que declara. */
        fun verifySelfDigest(bytes: ByteArray): Boolean {
            val root = parseJsonStrict(bytes)?.asObject() ?: return false
            val declared = root.member("integrity")?.member("self_sha256")?.asString() ?: return false
            return CanonicalJson.sha256(root, setOf(SELF_PATH)) == declared
        }
    }

    private fun internallyConsistent(): Boolean {
        if (profiles.size != EXPECTED_PROFILES) return false
        if (profiles.sumOf { it.stages.size } != EXPECTED_STAGES) return false
        if (profiles.any { it.width <= 0 || it.height <= 0 }) return false
        if (allowlist.size != LEVER_COUNT) return false
        // Toda perilla publicable tiene consumidor declarado y ninguno escribe sistema.
        if (leverMapping.keys != allowlist.keys) return false
        if (leverMapping.values.any { it.member("system_settings")?.asBoolean() != false }) return false
        if (leverMapping.values.any { it.member("surface")?.asString() != "app" }) return false
        // Toda perilla declara si está cableada (live) o solo declarada (declared).
        if (leverMapping.values.any {
                it.member("wired")?.asString() !in setOf("live", "declared")
            }) return false
        if (liveLevers.intersect(declaredLevers).isNotEmpty()) return false
        if (liveLevers.union(declaredLevers) != allowlist.keys) return false
        if (decisions.isEmpty()) return false
        if (slotRules.size != 5) return false
        if (heightSlot.isEmpty() || escalation.isEmpty() || premiumTokens.isEmpty()) return false
        if (defaultProfile.isEmpty()) return false
        if (!neverUpscale) return false
        if (playerCap.first != 3840 || playerCap.second != 2160) return false
        if (appFloorPct != 60) return false
        // Doctrina de entrega: el filtro NO se entrega por etiqueta de OTT.
        if (filters != "not_applied") return false
        if (videoFilterEmitted) return false
        if (!stagesAreReference) return false
        if (deliveryVppPhase != 1) return false
        val counts = root.member("counts")?.asObject() ?: return false
        if (counts.member("canvas_cells")?.asInt() != EXPECTED_CANVAS_CELLS) return false
        if (counts.member("norms")?.asInt() != EXPECTED_NORMS) return false
        if (profiles.any { floorMs(it.id) == null }) return false
        // Los `.5` existen y no son autoseleccionables: ninguno aparece en la tabla de slots.
        if (slotRules.any { it.profile.endsWith(".5") } || heightSlot.any { it.profile.endsWith(".5") }) {
            return false
        }
        return true
    }
}
