package com.ape.aure;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.text.InputType;
import android.util.Base64;
import android.view.View;
import android.widget.*;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import javax.net.ssl.HttpsURLConnection;

/** Explicitly consent-based updates of APE-owned packages; no player interception. */
public final class MainActivity extends Activity {
    private static final String BASE="https://iptv-ape.duckdns.org/ape/ott/";
    private static final String CERT="1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2";
    private static final String KEY="ape_aure_token_v1";
    private static final long MAX_APK=100L*1024*1024;
    private static final Map<String,String> PACKAGES=new LinkedHashMap<>(), PLAYERS=new LinkedHashMap<>();
    static {
        PACKAGES.put("unified","com.ape.crystalagent");PACKAGES.put("osd","com.ape.liveosd");
        PACKAGES.put("omega","com.ape.rendererlab");PACKAGES.put("aure","com.ape.aure");
        PLAYERS.put("ott","studio.scillarium.ottnavigator");PLAYERS.put("vlc","org.videolan.vlc");
        PLAYERS.put("mpv","is.xyz.mpv");PLAYERS.put("kodi","org.xbmc.kodi");PLAYERS.put("tivimate","ar.tvplayer.tv");
    }
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private LinearLayout root,rows;private TextView status;private CheckBox preview;private boolean busy,closed;
    private long lastCheck;private SharedPreferences prefs;
    private TextView connectionSummary,deviceDetails;private TopologyView graph;private Spinner devices;
    private JSONArray deviceRows=new JSONArray();private JSONObject latestTopology;private String lastTopologyText="",selectedId="";
    private final android.os.Handler refreshUI=new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable uiTick=new Runnable(){public void run(){if(!closed){refreshTopology();refreshUI.postDelayed(this,1000);}}};
    private void startMonitor(){
        if(token()==null){status.setText("Configura la credencial AURE primero.");return;}
        try{Intent i=new Intent(this,ConnectivityService.class);if(Build.VERSION.SDK_INT>=26)startForegroundService(i);else startService(i);prefs.edit().putBoolean("monitor_enabled",true).apply();}
        catch(Exception e){status.setText("Android no permitió iniciar el monitor.");}
    }
    private void stopMonitor(){prefs.edit().putBoolean("monitor_enabled",false).apply();stopService(new Intent(this,ConnectivityService.class));}
    private void refreshTopology(){
        long age=ConnectivityService.lastReceipt==0?Long.MAX_VALUE:Math.max(0,SystemClock.elapsedRealtime()-ConnectivityService.lastReceipt);
        boolean fresh=age<=20000&&"ONLINE".equals(ConnectivityService.state);
        String raw=ConnectivityService.topology;
        if(raw!=null&&!raw.equals(lastTopologyText))try{
            JSONObject t=new JSONObject(raw);JSONArray a=t.getJSONArray("devices");latestTopology=t;deviceRows=a;lastTopologyText=raw;
            java.util.ArrayList<String> names=new java.util.ArrayList<>();int chosen=0;
            if(selectedId.isEmpty())selectedId=AureTransport.id(this);
            for(int j=0;j<a.length();j++){JSONObject d=a.getJSONObject(j);String id=d.getString("device_id");names.add(d.optString("manufacturer")+" "+d.optString("model")+" | "+d.optString("state")+" | "+id.substring(0,6));if(id.equals(selectedId))chosen=j;}
            if(names.isEmpty())names.add("Sin dispositivos registrados");ArrayAdapter<String> ad=new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,names);devices.setAdapter(ad);devices.setSelection(chosen);
        }catch(Exception ignored){}
        JSONObject d=deviceRows.optJSONObject(devices.getSelectedItemPosition());if(d!=null)selectedId=d.optString("device_id");
        graph.setData(latestTopology,d,age==Long.MAX_VALUE?120000:age,fresh);
        String local="MONITOR "+ConnectivityService.state+" | "+(age==Long.MAX_VALUE?"sin acuse":(age/1000)+" s desde el ultimo acuse");
        if(latestTopology!=null){JSONObject counts=latestTopology.optJSONObject("counts");JSONObject sv=latestTopology.optJSONObject("services");JSONArray sess=latestTopology.optJSONArray("unbound_sessions");
            local+=" | "+(fresh?"datos actuales":"datos anteriores")+" | "+(counts==null?"":counts.optInt("online")+" en linea / "+counts.optInt("stale")+" atrasados / "+counts.optInt("offline")+" sin conexion")+" | VPS "+(sv==null?"?":sv.optString("state"))+" | sesiones sin vinculo: "+(sess==null?0:sess.length());}
        connectionSummary.setText(local);
        if(d==null){deviceDetails.setText("Selecciona un dispositivo cuando se reciba telemetria.");return;}
        JSONObject m=d.optJSONObject("metrics");StringBuilder b=new StringBuilder();
        b.append(d.optString("manufacturer")).append(" / ").append(d.optString("model")).append(" | API ").append(d.optInt("sdk")).append(" | ").append(d.optJSONArray("abis")).append("\n");
        b.append("Pulsos recibidos: ").append(d.optLong("seq")).append(" | Estado: ").append(fresh?d.optString("state"):"DESACTUALIZADO").append("\n");
        if(m!=null)b.append("RAM libre: ").append(m.optString("ram_mib")).append(" MiB | Temperatura (estado): ").append(m.optString("thermal")).append(" | HDMI: ").append(m.optString("display_width")).append(" x ").append(m.optString("display_height")).append(" @ ").append(m.optString("display_hz")).append(" Hz | Red: ").append(m.optString("network")).append(" | RTT: ").append(m.optString("rtt_ms")).append(" ms\n");
        JSONArray pk=d.optJSONArray("packages");if(pk!=null)for(int j=0;j<pk.length();j++){JSONObject q=pk.optJSONObject(j);if(q==null)continue;JSONObject a=q.optJSONObject("observed"),t=q.optJSONObject("desired");b.append(q.optString("id").toUpperCase(Locale.ROOT)).append(" | ").append(q.optString("action")).append(" | instalada ").append(a==null?"?":a.optString("version_code","-")).append(" | hash ").append(a==null?"?":a.optString("sha256","-").substring(0,Math.min(12,a.optString("sha256","-").length()))).append(" | objetivo ").append(t==null?"?":t.optString("sha256","-").substring(0,Math.min(12,t.optString("sha256","-").length()))).append("\n");}
        deviceDetails.setText(b.toString());
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state);prefs=getSharedPreferences("aure",MODE_PRIVATE);
        ScrollView scroll=new ScrollView(this);root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(24,18,24,18);scroll.addView(root);
        TextView title=new TextView(this);title.setText("APE AURE | Centro de conectividad");title.setTextSize(23);root.addView(title);
        TextView device=new TextView(this);device.setText(Build.MANUFACTURER+" / "+Build.MODEL+" | Android API "+Build.VERSION.SDK_INT);root.addView(device);
        button(root,"Configurar API privada",v->configure());
        button(root,"Comprobar todos los componentes",v->{prefs.edit().putBoolean("refresh_inventory",true).apply();check(true);});
        LinearLayout controls=new LinearLayout(this);controls.setOrientation(LinearLayout.HORIZONTAL);button(controls,"Activar monitor en tiempo real",v->startMonitor());button(controls,"Detener monitor",v->stopMonitor());root.addView(controls);
        connectionSummary=new TextView(this);connectionSummary.setTextSize(16);root.addView(connectionSummary);
        devices=new Spinner(this);root.addView(devices);devices.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){public void onItemSelected(AdapterView<?> p,View v,int position,long id){JSONObject d=deviceRows.optJSONObject(position);if(d!=null)selectedId=d.optString("device_id");}public void onNothingSelected(AdapterView<?> p){}});
        graph=new TopologyView(this);root.addView(graph,new LinearLayout.LayoutParams(-1,(int)(310*getResources().getDisplayMetrics().density)));
        deviceDetails=new TextView(this);deviceDetails.setTextSize(15);root.addView(deviceDetails);
        preview=new CheckBox(this);preview.setText("Incluir OMEGA experimental (opcional)");preview.setChecked(prefs.getBoolean("preview",false));
        preview.setOnCheckedChangeListener((b,c)->{prefs.edit().putBoolean("preview",c).putBoolean("refresh_inventory",true).apply();check(true);});root.addView(preview);
        status=new TextView(this);status.setText("Configura la credencial AURE para iniciar el inventario.");root.addView(status);
        rows=new LinearLayout(this);rows.setOrientation(LinearLayout.VERTICAL);root.addView(rows);
        setContentView(scroll);
        // Debug-only controlled ADB enrollment; never accept credentials from exported intents.
        if(importPrivateBootstrap())status.setText("API configurada de forma privada.");
        refreshUI.post(uiTick);
    }
    private void button(LinearLayout parent,String text,View.OnClickListener listener){Button b=new Button(this);b.setText(text);b.setAllCaps(false);b.setOnClickListener(listener);parent.addView(b);}
    @Override protected void onResume(){super.onResume();if(prefs.getBoolean("monitor_enabled",false)&&"STOPPED".equals(ConnectivityService.state))startMonitor();if(!busy&&SystemClock.elapsedRealtime()-lastCheck>1500)check(false);}
    @Override protected void onDestroy(){closed=true;refreshUI.removeCallbacks(uiTick);worker.shutdownNow();super.onDestroy();}
    private static SecretKey key()throws Exception{
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
        if(!ks.containsAlias(KEY)){
            KeyGenerator g=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
            g.init(new KeyGenParameterSpec.Builder(KEY,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());g.generateKey();
        }
        return (SecretKey)ks.getKey(KEY,null);
    }
    private boolean saveToken(String token){try{
        if(!token.matches("[A-Za-z0-9_-]{32,128}"))return false;
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.ENCRYPT_MODE,key());
        String value=Base64.encodeToString(c.getIV(),Base64.NO_WRAP)+":"+Base64.encodeToString(c.doFinal(token.getBytes(StandardCharsets.UTF_8)),Base64.NO_WRAP);
        return prefs.edit().putString("cipher",value).commit();
    }catch(Exception e){return false;}}
    private String token(){try{
        String s=prefs.getString("cipher","");if(s.isEmpty())return null;String[] a=s.split(":");if(a.length!=2)return null;
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(a[0],Base64.NO_WRAP)));
        return new String(c.doFinal(Base64.decode(a[1],Base64.NO_WRAP)),StandardCharsets.UTF_8);
    }catch(Exception e){return null;}}
    private boolean importPrivateBootstrap(){
        if((getApplicationInfo().flags&ApplicationInfo.FLAG_DEBUGGABLE)==0)return false;
        File f=new File(getFilesDir(),"aure-bootstrap.json");if(!f.isFile())return false;
        try{if(f.length()<1||f.length()>1024)return false;JSONObject j=new JSONObject(new String(readFile(f,1024),StandardCharsets.UTF_8));
            if(j.length()>3||!saveToken(j.getString("token")))return false;
            if(j.has("device_id")){String did=j.getString("device_id");if(!did.matches("[a-f0-9]{32}"))return false;prefs.edit().putString("device_id",did).commit();}
            if(j.optBoolean("monitor",false))prefs.edit().putBoolean("monitor_enabled",true).commit();return true;
        }catch(Exception e){return false;}finally{f.delete();}
    }
    private void configure(){
        EditText e=new EditText(this);e.setSingleLine();e.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);e.setHint("Credencial privada AURE");
        new AlertDialog.Builder(this).setTitle("API AURE oficial").setMessage(BASE+"aure-reconcile").setView(e).setNegativeButton("Cancelar",null)
          .setPositiveButton("Guardar y sincronizar",(dialog,which)->{String s=e.getText().toString().trim();e.setText("");if(saveToken(s)){check(true);startMonitor();}else status.setText("Credencial no válida o Keystore no disponible.");}).show();
    }
    private static byte[] readFile(File f,int max)throws Exception{try(InputStream in=new FileInputStream(f)){return readBounded(in,max);}}
    private static byte[] readBounded(InputStream in,int max)throws Exception{ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1){if(out.size()+n>max)throw new IOException("size");out.write(b,0,n);}return out.toByteArray();}
    private static String hex(byte[] b){StringBuilder s=new StringBuilder();for(byte x:b)s.append(String.format(Locale.ROOT,"%02x",x&255));return s.toString();}
    private static String digest(File f)throws Exception{if(!f.isFile()||f.length()>200L*1024*1024)throw new IOException("file");MessageDigest d=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)d.update(b,0,n);}return hex(d.digest());}
    private static long version(PackageInfo p){return Build.VERSION.SDK_INT>=28?p.getLongVersionCode():p.versionCode;}
    private static int flags(){return Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;}
    private static String signer(PackageInfo p)throws Exception{Signature[] sig=Build.VERSION.SDK_INT>=28?(p.signingInfo==null?null:p.signingInfo.getApkContentsSigners()):p.signatures;
        if(sig==null||sig.length!=1)return null;return hex(MessageDigest.getInstance("SHA-256").digest(sig[0].toByteArray()));}
    private JSONObject installed(String packageName)throws Exception{
        try{PackageInfo p=getPackageManager().getPackageInfo(packageName,flags());ApplicationInfo a=p.applicationInfo;
            String hash=null,cert=null;try{if(a!=null)hash=digest(new File(a.sourceDir));}catch(Exception ignored){}try{cert=signer(p);}catch(Exception ignored){}
            return new JSONObject().put("state","installed").put("version_code",version(p)).put("sha256",hash==null?JSONObject.NULL:hash)
                    .put("signer_sha256",cert==null?JSONObject.NULL:cert).put("splits",a==null||a.splitSourceDirs==null?0:a.splitSourceDirs.length);
        }catch(PackageManager.NameNotFoundException e){return new JSONObject().put("state","missing");}
         catch(SecurityException e){return new JSONObject().put("state","unknown");}
    }
    private JSONObject inventory(boolean includePreview)throws Exception{
        JSONObject p=new JSONObject();for(Map.Entry<String,String> e:PACKAGES.entrySet())p.put(e.getKey(),installed(e.getValue()));
        JSONArray players=new JSONArray();for(Map.Entry<String,String> e:PLAYERS.entrySet())try{getPackageManager().getPackageInfo(e.getValue(),0);players.put(e.getKey());}catch(PackageManager.NameNotFoundException|SecurityException ignored){}
        JSONArray abis=new JSONArray();Set<String> allowed=new HashSet<>(Arrays.asList("armeabi-v7a","arm64-v8a","x86","x86_64","armeabi","riscv64"));
        for(String abi:Build.SUPPORTED_ABIS)if(allowed.contains(abi))abis.put(abi);
        String id=AureTransport.id(this);
        return new JSONObject().put("schema","ape.aure.inventory/1").put("device_id",id).put("sdk",Build.VERSION.SDK_INT).put("abis",abis).put("players",players).put("packages",p).put("include_preview",includePreview);
    }
    private HttpsURLConnection connect(String route,String token)throws Exception{
        if(!route.equals("aure-reconcile")&&!route.matches("aure-apk/(unified|osd|omega|aure)"))throw new IOException("route");
        HttpsURLConnection c=(HttpsURLConnection)new URL(BASE+route).openConnection();c.setConnectTimeout(5000);c.setReadTimeout(20000);c.setInstanceFollowRedirects(false);c.setUseCaches(false);
        c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Accept-Encoding","identity");return c;
    }
    private JSONObject post(JSONObject inventory,String token)throws Exception{
        HttpsURLConnection c=connect("aure-reconcile",token);byte[] b=inventory.toString().getBytes(StandardCharsets.UTF_8);if(b.length>8192)throw new IOException("inventory");
        try{c.setRequestMethod("POST");c.setRequestProperty("Content-Type","application/json");c.setDoOutput(true);c.setFixedLengthStreamingMode(b.length);
            try(OutputStream out=c.getOutputStream()){out.write(b);}if(c.getResponseCode()!=200)throw new IOException("API HTTP");
            try(InputStream in=c.getInputStream()){return new JSONObject(new String(readBounded(in,262144),StandardCharsets.UTF_8));}
        }finally{c.disconnect();}
    }
    private void check(boolean manual){if(busy||closed)return;String t=token();if(t==null){if(manual)status.setText("Configura la API privada primero.");return;}
        boolean opt=preview.isChecked();busy=true;lastCheck=SystemClock.elapsedRealtime();status.setText("Inventariando APK, firmas y hashes instalados…");rows.removeAllViews();
        worker.execute(()->{try{JSONObject q=inventory(opt),p=post(q,t);runOnUiThread(()->{if(!closed){busy=false;render(p);}});}
            catch(Exception e){runOnUiThread(()->{if(!closed){busy=false;status.setText("No se pudo verificar la API. No se cambió ninguna APK.");}});}});
    }
    private void render(JSONObject p){try{
        if(!"ape.aure.plan/1".equals(p.getString("schema")))throw new IOException("schema");JSONObject vps=p.getJSONObject("vps");
        status.setText("VPS: "+vps.optString("state","UNVERIFIED")+" | Revisión: "+p.getString("commit").substring(0,12)+" | "+p.optString("workflow_request"));rows.removeAllViews();
        JSONArray list=p.getJSONArray("packages");if(list.length()!=PACKAGES.size())throw new IOException("package count");
        Set<String> seen=new HashSet<>();for(int i=0;i<list.length();i++){JSONObject row=list.getJSONObject(i);String id=row.getString("id");if(!PACKAGES.containsKey(id)||!seen.add(id))throw new IOException("id");
            JSONObject target=row.getJSONObject("desired"),actual=row.getJSONObject("observed");String action=row.getString("action");TextView line=new TextView(this);
            line.setText(id.toUpperCase(Locale.ROOT)+": "+action+" | instalada "+actual.optString("version_code","-")+" → "+target.optString("version_name"));line.setTextSize(18);rows.addView(line);
            if(Arrays.asList("INSTALL","UPDATE","REPAIR").contains(action))button(rows,"Instalar / actualizar "+id,v->confirmDownload(id,target));
        }
        TextView mode=new TextView(this);mode.setText("Reproductores: "+p.getJSONArray("adapters").toString()+"\nAndroid debe autorizar cada instalación. Revisión no equivale a certificación óptica.");rows.addView(mode);
    }catch(Exception e){rows.removeAllViews();status.setText("Respuesta no verificable; sin cambios.");}}
    private void verifyTarget(String id,JSONObject t)throws Exception{
        if(!PACKAGES.get(id).equals(t.getString("package"))||!CERT.equals(t.getString("signer_sha256"))||!"pinned".equals(t.getString("publication"))||!t.getString("sha256").matches("[a-f0-9]{64}"))throw new IOException("identity");
        long v=t.getLong("version_code"),size=t.getLong("size");if(v<1||v>2100000000L||size<1||size>MAX_APK||Build.VERSION.SDK_INT<t.getInt("min_sdk"))throw new IOException("compatibility");
        JSONArray abis=t.getJSONArray("abis");if(abis.length()>0){boolean match=false;for(int i=0;i<abis.length();i++)if(Arrays.asList(Build.SUPPORTED_ABIS).contains(abis.getString(i)))match=true;if(!match)throw new IOException("ABI");}
        JSONObject a=installed(PACKAGES.get(id));String state=a.getString("state");if(state.equals("unknown"))throw new IOException("inventory");
        if(state.equals("installed")){if(!CERT.equals(a.optString("signer_sha256"))||a.getLong("version_code")>v||a.getInt("splits")!=0||a.isNull("sha256"))throw new IOException("installed identity");
            if(a.getLong("version_code")==v&&t.getString("sha256").equals(a.getString("sha256")))throw new IOException("already synchronized");}
    }
    private boolean validArchive(File f,String id,JSONObject t)throws Exception{
        if(!f.isFile()||f.length()!=t.getLong("size")||!digest(f).equals(t.getString("sha256")))return false;
        PackageInfo p=getPackageManager().getPackageArchiveInfo(f.getAbsolutePath(),flags());return p!=null&&PACKAGES.get(id).equals(p.packageName)&&version(p)==t.getLong("version_code")&&CERT.equals(signer(p));
    }
    private void confirmDownload(String id,JSONObject target){if(busy||closed)return;if("preview".equals(target.optString("channel"))&&!preview.isChecked())return;
        new AlertDialog.Builder(this).setTitle("Actualizar "+id).setMessage("Se comprobarán firma, SHA-256, versión y compatibilidad antes de solicitar autorización a Android. No se desinstalará ninguna aplicación.")
          .setNegativeButton("Cancelar",null).setPositiveButton("Verificar y continuar",(d,w)->download(id,target)).show();}
    private void download(String id,JSONObject target){if(busy||closed)return;String t=token();if(t==null)return;busy=true;status.setText("Verificando artefacto "+id+"…");
        worker.execute(()->{try{verifyTarget(id,target);File dir=new File(getCacheDir(),"aure-apks");if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("cache");
            File dest=new File(dir,target.getString("sha256")+".apk");if(!validArchive(dest,id,target)){
                File tmp=File.createTempFile("download-",".part",dir);try{HttpsURLConnection c=connect("aure-apk/"+id,t);
                    try{if(c.getResponseCode()!=200)throw new IOException("artifact");long size=target.getLong("size"),total=0;
                        try(InputStream in=c.getInputStream();OutputStream out=new FileOutputStream(tmp)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1){total+=n;if(total>size)throw new IOException("size");out.write(b,0,n);}if(total!=size)throw new IOException("truncated");}
                    }finally{c.disconnect();}
                    if(!validArchive(tmp,id,target))throw new IOException("hash/signature");if(dest.exists()&&!dest.delete())throw new IOException("cache");if(!tmp.renameTo(dest))throw new IOException("cache rename");
                }finally{tmp.delete();}}
            verifyTarget(id,target);runOnUiThread(()->{if(!closed){busy=false;offerInstall(dest,id,target);}});
        }catch(Exception e){runOnUiThread(()->{if(!closed){busy=false;status.setText("Actualización bloqueada o ya sincronizada. Vuelve a comprobar; no se modificó ninguna APK.");}});}});
    }
    private void offerInstall(File dest,String id,JSONObject target){if(isFinishing()||!hasWindowFocus())return;
        new AlertDialog.Builder(this).setTitle("APK verificada: "+id).setMessage("Android solicitará confirmación de instalación.").setNegativeButton("Ahora no",null).setPositiveButton("Instalar",(d,w)->{
            try{if(Build.VERSION.SDK_INT>=26&&!getPackageManager().canRequestPackageInstalls()){startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+getPackageName())));return;}
                Uri u=Uri.parse("content://com.ape.aure.updates/apk/"+dest.getName());startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(u,"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));lastCheck=0;prefs.edit().putBoolean("refresh_inventory",true).apply();
            }catch(Exception e){status.setText("El instalador requiere autorización o no es compatible con este sistema.");}}).show();
    }
}
