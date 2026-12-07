"""Build migration for APE Unified 687 -> 688.
Use existing signature-protected numeric SCOT provider; no grant changes.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1]);app=root/'app/src/main';k=app/'java/com/ape/crystalagent';sc=app/'java/com/ape/liveosd'
def edit(p,a,b):
    t=p.read_text(encoding='utf-8')
    if t.count(a)!=1:raise ValueError("Unexpected source: "+p.name+" "+a[:60])
    p.write_text(t.replace(a,b),encoding='utf-8')
p=root/'app/build.gradle.kts'
edit(p,'versionCode = 687','versionCode = 688')
edit(p,'versionName = "3.13.0-unified-687"','versionName = "3.13.1-scot-compatible-688"')
(sc/'ScotCompatibility.java').write_text('''package com.ape.liveosd;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ProviderInfo;
import android.database.Cursor;
import android.net.Uri;
import org.json.JSONObject;
/** Keep original SCOT consent and consume only its existing signed numeric interface. */
public final class ScotCompatibility {
    private static final String LEGACY="com.ape.liveosd";
    private static final String AUTHORITY="com.ape.liveosd.scot";
    private static final String PERMISSION="com.ape.liveosd.permission.SCOT_STATUS";
    private ScotCompatibility(){}
    public static boolean legacyTrusted(Context c) {
        try {
            PackageManager pm=c.getPackageManager();
            ProviderInfo p=pm.resolveContentProvider(AUTHORITY,0);
            return p!=null && p.enabled && p.exported && LEGACY.equals(p.packageName)
                && AUTHORITY.equals(p.authority) && PERMISSION.equals(p.readPermission)
                && pm.checkSignatures(c.getPackageName(),LEGACY)==PackageManager.SIGNATURE_MATCH;
        }catch(Exception e){return false;}
    }
    public static JSONObject readLegacy(Context c) {
        if(!legacyTrusted(c))return null;
        try(Cursor cur=c.getContentResolver().query(Uri.parse("content://"+AUTHORITY+"/live"),
                new String[]{"payload"},null,null,null)) {
            if(cur==null||!cur.moveToFirst())return null;
            String s=cur.getString(0);
            if(s==null||s.length()>4096)return null;
            JSONObject j=new JSONObject(s);
            Object state=j.opt("scot_state");
            if(!(state instanceof Number))return null;
            double n=((Number)state).doubleValue();
            if(!Double.isFinite(n)||n<0||n>6||n!=(int)n)return null;
            return j;
        }catch(Exception e){return null;}
    }
    public static void openLegacy(Context c){
        if(!legacyTrusted(c))return;
        c.startActivity(new Intent().setClassName(LEGACY,"com.ape.liveosd.MainActivity"));
    }
}
''',encoding='utf-8')
p=k/'ScotObservationBridge.kt'
t=p.read_text(encoding='utf-8')
t=t[:t.index('    fun read(context: Context): JSONObject {')]+'''    @Volatile var route="none"; private set
    fun read(context: Context): JSONObject {
        val out=JSONObject()
        val legacy=com.ape.liveosd.ScotCompatibility.legacyTrusted(context)
        route=if(legacy)"legacy_signed_unavailable" else "embedded"
        try {
            val sample=if(legacy) {
                com.ape.liveosd.ScotCompatibility.readLegacy(context)?.also { route="legacy_signed" }
            }else com.ape.liveosd.EmbeddedScot.read()
            if(sample!=null) for(k in fields) {
                val v=sample.opt(k)
                if(v is Number && v.toDouble().isFinite())out.put(k,v)
            }
        }catch(_:Exception){}
        if(!out.has("scot_state"))out.put("scot_state",0)
        return out
    }
}
'''
p.write_text(t,encoding='utf-8')
p=sc/'OttListener.java'
edit(p,'      if(!active)return;\n      if(!inFlight){','''      if(!active)return;
      if(ScotCompatibility.legacyTrusted(OttListener.this)){
        ScotGate.set(false);foregroundNow=false;lastMedium=null;
        if(panel!=null)panel.hide();
        main.postDelayed(this,1000);return;
      }
      if(!inFlight){''')
edit(p,'            inFlight=false;if(!active||generation!=g)return;','''            inFlight=false;if(!active||generation!=g)return;
            if(ScotCompatibility.legacyTrusted(OttListener.this)){
              ScotGate.set(false);foregroundNow=false;lastMedium=null;
              if(panel!=null)panel.hide();return;
            }''')
p=sc/'ScotConsentActivity.java'
edit(p,'        super.onCreate(b);','''        super.onCreate(b);
        if(ScotCompatibility.legacyTrusted(this)){
            Toast.makeText(this,"SCOT existente disponible. No se inicia otra captura.",Toast.LENGTH_LONG).show();
            finish();return;
        }''')
edit(p,'        if(req==913&&result==RESULT_OK&&data!=null){','''        if(req==913&&result==RESULT_OK&&data!=null&&!ScotCompatibility.legacyTrusted(this)){''')
p=sc/'ScotService.java'
edit(p,'        if(i==null||"com.ape.scot.STOP".equals(i.getAction()))','''        if(ScotCompatibility.legacyTrusted(this)){stopSelf();return START_NOT_STICKY;}
        if(i==null||"com.ape.scot.STOP".equals(i.getAction()))''')
p=sc/'MainActivity.java'
edit(p,'    TextView t=new TextView(this);','''    if(ScotCompatibility.legacyTrusted(this)){
        TextView compat=new TextView(this);
        compat.setText("APE Unified - SCOT compatible\\nSe usa SCOT existente con su autorizacion original. No se solicita otro permiso HUD ni otra captura. Las metricas numericas llegan por el proveedor firmado.");
        compat.setTextSize(18);l.addView(compat);
        button(l,"Abrir SCOT existente (permisos originales)",()->{
          try{ScotCompatibility.openLegacy(this);}catch(Exception e){android.widget.Toast.makeText(this,"Abra APE Live OSD desde sus aplicaciones",1).show();}
        });
        button(l,"Volver a APE Unified",()->finish());
        setContentView(l);return;
    }
    TextView t=new TextView(this);''')
p=k/'OttCompanionActivity.kt'
edit(p,'info.text = OttCompanionMonitor.snapshot','''info.text = OttCompanionMonitor.snapshot+"\\nSCOT: "+when(ScotObservationBridge.route){
                "legacy_signed"->"compatible, proveedor firmado"
                "legacy_signed_unavailable"->"SCOT anterior sin datos; revisar su autorizacion"
                "embedded"->"integrado (permisos propios)"
                else->"esperando datos"
            }''')
edit(p,'SCOT integrado: permisos y captura','SCOT: estado y compatibilidad')
p=k/'OttOsdStatusProvider.kt'
edit(p,'            .put("crystal_plan_revision",','''            .put("scot_route",ScotObservationBridge.route)
            .put("crystal_plan_revision",''')
edit(app/'AndroidManifest.xml','android:name=".OttCompanionActivity" android:exported="true"','android:name=".OttCompanionActivity" android:label="APE Unified" android:exported="true"')
print("SCOT_COMPAT_PATCH_OK",root)
