#!/usr/bin/env python3
"""Reproduce a conservative stale-observation fix on the exact private 692 source.
No device access, signing keys, server edits, player edits or APK publication.
Candidate 694 and forward recovery 695 are local-only until independently accepted.
"""
import argparse, hashlib, json, shutil
from pathlib import Path
BASE_APK="30f5cc2c4481ada7fa03bfe9c561a314dbaeab994a324381b0eeb6bd84666306"
P=Path("app/src/main/java/com/ape/crystalagent")
T=Path("app/src/test/java/com/ape/crystalagent")
BASES={
 P/"OttCompanionMonitor.kt":"ae817d07b5a802a021758d38c7b44bdfe50841aa8592d4f4b3ea20eacc6d9e84",
 P/"OttOsdStatusProvider.kt":"c8a569e9eca9bb5259946a11b479e6e2ab214c844aaf95e448a6602c0ecaa137",
 Path("app/build.gradle.kts"):"effac7e7266b3dd38e05c4374b71ad8bb31c169a2515f101977a86134976a460",
}
GUARD='''package com.ape.crystalagent

/** Local observation admission only. Never an effect or source-identity proof. */
internal object ObservationReplyGuard {
    fun sameObservation(observedGeneration: Long, generation: Long,
                        observedEpoch: Long, epoch: Long,
                        observedState: Int, state: Int,
                        sentSeq: Long, latestSeq: Long, committedSeq: Long): Boolean =
        observedGeneration == generation && observedEpoch == epoch &&
        observedState == state && sentSeq > 0L && sentSeq == latestSeq &&
        sentSeq > committedSeq

    /** TTL is measured from the observation, not refreshed when the reply arrives. */
    fun remainingMs(started: Long, received: Long, ttl: Long): Long {
        if (started < 0L || received < started || ttl !in 1L..2500L) return 0L
        val age = received - started
        return if (age >= ttl) 0L else ttl - age
    }
}
'''
TEST='''package com.ape.crystalagent

import org.junit.Assert.*
import org.junit.Test

class ObservationReplyGuardTest {
    private fun same(g:Long=7,e:Long=9,s:Int=3,n:Long=4,c:Long=3) =
        ObservationReplyGuard.sameObservation(7,g,9,e,3,s,4,n,c)
    @Test fun acceptsCurrentObservation() { assertTrue(same()) }
    @Test fun rejectsOldControllerAfterZap() { assertFalse(same(g=8)) }
    @Test fun rejectsMetadataEpochEvenIfTokenUnchanged() { assertFalse(same(e=10)) }
    @Test fun rejectsBufferingOrLostSession() {
        assertFalse(same(s=6));assertFalse(same(s=-1))
    }
    @Test fun rejectsReplayedOrSupersededSeq() {
        assertFalse(same(n=5));assertFalse(same(c=4));assertFalse(same(c=5))
    }
    @Test fun leaseCannotBeRenewedByLateReply() {
        assertEquals(2400L,ObservationReplyGuard.remainingMs(1000,1100,2500))
        assertEquals(1L,ObservationReplyGuard.remainingMs(1000,3499,2500))
        assertEquals(0L,ObservationReplyGuard.remainingMs(1000,3500,2500))
    }
    @Test fun rejectsClockRegressionAndInvalidTtl() {
        assertEquals(0L,ObservationReplyGuard.remainingMs(1000,999,2500))
        assertEquals(0L,ObservationReplyGuard.remainingMs(1000,1001,0))
        assertEquals(0L,ObservationReplyGuard.remainingMs(1000,1001,2501))
        assertEquals(0L,ObservationReplyGuard.remainingMs(-1,1,1))
    }
}
'''
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def replace(s,a,b):
    if s.count(a)!=1:raise ValueError("anchor drift: "+a[:90])
    return s.replace(a,b,1)
def write(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(s,encoding="utf-8",newline="\n")
def main():
    a=argparse.ArgumentParser()
    a.add_argument("source",type=Path);a.add_argument("candidate",type=Path);a.add_argument("recovery",type=Path)
    x=a.parse_args();src=x.source.resolve();c=x.candidate.resolve();r=x.recovery.resolve()
    if c.exists() or r.exists() or c==r or src in c.parents or src in r.parents:raise ValueError("isolated fresh copies required")
    for p,h in BASES.items():
        if sha(src/p)!=h:raise ValueError("base drift "+str(p))
    if sha(src/"app/build/outputs/apk/release/app-release.apk")!=BASE_APK:raise ValueError("base APK drift")
    s=(src/P/"OttCompanionMonitor.kt").read_text(encoding="utf-8-sig")
    s=replace(s,"import android.media.session.MediaController","import android.media.session.MediaController\nimport android.media.MediaMetadata")
    s=replace(s,"    private var publicationGeneration = 0L","    private var publicationGeneration = 0L\n    private var evidenceEpoch = 0L\n    private var lastAcceptedSeq = 0L")
    s=replace(s,"    private fun releasePublication() {",'''    private fun invalidateEvidence() {
        evidenceEpoch++
        observerGrant = null
        ack = null
        OttOsdStatus.clear()
    }
    private fun releasePublication() {''')
    s=replace(s,"        publicationGeneration++\n        observerGrant = null","        publicationGeneration++\n        invalidateEvidence()")
    s=replace(s,"                    publication = state\n                    publicationReceived = SystemClock.elapsedRealtime()",'''                    if (state == null || (publication != null && publication?.state != state.state))
                        invalidateEvidence()
                    publication = state
                    publicationReceived = SystemClock.elapsedRealtime()''')
    s=replace(s,"            override fun onSessionDestroyed() {",'''            override fun onMetadataChanged(metadata: MediaMetadata?) {
                if (running && generation == publicationGeneration && bound?.sessionToken == c.sessionToken) {
                    // Metadata is an invalidation event, not a verified channel identity.
                    publication = null; publicationReceived = -1L
                    invalidateEvidence()
                }
            }
            override fun onSessionDestroyed() {''')
    s=replace(s,"        if (priorState != (state?.state ?: -1)) observerGrant = null","        if (priorState != (state?.state ?: -1)) invalidateEvidence()")
    s=replace(s,"lastToken=token; sessionId=UUID.randomUUID().toString(); seq=0; ack=null; OttOsdStatus.clear()","lastToken=token; sessionId=UUID.randomUUID().toString(); seq=0; lastAcceptedSeq=0; ack=null; OttOsdStatus.clear()")
    s=replace(s,"        val observedGeneration=publicationGeneration","        val observedGeneration=publicationGeneration\n        val observedEpoch=evidenceEpoch")
    s=replace(s,"            var nextGrant: ObserverGrant?=null","            var nextGrant: ObserverGrant?=null\n            var responseTtl=0L")
    s=replace(s,"                            if(cmd in setOf(\"hold_native\",\"hold_bypass\",\"pilot_spatial\",\"keep_spatial\",\"reduce_shader\")) {",'''                            val effective=response.optJSONObject("effective_policy")
                            val ttl=response.optLong("ttl_ms",0L)
                            if(cmd=="hold_native" && !response.optBoolean("fixture",true) &&
                                !response.optBoolean("native_ott_control",true) &&
                                response.optBoolean("source_locked",false) &&
                                effective?.optString("control_scope")=="ott_companion_observation" &&
                                ObservationReplyGuard.remainingMs(now,SystemClock.elapsedRealtime(),ttl)>0L) {
                                responseTtl=ttl''')
    s=replace(s,"buffering,SystemClock.elapsedRealtime()-exchangeStart)","buffering,SystemClock.elapsedRealtime()-exchangeStart,now)")
    s=replace(s,"                                val effective=response.optJSONObject(\"effective_policy\")\n                                val control=", "                                val control=")
    s=replace(s,'''                api=status;directive=action;ack=receipt
                observerGrant=if(!reset && publicationGeneration==observedGeneration && priorState==observedState)
                    nextGrant?.takeIf { it.active(SystemClock.elapsedRealtime()) } else null
                OttOsdStatus.set(osd)
                backoffUntil=SystemClock.elapsedRealtime()+delay
                if(reset) {sessionId=UUID.randomUUID().toString();seq=0;ack=null}''','''                val received=SystemClock.elapsedRealtime()
                api=status
                backoffUntil=received+delay
                val same=ObservationReplyGuard.sameObservation(observedGeneration,publicationGeneration,
                    observedEpoch,evidenceEpoch,observedState,priorState,current,seq,lastAcceptedSeq)
                val admissible=configured && same && !reset && receipt!=null && osd!=null &&
                    ObservationReplyGuard.remainingMs(now,received,responseTtl)>0L
                if(admissible) {
                    lastAcceptedSeq=current
                    directive=action;ack=receipt
                    observerGrant=nextGrant?.takeIf { it.active(received) }
                    OttOsdStatus.set(osd)
                } else {
                    directive="solo observacion"
                    ack=null;observerGrant=null;OttOsdStatus.clear()
                    if(configured && receipt!=null)
                        android.util.Log.i("ARA-OTT","REPLY_DISCARDED stale_or_changed_observation")
                }
                if(reset) {sessionId=UUID.randomUUID().toString();seq=0;lastAcceptedSeq=0;ack=null}''')
    o=(src/P/"OttOsdStatusProvider.kt").read_text(encoding="utf-8-sig")
    o=replace(o,"buffering: Boolean,rtt: Long): String? {","buffering: Boolean,rtt: Long,sampleStartedMs: Long): String? {")
    o=replace(o,"        if(seq<1)return null","""        if(seq<1)return null
        val received=SystemClock.elapsedRealtime()
        val remaining=ObservationReplyGuard.remainingMs(sampleStartedMs,received,reply.optLong("ttl_ms",0L))
        if(remaining<=0L)return null""")
    o=replace(o,'.put("schema","ape.osd.link/2").put("received_elapsed_ms",SystemClock.elapsedRealtime())\n            .put("ttl_ms",reply.optLong("ttl_ms",0L).coerceIn(0L,2500L))','.put("schema","ape.osd.link/2").put("received_elapsed_ms",received)\n            .put("ttl_ms",remaining)')
    for dst,version,label in ((c,694,"4.0.2-unified-694-observation-guard"),(r,695,"4.0.1-unified-695-forward-recovery")):
        shutil.copytree(src,dst,ignore=shutil.ignore_patterns(".gradle","build"))
        g=(dst/"app/build.gradle.kts").read_text(encoding="utf-8-sig")
        g=replace(g,"versionCode = 692","versionCode = "+str(version))
        g=replace(g,'versionName = "4.0.1-unified-692-osd-owner"','versionName = "'+label+'"')
        write(dst/"app/build.gradle.kts",g)
    write(c/P/"OttCompanionMonitor.kt",s)
    write(c/P/"OttOsdStatusProvider.kt",o)
    write(c/P/"ObservationReplyGuard.kt",GUARD)
    write(c/T/"ObservationReplyGuardTest.kt",TEST)
    # Compare source trees, excluding build outputs. Recovery changes version only.
    def inventory(root):
        return {p.relative_to(root).as_posix():sha(p) for p in root.rglob("*") if p.is_file() and not any(x in ("build",".gradle") for x in p.relative_to(root).parts)}
    base=inventory(src);ci=inventory(c);ri=inventory(r)
    diff=lambda a,b:sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
    dc=diff(base,ci);dr=diff(base,ri)
    allowed={p.as_posix() for p in BASES}|{(P/"ObservationReplyGuard.kt").as_posix(),(T/"ObservationReplyGuardTest.kt").as_posix()}
    if set(dc)!=allowed or dr!=["app/build.gradle.kts"]:raise RuntimeError("unexpected source change "+str((dc,dr)))
    print(json.dumps({"base_apk_sha256":BASE_APK,"candidate":694,"recovery":695,"candidate_changed":dc,"recovery_changed":dr,"source_only":True}))
if __name__=="__main__":main()
