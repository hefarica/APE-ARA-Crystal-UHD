package com.ape.aure;
import android.app.ActivityManager;
import android.content.*;
import android.content.pm.*;
import android.net.*;
import android.os.*;
import android.security.keystore.*;
import android.util.Base64;
import android.view.*;
import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.*;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import javax.net.ssl.HttpsURLConnection;
import org.json.*;
final class AureTransport {
    static final String BASE="https://iptv-ape.duckdns.org/ape/ott/";
    static final Map<String,String> PACKAGES=new LinkedHashMap<>(),PLAYERS=new LinkedHashMap<>();
    static {PACKAGES.put("unified","com.ape.crystalagent");PACKAGES.put("osd","com.ape.liveosd");PACKAGES.put("omega","com.ape.rendererlab");PACKAGES.put("aure","com.ape.aure");PLAYERS.put("ott","studio.scillarium.ottnavigator");PLAYERS.put("vlc","org.videolan.vlc");PLAYERS.put("mpv","is.xyz.mpv");PLAYERS.put("kodi","org.xbmc.kodi");PLAYERS.put("tivimate","ar.tvplayer.tv");}
    static SharedPreferences prefs(Context c){return c.getSharedPreferences("aure",Context.MODE_PRIVATE);}
    static synchronized String id(Context c){String s=prefs(c).getString("device_id",null);if(s==null){s=UUID.randomUUID().toString().replace("-","");prefs(c).edit().putString("device_id",s).commit();}return s;}
    static String token(Context c){try{
        String s=prefs(c).getString("cipher","");String[] a=s.split(":");if(a.length!=2)return null;
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);SecretKey k=(SecretKey)ks.getKey("ape_aure_token_v1",null);
        Cipher cp=Cipher.getInstance("AES/GCM/NoPadding");cp.init(Cipher.DECRYPT_MODE,k,new GCMParameterSpec(128,Base64.decode(a[0],Base64.NO_WRAP)));
        return new String(cp.doFinal(Base64.decode(a[1],Base64.NO_WRAP)),StandardCharsets.UTF_8);
    }catch(Exception e){return null;}}
    static String hex(byte[] b){StringBuilder s=new StringBuilder();for(byte x:b)s.append(String.format(Locale.ROOT,"%02x",x&255));return s.toString();}
    static String hash(File f)throws Exception{if(!f.isFile()||f.length()>209715200)throw new IOException("file");MessageDigest d=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)d.update(b,0,n);}return hex(d.digest());}
    static int flags(){return Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;}
    static JSONObject installed(Context c,String p)throws Exception{
        try{PackageInfo i=c.getPackageManager().getPackageInfo(p,flags());ApplicationInfo a=i.applicationInfo;
            String h=null,s=null;try{if(a!=null)h=hash(new File(a.sourceDir));}catch(Exception ignored){}
            try{android.content.pm.Signature[] sig=Build.VERSION.SDK_INT>=28?(i.signingInfo==null?null:i.signingInfo.getApkContentsSigners()):i.signatures;if(sig!=null&&sig.length==1)s=hex(MessageDigest.getInstance("SHA-256").digest(sig[0].toByteArray()));}catch(Exception ignored){}
            return new JSONObject().put("state","installed").put("version_code",Build.VERSION.SDK_INT>=28?i.getLongVersionCode():i.versionCode).put("sha256",h==null?JSONObject.NULL:h).put("signer_sha256",s==null?JSONObject.NULL:s).put("splits",a==null||a.splitSourceDirs==null?0:a.splitSourceDirs.length);
        }catch(PackageManager.NameNotFoundException e){return new JSONObject().put("state","missing");}catch(SecurityException e){return new JSONObject().put("state","unknown");}
    }
    static JSONObject inventory(Context c)throws Exception{
        JSONObject p=new JSONObject();for(Map.Entry<String,String> e:PACKAGES.entrySet())p.put(e.getKey(),installed(c,e.getValue()));
        JSONArray players=new JSONArray();for(Map.Entry<String,String> e:PLAYERS.entrySet())try{c.getPackageManager().getPackageInfo(e.getValue(),0);players.put(e.getKey());}catch(PackageManager.NameNotFoundException|SecurityException ignored){}
        JSONArray abis=new JSONArray();List<String> allowed=Arrays.asList("armeabi-v7a","arm64-v8a","x86","x86_64","armeabi","riscv64");for(String a:Build.SUPPORTED_ABIS)if(allowed.contains(a))abis.put(a);
        return new JSONObject().put("schema","ape.aure.inventory/1").put("device_id",id(c)).put("sdk",Build.VERSION.SDK_INT).put("abis",abis).put("players",players).put("packages",p).put("include_preview",prefs(c).getBoolean("preview",false));
    }
    static String label(String s){if(s==null||s.trim().isEmpty())return "Unknown";s=s.replaceAll("[\\p{Cntrl}]"," ");return s.substring(0,Math.min(64,s.length()));}
    static JSONObject metrics(Context c,long rtt)throws Exception{
        ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();((ActivityManager)c.getSystemService(Context.ACTIVITY_SERVICE)).getMemoryInfo(m);
        PowerManager pm=(PowerManager)c.getSystemService(Context.POWER_SERVICE);int thermal=Build.VERSION.SDK_INT>=29?pm.getCurrentThermalStatus():-1;
        int w=0,h=0;double hz=0;try{Display display=((WindowManager)c.getSystemService(Context.WINDOW_SERVICE)).getDefaultDisplay();Display.Mode mode=display.getMode();w=mode.getPhysicalWidth();h=mode.getPhysicalHeight();hz=mode.getRefreshRate();}catch(Exception ignored){}
        String net="unknown";boolean validated=false;
        try{ConnectivityManager cm=(ConnectivityManager)c.getSystemService(Context.CONNECTIVITY_SERVICE);Network active=cm.getActiveNetwork();NetworkCapabilities cap=active==null?null:cm.getNetworkCapabilities(active);net=cap==null?"none":cap.hasTransport(NetworkCapabilities.TRANSPORT_VPN)?"vpn":cap.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)?"ethernet":cap.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)?"wifi":cap.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)?"cellular":"other";validated=cap!=null&&cap.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);}catch(Exception ignored){}
        return new JSONObject().put("ram_mib",Math.min(262144L,m.availMem/1048576)).put("thermal",thermal).put("display_width",w).put("display_height",h).put("display_hz",hz).put("rtt_ms",rtt<0?JSONObject.NULL:rtt).put("uptime_ms",SystemClock.elapsedRealtime()).put("network",net).put("validated",validated).put("monitor_mode","background_service");
    }
    static JSONObject request(String route,String token,JSONObject payload)throws Exception{
        if(!Arrays.asList("aure-heartbeat","aure-reconcile","aure-topology").contains(route))throw new IOException("route");
        HttpsURLConnection c=(HttpsURLConnection)new URL(BASE+route).openConnection();c.setConnectTimeout(3500);c.setReadTimeout(6500);c.setInstanceFollowRedirects(false);c.setUseCaches(false);c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Accept-Encoding","identity");
        try{if(payload!=null){byte[] b=payload.toString().getBytes(StandardCharsets.UTF_8);if(b.length>16384)throw new IOException("size");c.setRequestMethod("POST");c.setRequestProperty("Content-Type","application/json");c.setDoOutput(true);c.setFixedLengthStreamingMode(b.length);try(OutputStream o=c.getOutputStream()){o.write(b);}}
            if(c.getResponseCode()!=200)throw new IOException("HTTP "+c.getResponseCode());
            ByteArrayOutputStream out=new ByteArrayOutputStream();try(InputStream in=c.getInputStream()){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1){if(out.size()+n>1048576)throw new IOException("response size");out.write(b,0,n);}}
            return new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
        }finally{c.disconnect();}
    }
}
