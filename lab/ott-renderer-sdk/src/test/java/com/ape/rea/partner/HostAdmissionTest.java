package com.ape.rea.partner;

import org.junit.Test;
import static org.junit.Assert.*;

public class HostAdmissionTest {
    @Test public void permitsOnlyCooperatingClearSdrHost() {
        for (HostAdmission.Source source : HostAdmission.Source.values())
            for (int bits=0;bits<8;bits++)
                assertEquals(bits==7 && source==HostAdmission.Source.VERIFIED_CLEAR_SDR,
                    HostAdmission.allows((bits&1)!=0,(bits&2)!=0,(bits&4)!=0,source));
    }
    @Test public void unknownCannotPass() {
        assertFalse(HostAdmission.allows(true,true,true,null));
    }
    @Test public void deniedAdapterReturnsNoEffectsWithoutAndroidContext() {
        for (HostAdmission.Source source : HostAdmission.Source.values())
            if (source!=HostAdmission.Source.VERIFIED_CLEAR_SDR)
                assertTrue(ApeSpatialHostAdapter.create(null,null,true,true,true,source,true).isEmpty());
        assertTrue(ApeSpatialHostAdapter.create(null,null,false,true,true,
                    HostAdmission.Source.VERIFIED_CLEAR_SDR,true).isEmpty());
    }
    @Test public void acceptedHostCannotCreateWithoutContextOrState() {
        try {
            ApeSpatialHostAdapter.create(null,null,true,true,true,
                HostAdmission.Source.VERIFIED_CLEAR_SDR,true);
            fail("missing host context accepted");
        } catch (IllegalArgumentException expected) {}
    }
}
