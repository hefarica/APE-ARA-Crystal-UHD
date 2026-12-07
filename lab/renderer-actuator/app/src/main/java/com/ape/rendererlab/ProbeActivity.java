package com.ape.rendererlab;

import android.app.Activity;
import android.graphics.Bitmap;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import android.view.PixelCopy;
import android.view.SurfaceView;
import android.view.WindowManager;
import androidx.annotation.OptIn;
import androidx.media3.common.Effect;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.VideoSize;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.DecoderCounters;
import androidx.media3.ui.PlayerView;
import com.ape.rea.ReaAdaptiveEffect;
import com.ape.rea.ReaState;
import org.json.JSONObject;
import java.util.Collections;

/** Synthetic-only, independently signed lab. No provider URL or network permission. */
@OptIn(markerClass = UnstableApi.class)
public final class ProbeActivity extends Activity {
    private static final String TAG="APE-RENDER-LAB";
    private final Handler h=new Handler(Looper.getMainLooper());
    private ExoPlayer player; private PlayerView view; private ReaState state;
    private int stage=-1, generation; private long start,first;
    private boolean sampled, nonblack; private double sd;
    private final String[] names={"native","native_spatial","scale_1440_candidate"};
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        view=new PlayerView(this); view.setUseController(false); setContentView(view);
        h.postDelayed(this::next,300);
    }
    private void release(){if(player!=null){view.setPlayer(null);player.release();player=null;}}
    private void next(){
        release(); if(++stage>=names.length){Log.i(TAG,"COMPLETE synthetic_only=true");finish();return;}
        int g=++generation; first=0; sampled=false;nonblack=false;sd=0;
        state=new ReaState(); state.quality=stage==2?1:0;state.qualityCeiling=state.quality;
        state.scaleLevel=2;state.maxProcessingHeight=1440;state.memoryBudgetBytes=64L*1024*1024;
        state.sharpen=.25f;state.denoise=.40f;state.vibrance=0f;state.contrast=0f;
        player=new ExoPlayer.Builder(this).build();view.setPlayer(player);
        if(stage>0)player.setVideoEffects(Collections.<Effect>singletonList(new ReaAdaptiveEffect(this,state,stage==2)));
        player.addListener(new Player.Listener(){
            @Override public void onRenderedFirstFrame(){
                if(g!=generation||first!=0)return;first=SystemClock.elapsedRealtime();
                h.postDelayed(()->sample(g),1500);
                h.postDelayed(()->{if(g==generation)finishStage(g,"window");},5500);
            }
            @Override public void onPlayerError(PlaybackException e){
                if(g==generation)finishStage(g,"player_error_"+e.errorCode);
            }
        });
        player.setRepeatMode(Player.REPEAT_MODE_ONE);
        player.setMediaItem(MediaItem.fromUri("asset:///synthetic.mp4")); start=SystemClock.elapsedRealtime();
        player.prepare();player.play();
        h.postDelayed(()->{if(g==generation&&first==0)finishStage(g,"first_frame_timeout");},10000);
    }
    private void sample(int g){
        if(g!=generation||!(view.getVideoSurfaceView() instanceof SurfaceView))return;
        Bitmap bitmap=Bitmap.createBitmap(96,54,Bitmap.Config.ARGB_8888);
        try { PixelCopy.request((SurfaceView)view.getVideoSurfaceView(),bitmap,result->{
            if(g==generation&&result==PixelCopy.SUCCESS){
                double sum=0,sq=0;int n=bitmap.getWidth()*bitmap.getHeight();
                for(int y=0;y<bitmap.getHeight();y++)for(int x=0;x<bitmap.getWidth();x++){
                    int p=bitmap.getPixel(x,y);double l=.2126*((p>>16)&255)+.7152*((p>>8)&255)+.0722*(p&255);sum+=l;sq+=l*l;
                }
                double mean=sum/n;sd=Math.sqrt(Math.max(0,sq/n-mean*mean));sampled=true;nonblack=mean>8&&sd>8;
            }
            bitmap.recycle();
        },h);}catch(Exception ex){bitmap.recycle();}
    }
    private void finishStage(int g,String reason){
        if(g!=generation)return;generation++;
        try{
            JSONObject o=new JSONObject(); DecoderCounters c=player.getVideoDecoderCounters();
            if(c!=null)c.ensureUpdated();
            VideoSize vs=player.getVideoSize(); long elapsed=first>0?SystemClock.elapsedRealtime()-first:0;
            o.put("stage",names[stage]).put("reason",reason).put("synthetic_only",true)
             .put("first_frame_ms",first>0?first-start:-1).put("playing",player.isPlaying())
             .put("sampled",sampled).put("nonblack",nonblack).put("luma_sd",sd)
             .put("source_width",vs.width).put("source_height",vs.height)
             .put("effect_draws",state.renderedFrames).put("output_width",state.outputWidth)
             .put("output_height",state.outputHeight).put("gl_max_texture",state.glMaxTextureSize)
             .put("gpu_timing_measured",false).put("cpu_submit_ema_ns",state.cpuSubmitEmaNanos)
             .put("elapsed_ms",elapsed).put("decoder_rendered",c==null?-1:c.renderedOutputBufferCount)
             .put("decoder_dropped",c==null?-1:c.droppedBufferCount)
             .put("video_effect_lab_pass",stage>0&&reason.equals("window")&&nonblack&&state.renderedFrames>30)
             .put("ott_live_verified",false);
            Log.i(TAG,"RECEIPT "+o.toString());
        }catch(Exception e){Log.e(TAG,"receipt error",e);}
        h.postDelayed(this::next,350);
    }
    @Override protected void onDestroy(){generation++;h.removeCallbacksAndMessages(null);release();super.onDestroy();}
}