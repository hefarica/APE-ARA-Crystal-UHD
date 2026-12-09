package com.ape.crystalagent.quality

import android.content.Context
import android.util.Log

/**
 * Carga del asset `quality-master.json` desde los assets de la APK.
 *
 * Fail-closed: si el asset no está, no es UTF-8 válido, no cumple el schema, no
 * cuadra con su `self_sha256` o no trae el catálogo cerrado, el máster es `null`
 * y todo lo que depende de él declara N/D. No hay tabla "de respaldo" inventada.
 */
object QualityMasterAsset {

    const val TAG = "ApeQualityMaster"

    @Volatile private var cached: QualityMaster? = null
    @Volatile private var attempted = false
    @Volatile private var reason: String = "not_loaded"

    fun load(context: Context): QualityMaster? {
        cached?.let { return it }
        if (attempted) return cached
        attempted = true
        return try {
            val bytes = context.assets.open(QualityMaster.ASSET).use { it.readBytes() }
            val master = QualityMaster.parse(bytes)
            if (master == null) {
                reason = "invalid"
                Log.e(TAG, "asset ${QualityMaster.ASSET} no valida (schema/digest/conteos)")
            } else {
                reason = "ok"
                Log.i(TAG, "asset ${QualityMaster.ASSET} v${master.version} " +
                    "perfiles=${master.profiles.size} self_sha256=${master.selfSha256.take(16)}")
            }
            cached = master
            master
        } catch (t: Throwable) {
            reason = "missing:${t.javaClass.simpleName}"
            Log.e(TAG, "asset ${QualityMaster.ASSET} ilegible: ${t.message}")
            cached = null
            null
        }
    }

    fun status(): String = reason

    /** Solo para pruebas: fuerza una recarga en el siguiente acceso. */
    internal fun invalidateForTest() {
        cached = null
        attempted = false
        reason = "not_loaded"
    }
}
