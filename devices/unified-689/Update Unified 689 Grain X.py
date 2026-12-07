"""APE Unified 688 -> 689: authenticated, observation-only GRAIN-X control readback."""
from pathlib import Path
import sys
root=Path(sys.argv[1]);k=root/'app/src/main/java/com/ape/crystalagent'
def edit(p,a,b):
    t=p.read_text(encoding='utf-8')
    if t.count(a)!=1:raise ValueError('unexpected base '+p.name+' '+a[:70])
    p.write_text(t.replace(a,b),encoding='utf-8')
edit(root/'app/build.gradle.kts','versionCode = 688','versionCode = 689')
edit(root/'app/build.gradle.kts','versionName = "3.13.1-scot-compatible-688"','versionName = "3.13.2-grain-x-689"')
(k/'GrainXReadback.kt').write_text(r'''package com.ape.crystalagent

import android.content.Context
import android.os.SystemClock
import android.util.Log
import org.json.JSONObject
import java.net.URL
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.ssl.HttpsURLConnection

/** API configuration receipt only: never changes OTT or reports filters as applied. */
internal object GrainXReadback {
    private const val ENDPOINT = "https://iptv-ape.duckdns.org/ape/ott/grain/config"
    private val worker=Executors.newSingleThreadExecutor()
    private val busy=AtomicBoolean(false)
    private val profiles=(0..5).flatMap { listOf("P"+it,"P"+it+".5") }.toSet()
    @Volatile private var lastAttempt=-60000L
    @Volatile private var receivedAt=-1L
    @Volatile private var detail="esperando API"
    val summary: String get()=if(receivedAt>=0&&SystemClock.elapsedRealtime()-receivedAt>120000L)
        "configuracion vencida; filtros OTT sin verificar" else detail
    fun refresh(context:Context,force:Boolean=false) {
        val app=context.applicationContext
        val prefs=app.getSharedPreferences("ott_companion",Context.MODE_PRIVATE)
        val token=prefs.getString("feedback_token","")?:""
        if(!token.matches(Regex("[A-Za-z0-9_-]{32,128}"))) {
            detail="sin credencial APE";receivedAt=-1L;return
        }
        val now=SystemClock.elapsedRealtime()
        if(!force&&now-lastAttempt<60000L)return
        if(!busy.compareAndSet(false,true))return
        lastAttempt=now
        worker.execute {
            try {
                val c=URL(ENDPOINT).openConnection() as HttpsURLConnection
                val data=try {
                    c.connectTimeout=3000;c.readTimeout=5000;c.instanceFollowRedirects=false
                    c.setRequestProperty("Authorization","Bearer "+token)
                    c.setRequestProperty("Accept","application/json")
                    require(c.responseCode==200)
                    c.inputStream.use { input ->
                        val b=ByteArray(4096);val out=java.io.ByteArrayOutputStream()
                        while(true){val n=input.read(b);if(n<0)break;require(out.size()+n<=65536);out.write(b,0,n)}
                        JSONObject(out.toString("UTF-8"))
                    }
                } finally { c.disconnect() }
                require(data.getString("schema")=="ape.grain.profiles/1")
                val revision=data.getString("commit")
                require(revision.matches(Regex("[a-f0-9]{40}")))
                val doc=data.getJSONObject("profiles")
                require(data.getInt("profile_count")==12&&doc.keys().asSequence().toSet()==profiles)
                val classes=setOf("G0_clean","G1_light","G2_heavy","G3_upscale")
                for(id in profiles) {
                    val row=doc.getJSONObject(id);require(row.getString("id")==id)
                    val g=row.getJSONObject("grain")
                    require(g.getString("class") in classes&&g.getJSONObject("sharpen").getString("filter")=="cas")
                    require(g.getDouble("bpp_floor") in 0.045..0.075)
                    require(g.getString("chain").length in 20..2048)
                }
                require(prefs.getString("feedback_token","")==token)
                receivedAt=SystemClock.elapsedRealtime()
                detail="12/12 perfiles API "+revision.take(12)+"; filtros OTT sin verificar"
                Log.i("APE-GRAIN","CONFIG_RECEIVED commit="+revision+" profiles=12 applied=false")
            }catch(_:Exception) {
                receivedAt=-1L;detail="API no verificable; sin cambio de reproduccion"
                Log.w("APE-GRAIN","CONFIG_UNAVAILABLE")
            }finally {busy.set(false)}
        }
    }
}
''',encoding='utf-8')
edit(k/'OttCompanionMonitor.kt','        val token = getSharedPreferences("ott_companion", MODE_PRIVATE).getString("feedback_token","") ?: ""','        GrainXReadback.refresh(this)\n        val token = getSharedPreferences("ott_companion", MODE_PRIVATE).getString("feedback_token","") ?: ""')
edit(k/'OttCompanionActivity.kt','            handler.postDelayed(this, 1000L)','            info.append("\\nGRAIN-X: "+GrainXReadback.summary)\n            handler.postDelayed(this, 1000L)')
edit(k/'OttCompanionActivity.kt','        button("Buscar actualizacion APE") { UnifiedUpdater.check(this,true) }','        button("Verificar API GRAIN-X") { GrainXReadback.refresh(this,true) }\n        button("Buscar actualizacion APE") { UnifiedUpdater.check(this,true) }')
edit(k/'OttCompanionActivity.kt','override fun onResume() { super.onResume(); handler.removeCallbacks(tick); handler.post(tick) }','override fun onResume() { super.onResume(); GrainXReadback.refresh(this); handler.removeCallbacks(tick); handler.post(tick) }')
print('GRAIN_X_READBACK_PATCH_OK')
