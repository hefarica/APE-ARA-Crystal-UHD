package com.ape.rendererlab;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;
import android.view.Display;
import android.view.TextureView;
import android.view.WindowManager;
import androidx.annotation.OptIn;
import androidx.media3.common.C;
import androidx.media3.common.Effect;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.DecoderCounters;
import androidx.media3.exoplayer.analytics.AnalyticsListener;
import androidx.media3.ui.PlayerView;
import com.ape.rea.ReaAdaptiveEffect;
import com.ape.rea.ReaState;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Pattern;

/** Owns only its explicitly delegated video session. API never receives a source URL or credentials. */
@OptIn(markerClass=UnstableApi.class)
public final class OmegaActivity extends Activity {
    private static final String TAG="APE-OMEGA-ACT";
    private static final String ROUTE="/ape/ott/omega-renderer";
    private final Handler h=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private ExoPlayer player; private PlayerView view; private ReaState rea;
    private Uri media; private String endpoint,credential,profile,session;
    private boolean fixture,first,active,inFlight,closed,visible,hw,failed,transitioning;
    private volatile long lastFrame; private long seq,deadline,firstAt,drawBase; private int dropBase,epoch=1;
    private String pendingCommand,pendingAction;
    private int width,height; private float fps; private boolean hdr=true,protectedMedia=true;
    private long started; private int generation; private long lastTextureUpdate;
    private int renderedOffset,droppedOffset;
    private OmegaVariant variant;
    private static final String MASTER_REVISION="753e075957d65d832a1bf334e5e3edc35d0b0a288cdd20e3c55328cab5f01174";
    private static final Pattern TOKEN=Pattern.compile("[A-Za-z0-9_-]{32,128}");
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setContentView(R.layout.omega_player);view=findViewById(R.id.omega_player);
        view.setUseController(false);
        Intent i=getIntent();fixture=i.getBooleanExtra("fixture",false)&&!Intent.ACTION_VIEW.equals(i.getAction());
        boolean vpsProbe=fixture&&i.getBooleanExtra("vps_probe",false);
        if(fixture){
            if(vpsProbe){
                if(!OmegaConfigActivity.importPrivateBootstrap(this)){finish();return;}
                endpoint=getPreferencesForConfig().getString("endpoint","");
                credential=OmegaConfigActivity.readToken(this);
                profile=getPreferencesForConfig().getString("profile","P4");
            }else{
                endpoint="http://127.0.0.1:18789"+ROUTE;credential=i.getStringExtra("lab_token");
                // The typed variant is bound to P3; the untyped loopback fixture stays on P4.
                profile=i.getBooleanExtra("variant",false)?"P3":"P4";
            }
            media=Uri.parse("asset:///synthetic.mp4");
        }else{
            media=i.getData();
            if(!Intent.ACTION_VIEW.equals(i.getAction())||media==null||!("https".equals(media.getScheme())||"http".equals(media.getScheme()))||media.getHost()==null){finish();return;}
            endpoint=getPreferencesForConfig().getString("endpoint","");
            credential=OmegaConfigActivity.readToken(this);
            profile=getPreferencesForConfig().getString("profile","P4");
            if(!validEndpoint(endpoint,false)||credential==null||!TOKEN.matcher(credential).matches()){
                startActivity(new Intent(this,OmegaConfigActivity.class));finish();return;
            }
        }
        if(!validEndpoint(endpoint,fixture&&!vpsProbe)||credential==null||!TOKEN.matcher(credential).matches()||!profile.matches("P[0-5](\\.5)?")){finish();return;}
        // Optional typed variant: strict asset, same profile, exact recipe. Off by default.
        if(i.getBooleanExtra("variant",false)){
            try{
                variant=OmegaVariant.load(this,"omega-variant-p3-l1.json");
                if(!profile.equals(variant.profile())){Log.w(TAG,"VARIANT_PROFILE_MISMATCH profile="+profile);finish();return;}
                Log.i(TAG,"VARIANT "+variant.id()+" sha256="+variant.sha256()+" engine="+variant.engine()+" controls="+variant.denoise()+","+variant.sharpen()+","+variant.vibrance()+","+variant.contrast());
            }catch(Exception ex){Log.w(TAG,"VARIANT_REJECTED "+ex.getClass().getSimpleName());finish();return;}
        }
        session=UUID.randomUUID().toString();started=SystemClock.elapsedRealtime();openNative(0);
        Log.i(TAG,"SESSION "+session+" profile="+profile+" generation="+generation+" variant="+(variant==null?"none":variant.id())+" fixture="+fixture);
        h.postDelayed(ticker,700);
        if(fixture)h.postDelayed(()->{Log.i(TAG,"COMPLETE fixture=true");finish();},22000);
    }
    private android.content.SharedPreferences getPreferencesForConfig(){return getSharedPreferences("omega_config",MODE_PRIVATE);}
    static boolean validEndpoint(String s,boolean fixture){
        try{Uri u=Uri.parse(s);
            if(u.getUserInfo()!=null||u.getQuery()!=null||u.getFragment()!=null||!ROUTE.equals(u.getPath()))return false;
            if(fixture)return "http".equals(u.getScheme())&&"127.0.0.1".equals(u.getHost())&&u.getPort()==18789;
            return "https".equals(u.getScheme())&&u.getHost()!=null;
        }catch(Exception e){return false;}
    }
    private boolean hardware(String name){
        try{for(MediaCodecInfo c:new MediaCodecList(MediaCodecList.ALL_CODECS).getCodecInfos())if(c.getName().equals(name))return android.os.Build.VERSION.SDK_INT>=29&&c.isHardwareAccelerated();}
        catch(Exception e){}return false;
    }
    private void releasePlayer(){if(player!=null){
        renderedOffset=rendered();droppedOffset=dropped();view.setPlayer(null);player.release();player=null;
    }}
    private void openNative(long position){openGraph(position,null);}
    private void openGraph(long position,ReaState effect){
        int g=++generation;
        releasePlayer();first=false;firstAt=0;lastFrame=0;hw=false;width=height=0;fps=0;hdr=true;protectedMedia=true;rea=effect;active=effect!=null;
        transitioning=active;if(!active)deadline=0;
        player=new ExoPlayer.Builder(this).build();view.setPlayer(player);
        // Media3 must build the effects graph before preparing its MediaCodec output surface.
        if(effect!=null)player.setVideoEffects(Collections.<Effect>singletonList(new ReaAdaptiveEffect(this,effect,false)));
        player.setVideoFrameMetadataListener((pts,release,format,mediaFormat)->{if(g==generation)lastFrame=SystemClock.elapsedRealtime();});
        player.addAnalyticsListener(new AnalyticsListener(){
            @Override public void onVideoDecoderInitialized(EventTime t,String name,long initializedTimestampMs,long initializationDurationMs){
                if(g==generation){hw=hardware(name);Log.i(TAG,"DECODER hardware="+hw);}
            }
        });
        player.addListener(new Player.Listener(){
            @Override public void onRenderedFirstFrame(){if(g==generation){first=true;if(firstAt==0)firstAt=SystemClock.elapsedRealtime();}}
            @Override public void onPlayerError(PlaybackException e){
                if(g==generation){Log.w(TAG,"PLAYER_ERROR code="+e.errorCode);if(active)recover("player_error");else failed=true;}
            }
        });
        player.setMediaItem(MediaItem.fromUri(media));
        if(fixture)player.setRepeatMode(Player.REPEAT_MODE_ONE);
        if(position>0)player.seekTo(position);
        player.prepare();player.play();
    }
    private void recover(String reason){
        if(closed||!active)return;
        long pos=player==null?0:player.getCurrentPosition();
        boolean live=player!=null&&player.isCurrentMediaItemLive();
        active=false;transitioning=false;failed=true;deadline=0;
        Log.w(TAG,"ROLLBACK "+reason+" native=true");
        // Recreate native decoder/surface after a GL failure; never retry a failed graph in this session.
        openNative(live?0:Math.max(0,pos));
    }
    private boolean sampleVisible(){
        if(!(view.getVideoSurfaceView() instanceof TextureView))return false;
        TextureView t=(TextureView)view.getVideoSurfaceView();
        if(!t.isAvailable()||protectedMedia)return false;
        Bitmap b=null;
        try{
            b=t.getBitmap(96,54);if(b==null)return false;
            double sum=0,sq=0;int n=b.getWidth()*b.getHeight();
            for(int y=0;y<b.getHeight();y++)for(int x=0;x<b.getWidth();x++){
                int p=b.getPixel(x,y);double l=.2126*((p>>16)&255)+.7152*((p>>8)&255)+.0722*(p&255);sum+=l;sq+=l*l;
            }
            double mean=sum/n,sd=Math.sqrt(Math.max(0,sq/n-mean*mean));
            return mean>8&&sd>8;
        }catch(Exception e){return false;}finally{if(b!=null)b.recycle();}
    }
    private void format(){
        Format f=player.getVideoFormat();if(f==null)return;
        if(f.width>0&&f.height>0){
            if(width>0&&(width!=f.width||height!=f.height)){
                if(active){recover("format_change");}
                epoch++;pendingCommand=null;pendingAction=null;
            }
            width=f.width;height=f.height;
        }
        if(f.frameRate>0&&Float.isFinite(f.frameRate))fps=f.frameRate;
        protectedMedia=f.drmInitData!=null;
        hdr=f.colorInfo==null?!fixture:f.colorInfo.colorTransfer==C.COLOR_TRANSFER_ST2084||f.colorInfo.colorTransfer==C.COLOR_TRANSFER_HLG;
        if(fixture){protectedMedia=false;hdr=false;}
    }
    private int rendered(){DecoderCounters c=player==null?null:player.getVideoDecoderCounters();if(c==null)return renderedOffset;c.ensureUpdated();return renderedOffset+Math.max(0,c.renderedOutputBufferCount);}
    private int dropped(){DecoderCounters c=player==null?null:player.getVideoDecoderCounters();if(c==null)return droppedOffset;c.ensureUpdated();return droppedOffset+Math.max(0,c.droppedBufferCount);}
    private long draws(){return rea==null?0:rea.renderedFrames;}
    private JSONObject observation()throws Exception{
        format();visible=sampleVisible();long now=SystemClock.elapsedRealtime();
        ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();((ActivityManager)getSystemService(ACTIVITY_SERVICE)).getMemoryInfo(m);
        PowerManager p=(PowerManager)getSystemService(POWER_SERVICE);
        int thermal=android.os.Build.VERSION.SDK_INT>=29?p.getCurrentThermalStatus():-1;
        Display.Mode mode=getWindowManager().getDefaultDisplay().getMode();
        return new JSONObject().put("width",width).put("height",height).put("fps",fps)
         .put("buffer_ms",Math.max(0L,Math.min(900000L,player.getBufferedPosition()-player.getCurrentPosition())))
         .put("ram_mib",Math.min(65536L,m.availMem/1048576L)).put("thermal",thermal)
         .put("rendered",rendered()).put("dropped",dropped()).put("effect_draws",draws())
         .put("output_width",rea==null?0:rea.outputWidth).put("output_height",rea==null?0:rea.outputHeight)
         .put("hdmi_width",mode.getPhysicalWidth()).put("hdmi_height",mode.getPhysicalHeight()).put("hdmi_hz",mode.getRefreshRate())
         .put("epoch",epoch).put("sample_age_ms",0).put("frame_elapsed_ms",lastFrame==0?120000L:Math.min(120000L,Math.max(0L,now-lastFrame)))
         .put("playing",player.isPlaying()).put("first_frame",first).put("protected",protectedMedia)
         .put("hdr",hdr).put("fixture",fixture).put("surface_visible",visible).put("hw_decoder",hw)
         .put("progressive_known",fixture).put("progressive",fixture);
    }
    private JSONObject ack(JSONObject obs)throws Exception{
        if(pendingCommand==null)return null;
        long delta=Math.max(0,obs.getLong("effect_draws")-drawBase);int dd=Math.max(0,obs.getInt("dropped")-dropBase);
        String result="observed";
        if(!"hold_native".equals(pendingAction))result=active&&visible&&delta>0&&dd<=2?"applied":failed?"rejected":"bypassed";
        JSONObject a=new JSONObject().put("command_id",pendingCommand).put("result",result)
         .put("draws_delta",Math.min(100000L,delta)).put("visible",visible).put("dropped_delta",Math.min(100000,dd)).put("epoch",epoch);
        Log.i(TAG,"ACK "+a.toString());
        return a;
    }
    private final Runnable ticker=new Runnable(){public void run(){
        if(closed||player==null)return;
        if(active&&SystemClock.elapsedRealtime()>=deadline)recover("ttl_expired");
        if(!inFlight){
            try{
                JSONObject obs=observation();
                if(fixture)Log.i(TAG,"OBS "+obs.toString());
                if(variant!=null)Log.i(TAG,"VARIANT_OBS "+obs.toString());
                if(transitioning){
                    // Do not send a premature negative receipt while the new graph has not presented its first frame.
                    if(active&&first&&hw&&!hdr&&!protectedMedia&&visible&&draws()>0&&player.isPlaying()){
                        transitioning=false;Log.i(TAG,"GRAPH_READY draws="+draws()+" generation="+generation);
                    }else if(active&&SystemClock.elapsedRealtime()<deadline){
                        h.postDelayed(this,180);return;
                    }else if(active){recover("graph_start_timeout");obs=observation();}
                }
                if(active&&(protectedMedia||hdr||!hw||!visible||lastFrame==0||SystemClock.elapsedRealtime()-lastFrame>1500L)){
                    recover("local_watchdog");obs=observation();
                }
                JSONObject a=ack(obs);long requestSeq=++seq,requestAt=SystemClock.elapsedRealtime();int e=epoch;
                JSONObject q=new JSONObject().put("schema","ape.omega.observe/1").put("session",session).put("seq",requestSeq)
                    .put("profile",profile).put("observation",obs).put("ack",a==null?JSONObject.NULL:a);
                inFlight=true;
                worker.execute(()->{JSONObject reply=null;try{reply=post(q);}catch(Exception ex){Log.w(TAG,"API unavailable "+ex.getClass().getSimpleName());}
                    final JSONObject cmd=reply;h.post(()->{inFlight=false;if(closed||e!=epoch||requestSeq!=seq)return;
                        if(cmd==null){pendingCommand=null;if(active)recover("api_unavailable");session=UUID.randomUUID().toString();seq=0;return;}
                        try{apply(cmd,requestSeq,requestAt,e);}catch(Exception ex){Log.w(TAG,"COMMAND_REJECTED");pendingCommand=null;if(active)recover("invalid_command");session=UUID.randomUUID().toString();seq=0;}
                    });
                });
            }catch(Exception ex){Log.w(TAG,"OBSERVATION_FAILED "+ex.getClass().getSimpleName());}
        }
        h.postDelayed(this,850);
    }};
    private JSONObject post(JSONObject q)throws Exception{
        byte[] body=q.toString().getBytes(StandardCharsets.UTF_8);
        if(body.length>8192)throw new IllegalArgumentException();
        HttpURLConnection c=(HttpURLConnection)new URL(endpoint).openConnection();
        try{c.setInstanceFollowRedirects(false);c.setConnectTimeout(1000);c.setReadTimeout(1000);c.setUseCaches(false);
            c.setRequestMethod("POST");c.setRequestProperty("Authorization","Bearer "+credential);
            c.setRequestProperty("Content-Type","application/json");c.setDoOutput(true);c.setFixedLengthStreamingMode(body.length);
            try(java.io.OutputStream out=c.getOutputStream()){out.write(body);}
            if(c.getResponseCode()!=200)throw new java.io.IOException("API HTTP");
            try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){
                byte[] chunk=new byte[1024];int n;while((n=in.read(chunk))!=-1){if(out.size()+n>8192)throw new java.io.IOException("API size");out.write(chunk,0,n);}
                return new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
            }
        }finally{c.disconnect();}
    }
    private double bounded(JSONObject c,String key)throws Exception{
        double v=c.getDouble(key);if(!Double.isFinite(v)||v<0||v>1)throw new IllegalArgumentException(key);return v;
    }
    private void apply(JSONObject c,long n,long sent,int e)throws Exception{
        if(!"ape.omega.command/1".equals(c.getString("schema"))||!session.equals(c.getString("session"))||
            !profile.equals(c.getString("profile"))||c.getLong("seq")!=n||c.getInt("epoch")!=e||
            c.getBoolean("fixture")!=fixture||c.getBoolean("reencode")||!c.getBoolean("source_locked"))throw new IllegalArgumentException();
        String action=c.getString("action"),id=c.getString("command_id");UUID.fromString(id);
        long ttl=c.getLong("ttl_ms"),now=SystemClock.elapsedRealtime();
        long maxTtl="trial_spatial".equals(action)&&!fixture?8000:2500;
        if(ttl<1||ttl>maxTtl||now-sent>=ttl)throw new IllegalArgumentException("ttl");
        if(!"hold_native".equals(action)&&!"trial_spatial".equals(action)&&!"keep_spatial".equals(action))throw new IllegalArgumentException("action");
        if("hold_native".equals(action)){
            if(active)recover("server_hold_native");
        }else if(!failed&&first&&hw&&!hdr&&!protectedMedia&&visible&&width>0&&height>0&&width<=1920&&height<=1080){
            JSONObject f=c.getJSONObject("controls");
            if(!"rea_spatial_gles".equals(f.getString("engine"))||!"native_texture_then_display".equals(f.getString("scale_mode"))||f.getInt("quality")!=0||!MASTER_REVISION.equals(f.getString("master_revision")))throw new IllegalArgumentException("engine or master");
            if(variant!=null&&!variant.matches(f))throw new IllegalArgumentException("variant mismatch");
            float dn=(float)bounded(f,"denoise"),sh=(float)bounded(f,"sharpen"),vi=(float)bounded(f,"vibrance"),co=(float)bounded(f,"contrast");
            if(!active){
                ReaState candidate=new ReaState();
                if(variant!=null){variant.apply(candidate);}else{
                    candidate.quality=0;candidate.qualityCeiling=0;candidate.scaleLevel=0;
                    candidate.maxProcessingHeight=1080;candidate.memoryBudgetBytes=64L*1024*1024;
                    candidate.denoise=dn;candidate.sharpen=sh;candidate.vibrance=vi;candidate.contrast=co;
                }
                long pos=player.isCurrentMediaItemLive()?0:Math.max(0,player.getCurrentPosition());
                deadline=sent+ttl;
                try{openGraph(pos,candidate);}
                catch(RuntimeException ex){if(active)recover("attach_failed");else failed=true;}
            }else{rea.denoise=dn;rea.sharpen=sh;rea.vibrance=vi;rea.contrast=co;deadline=sent+ttl;}
        }
        pendingCommand=id;pendingAction=action;drawBase=transitioning?0:draws();dropBase=dropped();
        Log.i(TAG,"CMD seq="+n+" action="+action+" active="+active+" variant="+(variant==null?"none":variant.id())+" id="+id+" epoch="+e+" ttl_ms="+ttl+" previous_ack_accepted="+c.optBoolean("previous_ack_accepted"));
    }
    @Override protected void onDestroy(){closed=true;h.removeCallbacksAndMessages(null);worker.shutdownNow();releasePlayer();super.onDestroy();}
}