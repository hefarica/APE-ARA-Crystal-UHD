#!/usr/bin/env python3
"""Build a private source overlay over the exact Unified 689 source. No secrets are exported."""
import argparse,hashlib,json,shutil,sys
from pathlib import Path
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def normalized(p):return hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("base",type=Path);p.add_argument("dest",type=Path);p.add_argument("fixture",type=Path);a=p.parse_args()
    repo=Path(__file__).resolve().parents[2];base=a.base.resolve();dest=a.dest.resolve()
    if dest.exists():raise SystemExit("destination already exists")
    apk=base/"app/build/outputs/apk/release/app-release.apk"
    if digest(apk)!="ee6e922647a765d43ff6cbc1efe92268efa07189c51875cfb22358bfcf961bf6":raise SystemExit("wrong base APK")
    if digest(a.fixture)!="b1e8cea5a00ed6354a6f6454ccb6fee1f9cc8e2e4fc038603182f849b0be4c8d":raise SystemExit("wrong fixture")
    def ignore(path,names):return [n for n in names if n in (".gradle","build",".git","local.properties") or n.endswith((".apk",".jks",".keystore",".pem",".key",".log",".bak"))]
    shutil.copytree(base,dest,ignore=ignore)
    app=dest/"app/src/main";j=app/"java";original=base/"app/src/main";lab=repo/"lab/renderer-actuator/app/src/main";aure=repo/"devices/aure/app/src/main"
    changed={};added={}
    def edit(path,replacements):
        rel=path.relative_to(dest).as_posix();s=path.read_text(encoding="utf-8")
        before=normalized(path)
        for old,new in replacements:
            if s.count(old)!=1:raise ValueError("patch anchor mismatch: "+rel+" "+old[:80])
            s=s.replace(old,new)
        path.write_text(s,encoding="utf-8",newline="\n")
        changed[rel]={"base_normalized_sha256":before,"result_sha256":digest(path)}
    def copy(src,path):
        if path.exists():raise ValueError("collision "+str(path))
        path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,path)
        added[path.relative_to(dest).as_posix()]=digest(path)
    # The base Gradle module references a sibling private source tree. Preserve its exact source,
    # rather than relying on the candidate folder depth or shipping a cached .aar.
    shim_source=(base/"shim/../../../../ottshim/app/src/main/kotlin").resolve()
    if not shim_source.is_dir() or len(list(shim_source.rglob("*.kt")))<15:raise ValueError("original OTTShim source missing")
    for f in sorted(shim_source.rglob("*")):
        if f.is_file():copy(f,dest/"shim/src/main/kotlin"/f.relative_to(shim_source))
    edit(dest/"shim/build.gradle.kts", [('sourceSets["main"].kotlin.srcDir("../../../../ottshim/app/src/main/kotlin")','sourceSets["main"].kotlin.srcDir("src/main/kotlin")')])
    for n in ("ReaAdaptiveEffect.java","ReaState.java"):
        if normalized(original/"java/com/ape/rea"/n)!=normalized(lab/"java/com/ape/rea"/n):raise ValueError("REA source differs "+n)
    for n in ("rea_adaptive.glsl","rea_vertex.glsl"):
        if normalized(original/"assets/shaders"/n)!=normalized(lab/"assets/shaders"/n):raise ValueError("shader source differs "+n)
    for f in (aure/"java/com/ape/aure").glob("*.java"):copy(f,j/"com/ape/aure"/f.name)
    for n in ("OmegaActivity.java","OmegaConfigActivity.java","ProbeActivity.java"):copy(lab/"java/com/ape/rendererlab"/n,j/"com/ape/rendererlab"/n)
    copy(lab/"res/layout/omega_player.xml",app/"res/layout/omega_player.xml")
    copy(a.fixture,app/"assets/synthetic.mp4")
    edit(dest/"app/build.gradle.kts",[("versionCode = 689","versionCode = 690"),('versionName = "3.13.2-grain-x-689"','versionName = "4.0.0-unified-690"')])
    manifest=app/"AndroidManifest.xml"
    edit(manifest,[('<uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>','<uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>\n    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC"/>'),
        ('<queries><package android:name="studio.scillarium.ottnavigator"/><package android:name="com.ape.liveosd"/></queries>','<queries><package android:name="studio.scillarium.ottnavigator"/><package android:name="com.ape.liveosd"/><package android:name="com.ape.aure"/><package android:name="com.ape.rendererlab"/><package android:name="org.videolan.vlc"/><package android:name="is.xyz.mpv"/><package android:name="org.xbmc.kodi"/><package android:name="ar.tvplayer.tv"/></queries>'),
        ('android:label="APE Unified">','android:label="APE Unified 690">'),
        ('        <service android:name="dev.venice.ottshim.ProxyService" tools:node="remove"/>','''        <activity android:name="com.ape.aure.MainActivity" android:exported="false"/>
        <service android:name="com.ape.aure.ConnectivityService" android:exported="false" android:foregroundServiceType="dataSync"/>
        <provider android:name="com.ape.aure.VerifiedApkProvider" android:authorities="com.ape.crystalagent.aureupdates" android:exported="false" android:grantUriPermissions="true"/>
        <activity android:name="com.ape.rendererlab.OmegaConfigActivity" android:exported="false" android:screenOrientation="landscape"/>
        <activity android:name="com.ape.rendererlab.ProbeActivity" android:exported="false" android:screenOrientation="landscape"/>
        <activity android:name="com.ape.rendererlab.OmegaActivity" android:exported="true" android:screenOrientation="landscape">
            <intent-filter>
                <action android:name="android.intent.action.VIEW"/>
                <category android:name="android.intent.category.DEFAULT"/>
                <category android:name="android.intent.category.BROWSABLE"/>
                <data android:scheme="https"/>
                <data android:mimeType="video/*"/>
                <data android:mimeType="application/x-mpegURL"/>
                <data android:mimeType="application/vnd.apple.mpegurl"/>
            </intent-filter>
        </activity>
        <service android:name="dev.venice.ottshim.ProxyService" tools:node="remove"/>''')])
    edit(j/"com/ape/aure/VerifiedApkProvider.java",[('"com.ape.aure.updates"','"com.ape.crystalagent.aureupdates"')])
    edit(j/"com/ape/aure/AureTransport.java",[
        ("final class AureTransport {","public final class AureTransport {"),
        ("static synchronized String id(Context c)","public static synchronized String id(Context c)"),
        ("static String token(Context c)","public static String token(Context c)"),
        ('"aure-heartbeat","aure-reconcile","aure-topology"','"aure-heartbeat","aure-reconcile","aure-topology","aure-pair"'),
        ('c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Accept-Encoding","identity");','if(token!=null)c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Accept-Encoding","identity");')])
    edit(j/"com/ape/aure/MainActivity.java",[
        ('"content://com.ape.aure.updates/apk/"','"content://com.ape.crystalagent.aureupdates/apk/"'),
        ('button(root,"Configurar API privada",v->configure());','button(root,"Vincular dispositivo (codigo de una sola vez)",v->configure());\n        button(root,"Volver a control Unified",v->finish());'),
        ('preview.setText("Incluir OMEGA experimental (opcional)")','preview.setText("Permitir pruebas OMEGA (opcional)")'),
        ('e.setHint("Credencial privada AURE");','e.setHint("Codigo privado de vinculacion");'),
        ('new AlertDialog.Builder(this).setTitle("API AURE oficial").setMessage(BASE+"aure-reconcile")','new AlertDialog.Builder(this).setTitle("Vincular instalacion APE").setMessage("Introduce el codigo temporal emitido por el administrador.")'),
        ('if(saveToken(s)){check(true);startMonitor();}else status.setText("Credencial no válida o Keystore no disponible.");','pairInstallation(s);'),
        ('    private static byte[] readFile(File f,int max)throws Exception','''    private void pairInstallation(String ticket){
        if(busy||closed||!ticket.matches("[A-Za-z0-9_-]{32,128}")){status.setText("Codigo no valido.");return;}
        busy=true;status.setText("Vinculando instalacion...");
        worker.execute(()->{try{
            JSONObject reply=AureTransport.request("aure-pair",null,new JSONObject().put("ticket",ticket));
            String did=reply.getString("device_id"),t=reply.getString("token");
            if(!"ape.aure.enrollment/1".equals(reply.getString("schema"))||!did.matches("[a-f0-9]{32}")||!saveToken(t))throw new IOException("enrollment");
            prefs.edit().putString("device_id",did).putBoolean("monitor_enabled",true).commit();
            runOnUiThread(()->{if(!closed){busy=false;stopService(new Intent(this,ConnectivityService.class));startMonitor();check(true);}});
        }catch(Exception e){runOnUiThread(()->{if(!closed){busy=false;status.setText("Vinculacion rechazada o codigo vencido.");}});}});
    }
    private static byte[] readFile(File f,int max)throws Exception'''),
        ('if(Arrays.asList("INSTALL","UPDATE","REPAIR").contains(action))button(rows,"Instalar / actualizar "+id,v->confirmDownload(id,target));','if("unified".equals(id)&&Arrays.asList("INSTALL","UPDATE","REPAIR").contains(action))button(rows,"Instalar / actualizar APK Unificada",v->confirmDownload(id,target));'),
        ('if(!PACKAGES.get(id).equals(t.getString("package"))','if(!"unified".equals(id)||!PACKAGES.get(id).equals(t.getString("package"))'),
        ('        deviceDetails.setText(b.toString());','''        JSONArray bound=d.optJSONArray("bound_sessions");b.append("Sesiones autenticadas de este dispositivo: ");
        if(bound!=null)for(int j=0;j<bound.length();j++){JSONObject v=bound.optJSONObject(j);if(v!=null)b.append(v.optString("kind").toUpperCase(Locale.ROOT)).append(" ").append(v.optString("session_ref")).append(" ").append(v.optString("state")).append(" | ");}
        b.append("\\nSCOT y OMEGA requieren sus propias autorizaciones; instalado no equivale a procesando.");
        deviceDetails.setText(b.toString());''')])
    edit(j/"com/ape/aure/TopologyView.java",[
        ('return "installed".equals(state)?"v"+a.optString("version_code")+" | "+q.optString("action","?")','return "EMBEDDED".equals(q.optString("action"))||"LEGACY_REDUNDANT".equals(q.optString("action"))?"integrado en Unified":"installed".equals(state)?"v"+a.optString("version_code")+" | "+q.optString("action","?")'),
        ('    private boolean service(String key)','''    private boolean bound(String kind){
        if(device==null||!transportFresh)return false;JSONArray a=device.optJSONArray("bound_sessions");if(a!=null)for(int i=0;i<a.length();i++){JSONObject v=a.optJSONObject(i);if(v!=null&&kind.equals(v.optString("kind"))&&"ONLINE".equals(v.optString("state"))&&v.optDouble("age_s",999)+localAge/1000.0<=15)return true;}return false;
    }
    private boolean service(String key)'''),
        ('line(c,145,166,145,192,AMBER,true);line(c,145,244,145,268,AMBER,true);','line(c,145,166,145,192,bound("ara")?GREEN:AMBER,!bound("ara"));line(c,145,244,145,268,bound("scot")?GREEN:AMBER,!bound("scot"));'),
        ('box(c,20,192,250,52,"ARA / Unified",pkgText("unified"),pkgColor("unified"));','box(c,20,192,250,52,"ARA / Unified",bound("ara")?"sesion vinculada":pkgText("unified"),bound("ara")?GREEN:pkgColor("unified"));'),
        ('box(c,20,268,250,40,"SCOT / OSD",pkgText("osd"),pkgColor("osd"));','box(c,20,268,250,40,"SCOT / OSD",bound("scot")?"captura vinculada":pkgText("osd"),bound("scot")?GREEN:pkgColor("osd"));'),
        ('box(c,573,202,180,52,"OMEGA / REA",pkgText("omega"),pkgColor("omega"));','box(c,573,202,180,52,"OMEGA / REA",bound("omega")?"sesion vinculada":pkgText("omega"),bound("omega")?GREEN:pkgColor("omega"));'),
        ('box(c,785,114,140,52,"ARA / SCOT","sesiones no vinculadas",AMBER);','box(c,785,114,140,52,"ARA / SCOT",bound("ara")?"identidad verificada":"sin vinculo fresco",bound("ara")?GREEN:AMBER);')])
    edit(j/"com/ape/rendererlab/OmegaActivity.java",[
        ("package com.ape.rendererlab;","package com.ape.rendererlab;\nimport com.ape.crystalagent.R;\nimport com.ape.aure.AureTransport;"),
        ("private Uri media; private String endpoint,credential,profile,session;","private Uri media; private String endpoint,credential,profile,session,deviceBinding;"),
        ('boolean vpsProbe=fixture&&i.getBooleanExtra("vps_probe",false);','boolean vpsProbe=fixture&&OmegaConfigActivity.consumeFixture();\n        if(fixture&&!vpsProbe){finish();return;}'),
        ('''                if(!OmegaConfigActivity.importPrivateBootstrap(this)){finish();return;}
                endpoint=getPreferencesForConfig().getString("endpoint","");
                credential=OmegaConfigActivity.readToken(this);''','''                endpoint="https://iptv-ape.duckdns.org"+ROUTE;
                credential=AureTransport.token(this);deviceBinding=credential==null?null:AureTransport.id(this);'''),
        ('''            endpoint=getPreferencesForConfig().getString("endpoint","");
            credential=OmegaConfigActivity.readToken(this);''','''            endpoint=getPreferencesForConfig().getString("endpoint","https://iptv-ape.duckdns.org"+ROUTE);
            credential=AureTransport.token(this);
            if(credential!=null){endpoint="https://iptv-ape.duckdns.org"+ROUTE;deviceBinding=AureTransport.id(this);}
            else credential=OmegaConfigActivity.readToken(this);'''),
        ('return "https".equals(u.getScheme())&&u.getHost()!=null;','return "https".equals(u.getScheme())&&"iptv-ape.duckdns.org".equals(u.getHost())&&(u.getPort()==-1||u.getPort()==443);'),
        ('c.setRequestMethod("POST");c.setRequestProperty("Authorization","Bearer "+credential);','c.setRequestMethod("POST");c.setRequestProperty("Authorization","Bearer "+credential);\n            if(deviceBinding!=null)c.setRequestProperty("X-APE-Device-ID",deviceBinding);'),
        ('    private void apply(JSONObject c,long n,long sent,int e)throws Exception{','''    private void apply(JSONObject c,long n,long sent,int e)throws Exception{
        if(deviceBinding!=null){JSONObject link=c.getJSONObject("device_binding");if(!deviceBinding.equals(link.getString("device_id"))||!session.equals(link.getString("session")))throw new IllegalArgumentException("device binding");}''')])
    edit(j/"com/ape/rendererlab/OmegaConfigActivity.java",[
        ("package com.ape.rendererlab;","package com.ape.rendererlab;\nimport android.content.Intent;\nimport com.ape.aure.AureTransport;"),
        ('public final class OmegaConfigActivity extends Activity {','''public final class OmegaConfigActivity extends Activity {
    private static final java.util.concurrent.atomic.AtomicBoolean FIXTURE=new java.util.concurrent.atomic.AtomicBoolean(false);
    static boolean consumeFixture(){return FIXTURE.getAndSet(false);}'''),
        ('e.setText(getSharedPreferences("omega_config",MODE_PRIVATE).getString("endpoint",""));','e.setText(getSharedPreferences("omega_config",MODE_PRIVATE).getString("endpoint","https://iptv-ape.duckdns.org/ape/ott/omega-renderer"));'),
        ('if(token==null||!token.matches("[A-Za-z0-9_-]{32,128}"))throw new IllegalArgumentException();','if(AureTransport.token(this)==null&&(token==null||!token.matches("[A-Za-z0-9_-]{32,128}")))throw new IllegalArgumentException();'),
        ('''.putString("cipher",encrypt(token)).putString("profile",(String)p.getSelectedItem()).apply();''','''.putString("profile",(String)p.getSelectedItem()).apply();
            if(token!=null&&token.matches("[A-Za-z0-9_-]{32,128}"))getSharedPreferences("omega_config",MODE_PRIVATE).edit().putString("cipher",encrypt(token)).apply();'''),
        ('        setContentView(l);','''        Button test=new Button(this);test.setText("Prueba OMEGA por API (video sintetico)");l.addView(test);
        test.setOnClickListener(v->{if(AureTransport.token(this)==null){Toast.makeText(this,"Vincula primero AURE",Toast.LENGTH_LONG).show();return;}getSharedPreferences("omega_config",MODE_PRIVATE).edit().putString("profile",(String)p.getSelectedItem()).apply();FIXTURE.set(true);startActivity(new Intent(this,OmegaActivity.class).putExtra("fixture",true));});
        Button bench=new Button(this);bench.setText("Benchmark REA aislado");l.addView(bench);bench.setOnClickListener(v->startActivity(new Intent(this,ProbeActivity.class)));
        setContentView(l);''')])
    edit(j/"com/ape/crystalagent/OttCompanionActivity.kt",[
        ('        button("SCOT: estado y compatibilidad")','''        button("APE AURE: mapa y vinculacion") { startActivity(Intent(this,com.ape.aure.MainActivity::class.java)) }
        button("OMEGA: motor y pruebas") { startActivity(Intent(this,com.ape.rendererlab.OmegaConfigActivity::class.java)) }
        button("SCOT: estado y compatibilidad")''')])
    edit(j/"com/ape/crystalagent/OttCompanionMonitor.kt",[
        ('        val token = getSharedPreferences("ott_companion", MODE_PRIVATE).getString("feedback_token","") ?: ""','''        val installationToken=com.ape.aure.AureTransport.token(this)
        val deviceBinding=if(installationToken!=null)com.ape.aure.AureTransport.id(this) else null
        val token = installationToken ?: (getSharedPreferences("ott_companion", MODE_PRIVATE).getString("feedback_token","") ?: "")'''),
        ('                  try {\n                      if(configured) {','                  try {\n                      if(configured) {') ] if False else [
        ('        val token = getSharedPreferences("ott_companion", MODE_PRIVATE).getString("feedback_token","") ?: ""','''        val installationToken=com.ape.aure.AureTransport.token(this)
        val deviceBinding=if(installationToken!=null)com.ape.aure.AureTransport.id(this) else null
        val token = installationToken ?: (getSharedPreferences("ott_companion", MODE_PRIVATE).getString("feedback_token","") ?: "")'''),
        ('                    val scot=ScotObservationBridge.read(this@OttCompanionMonitor)','                    val scot=ScotObservationBridge.read(this@OttCompanionMonitor)\n                    val capture=scot.optString("scot_capture_session","")\n                    scot.remove("scot_capture_session")\n                    scotBinding=if(deviceBinding!=null && capture.matches(Regex("[a-f0-9]{32}")))capture else null'),
        ('        worker.execute {','        worker.execute {\n            var scotBinding: String? = null'),
        ('                        c.setRequestProperty("Authorization","Bearer "+token)','''                        c.setRequestProperty("Authorization","Bearer "+token)
                        if(deviceBinding!=null)c.setRequestProperty("X-APE-Device-ID",deviceBinding)
                        if(scotBinding!=null)c.setRequestProperty("X-APE-SCOT-Session",scotBinding)'''),
        ('response.optString("session_id")==sid && response.optLong("seq")==current)','response.optString("session_id")==sid && response.optLong("seq")==current &&\n                            (deviceBinding==null || (response.optJSONObject("device_binding")?.optString("device_id")==deviceBinding && response.optJSONObject("device_binding")?.optString("session")==sid)))')])
    edit(j/"com/ape/liveosd/ScotStatus.java",[
        ('    private static volatile boolean running;','    private static volatile boolean running;\n    private static String captureId=null;'),
        ('    static void start(){last=null;running=true;}','    static synchronized void start(){last=null;captureId=java.util.UUID.randomUUID().toString().replace("-","");running=true;}'),
        ('    static void stop(){running=false;last=null;}','    static synchronized void stop(){running=false;last=null;captureId=null;}'),
        ('    static void clearFrame(){last=null;}','    static synchronized void clearFrame(){last=null;}'),
        ('    static void publish(Snapshot s){if(running)last=s;}','    static synchronized void publish(Snapshot s){if(running)last=s;}'),
        ('    static JSONObject read(){','    static synchronized JSONObject read(){'),
        ('            j.put("scot_state",state);','            j.put("scot_state",state);\n            if(running&&captureId!=null)j.put("scot_capture_session",captureId);')])
    edit(j/"com/ape/crystalagent/ScotObservationBridge.kt",[
        ('            if(sample!=null) for(k in fields) {','''            if(sample!=null && route=="embedded") {
                val capture=sample.optString("scot_capture_session","")
                if(capture.matches(Regex("[a-f0-9]{32}")))out.put("scot_capture_session",capture)
            }
            if(sample!=null) for(k in fields) {''')])
    edit(j/"com/ape/liveosd/ScotCompatibility.java",[
        ('        try {\n            PackageManager pm=c.getPackageManager();','        try {\n            if(c.getSharedPreferences("unified_components",Context.MODE_PRIVATE).getBoolean("embedded_scot",false))return false;\n            PackageManager pm=c.getPackageManager();')])
    edit(j/"com/ape/liveosd/MainActivity.java",[
        ('        button(l,"Volver a APE Unified",()->finish());','''        button(l,"Migrar a SCOT integrado (requiere autorizacion Android)",()->{
          new android.app.AlertDialog.Builder(this).setTitle("SCOT integrado").setMessage("Deten primero la captura de la aplicacion anterior. Se solicitaran permisos propios; conserva la aplicacion anterior como respaldo.").setNegativeButton("Cancelar",null).setPositiveButton("Continuar",(d,w)->{getSharedPreferences("unified_components",MODE_PRIVATE).edit().putBoolean("embedded_scot",true).apply();recreate();}).show();
        });
        button(l,"Volver a APE Unified",()->finish());'''),
        ('    button(l,"Volver a OTT",()->finish());','''    button(l,"Restaurar compatibilidad SCOT anterior",()->{stopService(new Intent(this,ScotService.class));getSharedPreferences("unified_components",MODE_PRIVATE).edit().remove("embedded_scot").apply();recreate();});
    button(l,"Volver a OTT",()->finish());''')])
    edit(j/'com/ape/crystalagent/GrainXReadback.kt',[('        val token=prefs.getString("feedback_token","")?:""', '        val installationToken=com.ape.aure.AureTransport.token(app)\n        val token=installationToken ?: (prefs.getString("feedback_token","")?:"")\n        val endpoint=if(installationToken!=null)"https://iptv-ape.duckdns.org/ape/ott/aure-grain-config" else ENDPOINT'), ('val c=URL(ENDPOINT).openConnection() as HttpsURLConnection', 'val c=URL(endpoint).openConnection() as HttpsURLConnection'), ('c.setRequestProperty("Authorization","Bearer "+token)', 'c.setRequestProperty("Authorization","Bearer "+token)\n                    if(installationToken!=null)c.setRequestProperty("X-APE-Device-ID",com.ape.aure.AureTransport.id(app))'), ('require(prefs.getString("feedback_token","")==token)', 'require((com.ape.aure.AureTransport.token(app) ?: prefs.getString("feedback_token",""))==token)')])
    edit(j/'com/ape/aure/AureTransport.java',[('static String token(Context c){try{', 'static String token(Context c){return readCredential(c,"cipher","ape_aure_token_v1");}\n    static String ownerToken(Context c){return readCredential(c,"owner_cipher","ape_aure_owner_view_v1");}\n    private static String readCredential(Context c,String field,String alias){try{'), ('String s=prefs(c).getString("cipher","");', 'String s=prefs(c).getString(field,"");'), ('ks.getKey("ape_aure_token_v1",null)', 'ks.getKey(alias,null)')])
    edit(j/'com/ape/aure/MainActivity.java',[('button(root,"Volver a control Unified",v->finish());', 'button(root,"Volver a control Unified",v->finish());\n        button(root,"Vista de todos los dispositivos (administrador)",v->configureOwner());\n        button(root,"Volver a vista de este dispositivo",v->{prefs.edit().remove("owner_cipher").apply();});'), ('private static SecretKey key()throws Exception{', 'private static SecretKey key()throws Exception{return keyFor(KEY);}\n    private static SecretKey keyFor(String alias)throws Exception{'), ('if(!ks.containsAlias(KEY)){', 'if(!ks.containsAlias(alias)){'), ('new KeyGenParameterSpec.Builder(KEY,', 'new KeyGenParameterSpec.Builder(alias,'), ('ks.getKey(KEY,null);', 'ks.getKey(alias,null);'), ('    private void pairInstallation(String ticket){', '    private void configureOwner(){\n        EditText e=new EditText(this);e.setSingleLine();e.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);e.setHint("Credencial privada del administrador");\n        new AlertDialog.Builder(this).setTitle("Vista de flota de solo lectura").setMessage("Esta credencial no se utilizara para enviar telemetria ni para controlar sesiones.").setView(e).setNegativeButton("Cancelar",null)\n          .setPositiveButton("Validar",(d,w)->{String t=e.getText().toString().trim();e.setText("");if(!t.matches("[A-Za-z0-9_-]{32,128}")||busy||closed)return;\n            busy=true;worker.execute(()->{try{\n                JSONObject v=AureTransport.request("aure-topology",t,null);\n                if(!"ape.aure.topology/1".equals(v.optString("schema"))||!"owner".equals(v.optString("scope")))throw new IOException("owner scope");\n                Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.ENCRYPT_MODE,keyFor("ape_aure_owner_view_v1"));\n                String value=Base64.encodeToString(c.getIV(),Base64.NO_WRAP)+":"+Base64.encodeToString(c.doFinal(t.getBytes(StandardCharsets.UTF_8)),Base64.NO_WRAP);\n                prefs.edit().putString("owner_cipher",value).commit();runOnUiThread(()->{if(!closed){busy=false;status.setText("Vista de flota autorizada.");}});\n            }catch(Exception ex){runOnUiThread(()->{if(!closed){busy=false;status.setText("Credencial de administrador rechazada.");}});}});}).show();\n    }\n    private void pairInstallation(String ticket){')])
    edit(j/'com/ape/aure/ConnectivityService.java',[('topology=t.toString();lastReceipt=SystemClock.elapsedRealtime();state="ONLINE";failures=0;', '// Optional administrative fleet view uses GET only and never replaces the scoped heartbeat.\n            String owner=AureTransport.ownerToken(this);\n            if(owner!=null)try{JSONObject fleet=AureTransport.request("aure-topology",owner,null);if("owner".equals(fleet.optString("scope"))&&"ape.aure.topology/1".equals(fleet.optString("schema")))t=fleet;}catch(Exception ignored){}\n            topology=t.toString();lastReceipt=SystemClock.elapsedRealtime();state="ONLINE";failures=0;')])
    # Only hashes of private source, never contents. No secrets in receipt.
    report={"schema":"ape.unified.integration.source/1","base_apk_sha256":digest(apk),"base_version_code":689,"candidate_version_code":690,"fixture_sha256":digest(a.fixture),"media3":"1.3.1","changed_files":changed,"added_files":added,"no_private_source_published":True}
    (dest/"integration-source-receipt.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print("INTEGRATED_SOURCE_READY",len(changed),len(added),dest)
if __name__=="__main__":main()
