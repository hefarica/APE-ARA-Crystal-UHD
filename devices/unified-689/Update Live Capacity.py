"""Add fresh capacity indicator to the existing signed OSD (not another overlay)."""
from pathlib import Path
import sys
a=Path(sys.argv[1]); legacy=Path(sys.argv[2])
k=a/'app/src/main/java/com/ape/crystalagent'
j=a/'app/src/main/java/com/ape/liveosd'
def edit(p,old,new):
    s=p.read_text(encoding='utf-8')
    if s.count(old)!=1:raise ValueError('unexpected source '+str(p)+' '+old[:80])
    p.write_text(s.replace(old,new),encoding='utf-8')
edit(k/'GrainXReadback.kt','now-lastAttempt<60000L','now-lastAttempt<5000L')
edit(k/'GrainXReadback.kt','SystemClock.elapsedRealtime()-receivedAt>120000L','SystemClock.elapsedRealtime()-receivedAt>15000L')
edit(k/'GrainXReadback.kt','    fun refresh(context:Context,force:Boolean=false) {','''    fun receivedElapsedMs():Long = receivedAt
    fun current():Boolean {
        val age=SystemClock.elapsedRealtime()-receivedAt
        return receivedAt>=0L && age in 0L..15000L
    }
    fun refresh(context:Context,force:Boolean=false) {''')
edit(k/'OttOsdStatusProvider.kt','            .put("external_filters_verified",false)','''            .put("grain_config_current",GrainXReadback.current())
            .put("grain_received_elapsed_ms",GrainXReadback.receivedElapsedMs())
            .put("grain_live_execution_verified",false)
            .put("cadence_execution_verified",false)
            .put("aisr_execution_verified",false)
            .put("external_filters_verified",false)''')
# Avoid polling outside OTT, except explicit configuration panel checks.
edit(k/'OttCompanionMonitor.kt','        GrainXReadback.refresh(this)','        if(playing||buffering) GrainXReadback.refresh(this)')
for folder in (j,legacy/'src/com/ape/liveosd'):
    p=folder/'LiveOsd.java'
    (folder/'LiveCapacity.java').write_text(Path(__file__).with_name('LiveCapacity.java').read_text(encoding='utf-8'),encoding='utf-8')
    edit(p,'    if(!full){title+=','''    LiveCapacity cap=LiveCapacity.from(s,ScotStatus.read(),online,now,observed);
    title="\\u25CF APE "+cap.percent+"% "+cap.state+"  |  "+title.substring(title.indexOf("APE")+3).trim();
    if(full)f+="\\nCapacidad en tiempo real: "+cap.passed+"/"+cap.total+" señales\\n"+cap.detail;
    if(!full){title+=''')
    edit(p,'headline.setTextColor(online?0xff83f2ce:0xfff6d296);','headline.setTextColor(cap.color);')
    edit(p,'timer.postDelayed(boundary,Math.max(1,cycle.remaining(SystemClock.elapsedRealtime())));','timer.postDelayed(boundary,Math.min(1000L,Math.max(1,cycle.remaining(SystemClock.elapsedRealtime()))));')
edit(legacy/'AndroidManifest.xml','android:versionCode="7" android:versionName="2.5-hud-evidence"','android:versionCode="8" android:versionName="2.6-live-capacity"')
print('LIVE_CAPACITY_PATCH_OK')
