#!/usr/bin/env python3
"""OSD ownership regression: compile and exercise the production policy, no Android device."""
import importlib.util
import pathlib
import subprocess
import tempfile
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
PATCH=ROOT/"devices"/"unified-690"/"prepare-osd-owner-fix.py"
spec=importlib.util.spec_from_file_location("osd_fix",PATCH)
fix=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fix)

HARNESS=r"""package com.ape.liveosd;
public class OwnerHarness {
    private static int count=0;
    static void check(boolean expected, boolean present, String listeners) {
        if(OsdOwnership.integratedMayDraw(present,listeners)!=expected)
            throw new AssertionError("Incorrect OSD owner in case "+count);
        count++;
    }
    public static void main(String[] args) {
        String old="com.ape.liveosd/com.ape.liveosd.OttListener";
        String shortOld="com.ape.liveosd/.OttListener";
        String merged="com.ape.crystalagent/com.ape.liveosd.OttListener";
        String other="com.example/.Listener";
        check(true,false,null);
        check(true,false,old);
        check(false,true,null);
        check(false,true,old);
        check(false,true,shortOld);
        check(false,true,merged+":"+old);
        check(false,true,old+":"+merged);
        check(false,true,other+":"+shortOld+":"+merged);
        check(true,true,merged);
        check(true,true,"");
        check(true,true,"com.ape.liveosd.other/.OttListener");
        check(true,true,"com.ape.liveosd/.DifferentService");
        check(false,true,"com.ape.liveosd/");
        check(false,true,"com.ape.liveosd");
        // The same owner wins across cold start, first channel, and repeated zaps.
        for(int event=0;event<100;event++) {
            check(false,true,merged+":"+old);
            check(true,true,merged);
        }
        System.out.println("Ownership cases passed: "+count);
    }
}
"""

class UnifiedOsdOwnerTests(unittest.TestCase):
    def test_compiled_production_owner_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)
            (path/"OsdOwnership.java").write_text(fix.OWNERSHIP,encoding="utf-8")
            (path/"OwnerHarness.java").write_text(HARNESS,encoding="utf-8")
            subprocess.run(["javac","-d",str(path),str(path/"OsdOwnership.java"),
                            str(path/"OwnerHarness.java")],check=True,capture_output=True)
            result=subprocess.run(["java","-cp",str(path),"com.ape.liveosd.OwnerHarness"],
                                  check=True,capture_output=True,text=True)
            self.assertIn("Ownership cases passed: 214",result.stdout)

    def test_reject_unpinned_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=pathlib.Path(tmp)/"base"
            apk=base/"app/build/outputs/apk/release/app-release.apk"
            apk.parent.mkdir(parents=True)
            apk.write_bytes(b"not Unified 690")
            dest=pathlib.Path(tmp)/"candidate"
            with self.assertRaisesRegex(ValueError,"pinned Unified 690"):
                fix.prepare(base,dest)
            self.assertFalse(dest.exists())

    def test_reject_ambiguous_patch_anchor(self):
        with self.assertRaises(ValueError):
            fix.once("anchor anchor","anchor","new")
        with self.assertRaises(ValueError):
            fix.once("no match","anchor","new")

if __name__=="__main__":
    unittest.main()
