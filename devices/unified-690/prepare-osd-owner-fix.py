#!/usr/bin/env python3
"""Build-source overlay for the exact private Unified 690 base; no device access."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

BASE_APK = "b025ee44fe95977cd33da61f688246c80f7ee46ae3ab53961cb43ad42c1e566f"
JAVA = Path("app/src/main/java/com/ape/liveosd")
FILES = {
    Path("app/build.gradle.kts"): "4726888eeccf35231ad037aceb1497b3602ee4a88e3b72932bcbe35afba920a0",
    JAVA / "OttListener.java": "02f6f4e6d17b359ff88010477993b86fa3ba04752a01584589785e7440084973",
    JAVA / "ScotCompatibility.java": "d93cbb4f5ad3cb6c0932fb091418f1f0ad18c9ebbacd630233566d3bad1df955",
    JAVA / "LiveOsd.java": "390abc489beacc43b449600b6ea1a7f9b9d472a1c305882d598a7992b1b88310",
    JAVA / "ZapCycle.java": "109c0c294c7a9f3d41cf823f8c4ac3fc042f71098e2b35d521f84dc34e13fda4",
}
CANDIDATE = 692
OWNERSHIP = '''package com.ape.liveosd;

/** The HUD owner is independent of SCOT, API response and playback state. */
final class OsdOwnership {
    private OsdOwnership() {}
    static final String LEGACY_PACKAGE = "com.ape.liveosd";
    static final String LEGACY_CLASS = "com.ape.liveosd.OttListener";

    static boolean integratedMayDraw(boolean legacyServicePresent, String enabledListeners) {
        if (!legacyServicePresent) return true;
        if (enabledListeners == null) return false; // Unknown: never add a second HUD.
        for (String token : enabledListeners.split(":")) {
            String entry = token.trim();
            int slash = entry.indexOf('/');
            if (slash < 0) {
                if (LEGACY_PACKAGE.equals(entry)) return false;
                continue;
            }
            String pkg = entry.substring(0, slash);
            if (!LEGACY_PACKAGE.equals(pkg)) continue;
            String cls = entry.substring(slash + 1);
            if (cls.startsWith(".")) cls = pkg + cls;
            if (LEGACY_CLASS.equals(cls) || cls.isEmpty()) return false;
        }
        return true;
    }
}
'''
GATE = '''package com.ape.liveosd;

import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.provider.Settings;
import android.util.Log;

/** Read-only arbitration; never grants, revokes or writes permissions. */
final class OsdOwnerGate {
    private OsdOwnerGate() {}
    static boolean integratedMayDraw(Context c) {
        ComponentName legacy = new ComponentName(OsdOwnership.LEGACY_PACKAGE,
                                                 OsdOwnership.LEGACY_CLASS);
        try {
            PackageManager pm = c.getPackageManager();
            ServiceInfo service = pm.getServiceInfo(legacy, PackageManager.MATCH_DISABLED_COMPONENTS);
            int state = pm.getComponentEnabledSetting(legacy);
            if (!service.applicationInfo.enabled
                || state == PackageManager.COMPONENT_ENABLED_STATE_DISABLED
                || state == PackageManager.COMPONENT_ENABLED_STATE_DISABLED_USER
                || state == PackageManager.COMPONENT_ENABLED_STATE_DISABLED_UNTIL_USED
                || (state == PackageManager.COMPONENT_ENABLED_STATE_DEFAULT && !service.enabled)) {
                return true;
            }
            String listeners = Settings.Secure.getString(c.getContentResolver(),
                                                          "enabled_notification_listeners");
            return OsdOwnership.integratedMayDraw(true, listeners);
        } catch (PackageManager.NameNotFoundException absent) {
            // Legacy package visibility is already declared in the exact 690 manifest.
            return true;
        } catch (RuntimeException unknown) {
            Log.w("APE-LiveOSD", "OWNER_UNKNOWN: suppress integrated panel");
            return false;
        }
    }
}
'''
JUNIT = '''package com.ape.liveosd;
import org.junit.Test;
import static org.junit.Assert.*;
public class OsdOwnershipTest {
    @Test public void absentLegacyUsesIntegrated() {
        assertTrue(OsdOwnership.integratedMayDraw(false, null));
    }
    @Test public void legacyFullNameWins() {
        assertFalse(OsdOwnership.integratedMayDraw(true,
            "com.ape.liveosd/com.ape.liveosd.OttListener"));
    }
    @Test public void legacyShortNameWins() {
        assertFalse(OsdOwnership.integratedMayDraw(true,"com.ape.liveosd/.OttListener"));
    }
    @Test public void coexistenceUsesLegacyAtEveryEntry() {
        String both = "com.ape.crystalagent/com.ape.liveosd.OttListener:" +
            "com.ape.liveosd/com.ape.liveosd.OttListener";
        for(int i=0;i<100;i++) assertFalse(OsdOwnership.integratedMayDraw(true,both));
    }
    @Test public void integratedListenerIsNotLegacy() {
        assertTrue(OsdOwnership.integratedMayDraw(true,
            "com.ape.crystalagent/com.ape.liveosd.OttListener"));
    }
    @Test public void unknownFailsClosed() {
        assertFalse(OsdOwnership.integratedMayDraw(true,null));
    }
    @Test public void emptyKnownRegistryAllowsIntegrated() {
        assertTrue(OsdOwnership.integratedMayDraw(true,""));
    }
    @Test public void exactPackageNotSubstring() {
        assertTrue(OsdOwnership.integratedMayDraw(true,
            "com.ape.liveosd.extra/com.ape.liveosd.OttListener"));
    }
    @Test public void malformedLegacyEntryFailsClosed() {
        assertFalse(OsdOwnership.integratedMayDraw(true,"com.ape.liveosd/"));
    }
}
'''

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("Unexpected source anchor: " + old[:100])
    return s.replace(old, new, 1)

def read(p):
    return p.read_text(encoding="utf-8")

def write(p, s):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8", newline="\n")

def patch_listener(s):
    s = once(s, '\n    if(active&&foregroundNow&&panel!=null&&id>lastZap){',
        '''
    if(!OsdOwnerGate.integratedMayDraw(this)){
      if(panel!=null)panel.hide();
      lastZap=id;return;
    }
    if(active&&foregroundNow&&panel!=null&&id>lastZap){''')
    s = once(s, '\n      if(ScotCompatibility.legacyTrusted(OttListener.this)){',
        '''
      if(!OsdOwnerGate.integratedMayDraw(OttListener.this)
          && ScotCompatibility.legacyTrusted(OttListener.this)){''')
    s = once(s, '''            if(ScotCompatibility.legacyTrusted(OttListener.this)){
              ScotGate.set(false);foregroundNow=false;lastMedium=null;
              if(panel!=null)panel.hide();return;
            }
            boolean wasForeground=foregroundNow;
            foregroundNow=foreground;ScotGate.set(foreground);
            panel.update(foreground,data);''',
        '''            boolean legacyScot=ScotCompatibility.legacyTrusted(OttListener.this);
            boolean wasForeground=foregroundNow;
            foregroundNow=foreground;ScotGate.set(foreground&&!legacyScot);
            if(!OsdOwnerGate.integratedMayDraw(OttListener.this)){
              if(panel!=null)panel.hide();
              lastMedium=medium;lastZap=ZapSignal.sequence;return;
            }
            panel.update(foreground,data);''')
    s = once(s, 'inFlight=false;if(!active||generation!=g)return;',
             'if(!active||generation!=g)return;inFlight=false;')
    s = once(s, 'generation++;panel=new LiveOsd(this);',
             'generation++;inFlight=false;panel=new LiveOsd(this);')
    return s

def patch_panel(s):
    s = once(s, '  private LinearLayout root;',
        '''  private LinearLayout root;
  // Main-looper only: one mounted LiveOsd per process.
  private static LiveOsd processOwner;
  private boolean removalPending;''')
    s = once(s, '  void beginCycle(String reason){\n    if(!ottVisible||!Settings.canDrawOverlays(ctx))return;',
        '''  private boolean mayDraw(){
    return Settings.canDrawOverlays(ctx)&&OsdOwnerGate.integratedMayDraw(ctx);
  }
  void beginCycle(String reason){
    if(!ottVisible||!mayDraw()){hide();return;}''')
    s = once(s, '''    if(root!=null)return true;
    if(!Settings.canDrawOverlays(ctx))return false;''',
        '''    if(!mayDraw()){hide();return false;}
    if(root!=null){
      if(!removalPending)return true;
      removeWindow();if(root!=null)return false;
    }
    if(processOwner!=null&&processOwner!=this){
      processOwner.hide();
      if(processOwner!=null)return false;
    }''')
    s = once(s, '      wm.addView(root,lp);',
        '''      processOwner=this;
      wm.addView(root,lp);''')
    s = once(s, '    if(!visible||!Settings.canDrawOverlays(ctx)){hide();return;}',
        '    if(!visible||!mayDraw()){hide();return;}')
    s = once(s, '    if(!ottVisible||!Settings.canDrawOverlays(ctx)){hide();return;}',
        '    if(!ottVisible||!mayDraw()){hide();return;}')
    s = once(s, '''    if(root!=null&&wm!=null)try{wm.removeViewImmediate(root);}catch(Exception ignored){}
    if(root!=null)Log.i("APE-LiveOSD","WINDOW_CLOSED");
    root=null;wm=null;rendered="";''',
        '''    if(root!=null){
      root.setVisibility(android.view.View.GONE);
      if(wm!=null)try{wm.removeViewImmediate(root);}
      catch(IllegalArgumentException detached){
        if(root.isAttachedToWindow()){
          removalPending=true;Log.w("APE-LiveOSD","WINDOW_REMOVE_PENDING");return;
        }
      }catch(RuntimeException failure){
        removalPending=true;Log.w("APE-LiveOSD","WINDOW_REMOVE_PENDING",failure);return;
      }
      Log.i("APE-LiveOSD","WINDOW_CLOSED");
    }
    if(processOwner==this)processOwner=null;
    removalPending=false;root=null;wm=null;rendered="";''')
    return s

def prepare(base, dest):
    base, dest = base.resolve(), dest.resolve()
    if dest.exists() or base == dest or base in dest.parents:
        raise ValueError("Destination must be new and outside original")
    if sha(base/"app/build/outputs/apk/release/app-release.apk") != BASE_APK:
        raise ValueError("Not the pinned Unified 690 APK")
    for rel, expected in FILES.items():
        if sha(base/rel) != expected:
            raise ValueError("Source hash mismatch: " + str(rel))
    changes = {
        JAVA/"OttListener.java": patch_listener(read(base/JAVA/"OttListener.java")),
        JAVA/"LiveOsd.java": patch_panel(read(base/JAVA/"LiveOsd.java")),
        JAVA/"OsdOwnership.java": OWNERSHIP,
        JAVA/"OsdOwnerGate.java": GATE,
        Path("app/src/test/java/com/ape/liveosd/OsdOwnershipTest.java"): JUNIT,
    }
    gradle = once(read(base/"app/build.gradle.kts"), "versionCode = 690", "versionCode = 692")
    gradle = once(gradle, 'versionName = "4.0.0-unified-690"',
                          'versionName = "4.0.1-unified-692-osd-owner"')
    changes[Path("app/build.gradle.kts")] = gradle
    shutil.copytree(base,dest,ignore=shutil.ignore_patterns(".gradle","build",".git"))
    for rel, data in changes.items():
        write(dest/rel,data)
    report = {
        "schema":"ape.unified.osd-owner.candidate/1",
        "base_version":690, "base_apk_sha256":BASE_APK, "candidate_version":CANDIDATE,
        "changes":{p.as_posix():sha(dest/p) for p in changes},
        "legacy_policy":"registered legacy listener owns HUD; otherwise integrated owns",
        "scot_independent":True, "permissions_changed":False, "device_touched":False,
        "production_promotion":False, "forward_recovery_required":True,
    }
    write(dest/"osd-owner-source-receipt.json",json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("base",type=Path)
    p.add_argument("dest",type=Path)
    a=p.parse_args()
    prepare(a.base,a.dest)
