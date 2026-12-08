package com.ape.aure;
import android.app.*;
import android.content.*;
import android.os.*;
import android.util.Log;
import java.util.UUID;
import java.util.concurrent.*;
import org.json.*;
/** User-visible foreground monitor. 5 s between successful heartbeats, bounded retry. */
public final class ConnectivityService extends Service {
    private static final String TAG="APE-AURE-LIVE";private static final int NOTIFICATION=294;
    private ScheduledExecutorService worker;private volatile boolean closed,started;private String session;private long seq,lastInventory,lastRtt=-1;private JSONObject cached;private String lastInventoryKey="";private int failures;
    static volatile String topology=null;static volatile long lastReceipt=0;static volatile String state="STOPPED";
    @Override public void onCreate(){super.onCreate();session=UUID.randomUUID().toString().replace("-","");NotificationManager nm=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);if(Build.VERSION.SDK_INT>=26)nm.createNotificationChannel(new NotificationChannel("aure_live","APE connectivity",NotificationManager.IMPORTANCE_LOW));
        Intent i=new Intent(this,MainActivity.class);PendingIntent pi=PendingIntent.getActivity(this,0,i,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder n=Build.VERSION.SDK_INT>=26?new Notification.Builder(this,"aure_live"):new Notification.Builder(this);
        n.setSmallIcon(android.R.drawable.stat_notify_sync).setContentTitle("APE AURE | Monitor de conectividad").setContentText("Telemetria numerica y estado de conexion").setOngoing(true).setContentIntent(pi);
        startForeground(NOTIFICATION,n.build());state="CONNECTING";worker=Executors.newSingleThreadScheduledExecutor();
    }
    @Override public int onStartCommand(Intent i,int f,int id){if(!closed&&!started&&worker!=null){started=true;worker.execute(this::tick);}return START_NOT_STICKY;}
    private void tick(){
        if(closed)return;String token=AureTransport.token(this);if(token==null){state="NOT_ENROLLED";stopSelf();return;}
        long delay=5000;try{
            long now=SystemClock.elapsedRealtime();boolean refresh=cached==null||now-lastInventory>=60000||AureTransport.prefs(this).getBoolean("refresh_inventory",false);
            if(refresh){cached=AureTransport.inventory(this);lastInventory=now;AureTransport.prefs(this).edit().remove("refresh_inventory").apply();}
            String invKey=cached.getJSONObject("packages").toString()+"|"+cached.getBoolean("include_preview");
            if(!invKey.equals(lastInventoryKey)){JSONObject p=AureTransport.request("aure-reconcile",token,cached);if(!"ape.aure.plan/1".equals(p.optString("schema")))throw new IllegalStateException("plan");lastInventoryKey=invKey;Log.i(TAG,"RECONCILE "+p.optString("workflow_request"));}
            long current=++seq;
            JSONObject q=new JSONObject().put("schema","ape.aure.heartbeat/1").put("device_id",AureTransport.id(this)).put("session",session).put("seq",current).put("manufacturer",AureTransport.label(Build.MANUFACTURER)).put("model",AureTransport.label(Build.MODEL)).put("inventory",cached).put("metrics",AureTransport.metrics(this,lastRtt));
            long sent=SystemClock.elapsedRealtime();JSONObject r=AureTransport.request("aure-heartbeat",token,q);lastRtt=SystemClock.elapsedRealtime()-sent;
            if(!"ape.aure.heartbeat.receipt/1".equals(r.getString("schema"))||r.getLong("seq")!=current||!AureTransport.id(this).equals(r.getString("device_id")))throw new IllegalStateException("receipt");
            JSONObject t=r.getJSONObject("topology");if(!"ape.aure.topology/1".equals(t.getString("schema")))throw new IllegalStateException("topology");
            topology=t.toString();lastReceipt=SystemClock.elapsedRealtime();state="ONLINE";failures=0;
            Log.i(TAG,"HEARTBEAT seq="+current+" rtt_ms="+lastRtt+" devices="+t.getJSONArray("devices").length()+" mode=foreground_service");
        }catch(Exception e){state="DISCONNECTED";failures=Math.min(4,failures+1);delay=Math.min(30000,5000L*failures);Log.w(TAG,"HEARTBEAT_FAILED "+e.getClass().getSimpleName());}
        if(!closed)try{worker.schedule(this::tick,delay,TimeUnit.MILLISECONDS);}catch(RejectedExecutionException ignored){}
    }
    @Override public void onDestroy(){closed=true;state="STOPPED";if(worker!=null)worker.shutdownNow();stopForeground(true);super.onDestroy();}
    @Override public IBinder onBind(Intent i){return null;}
}
