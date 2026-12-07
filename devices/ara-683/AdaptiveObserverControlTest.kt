package com.ape.crystalagent
import org.junit.Assert.*
import org.junit.Test
class AdaptiveObserverControlTest {
    private fun grant(seq:Long=7L,expected:Long=7L,mode:String="backoff_invalid_capture",
                      poll:Long=2000L,ttl:Long=2500L,received:Long=1100L,
                      video:Boolean=false,scope:String="ara_api_and_scot_provider_queries_only",
                      schema:String="ape.ara.observer-control/1", authorized:Boolean=true)=
        AdaptiveObserverControl.accept(schema,"4.2.1",seq,expected,mode,poll,ttl,2500L,scope,
                                      authorized,"unchanged",video,1000L,received)
    @Test fun acceptsBoundedLease() {
        val g=grant()!!
        assertEquals(2000L,g.pollMs)
        assertTrue(g.active(3000L))
        assertFalse(g.active(3500L))
    }
    @Test fun normalRecovery() { assertEquals(1000L,grant(mode="normal",poll=1000L)!!.pollMs) }
    @Test fun rejectsMismatchedOrUnsafe() {
        assertNull(grant(seq=6L)); assertNull(grant(poll=10000L)); assertNull(grant(ttl=10000L))
        assertNull(grant(received=3500L)); assertNull(grant(video=true))
        assertNull(grant(scope="video")); assertNull(grant(schema="unknown"))
        assertNull(grant(authorized=false)); assertNull(grant(mode="normal",poll=2000L))
    }
}
