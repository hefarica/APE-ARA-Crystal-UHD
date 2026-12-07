package com.ape.diagnostics;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.media.MediaFormat;
import android.os.Build;
import org.json.JSONArray;
import org.json.JSONObject;
public class CodecInventory {
 public static void main(String[] args)throws Exception {
  JSONObject report=new JSONObject();
  report.put("schema","ape.decoder.capability.inventory/2");
  report.put("model",Build.MODEL);
  report.put("firmware",Build.VERSION.INCREMENTAL);
  report.put("scope","android_public_codec_capability_declarations_no_decode_test");
  JSONArray codecs=new JSONArray();
  for(MediaCodecInfo c:new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()){
   if(c.isEncoder())continue;
   for(String mime:c.getSupportedTypes()){
    if(!mime.equals("video/hevc")&&!mime.equals("video/avc"))continue;
    MediaCodecInfo.CodecCapabilities caps=c.getCapabilitiesForType(mime);
    JSONObject out=new JSONObject();
    out.put("name",c.getName());out.put("mime",mime);
    out.put("hardware_accelerated",c.isHardwareAccelerated());out.put("software_only",c.isSoftwareOnly());
    out.put("secure_required",caps.isFeatureRequired(MediaCodecInfo.CodecCapabilities.FEATURE_SecurePlayback));
    JSONArray pairs=new JSONArray();
    for(MediaCodecInfo.CodecProfileLevel pl:caps.profileLevels){
     JSONObject p=new JSONObject();p.put("profile",pl.profile);p.put("level",pl.level);pairs.put(p);
    }
    out.put("profile_levels",pairs); out.put("bitrate_min_bps",caps.getVideoCapabilities().getBitrateRange().getLower()); out.put("bitrate_max_bps",caps.getVideoCapabilities().getBitrateRange().getUpper());
    JSONArray queries=new JSONArray();
    int[] profiles=mime.equals("video/hevc")?new int[]{MediaCodecInfo.CodecProfileLevel.HEVCProfileMain,MediaCodecInfo.CodecProfileLevel.HEVCProfileMain10}:new int[]{MediaCodecInfo.CodecProfileLevel.AVCProfileHigh10,MediaCodecInfo.CodecProfileLevel.AVCProfileHigh,MediaCodecInfo.CodecProfileLevel.AVCProfileMain,MediaCodecInfo.CodecProfileLevel.AVCProfileBaseline};
    for(int profile:profiles)for(int[] size:new int[][]{{640,360},{640,480},{854,480},{960,540},{1024,576},{1280,720},{1600,900},{1920,1080},{2560,1440},{3840,2160}})for(int fps:new int[]{24,25,30,50,60}){
     int width=size[0],height=size[1];
     MediaFormat f=MediaFormat.createVideoFormat(mime,width,height);
     f.setInteger(MediaFormat.KEY_PROFILE,profile);f.setInteger(MediaFormat.KEY_FRAME_RATE,fps);
     JSONObject q=new JSONObject();q.put("profile",profile);q.put("width",width);q.put("height",height);q.put("fps",fps);
     try{q.put("format_supported",caps.isFormatSupported(f));}catch(Exception x){q.put("format_supported",JSONObject.NULL);}
     queries.put(q);
    }
    out.put("format_queries",queries);
    codecs.put(out);
   }
  }
  report.put("codecs",codecs);
  report.put("hevc_main10_android_profile",MediaCodecInfo.CodecProfileLevel.HEVCProfileMain10);
  report.put("hevc_main_tier_level51_android",MediaCodecInfo.CodecProfileLevel.HEVCMainTierLevel51);
  report.put("avc_high10_android_profile",MediaCodecInfo.CodecProfileLevel.AVCProfileHigh10);
  report.put("avc_high_android_profile",MediaCodecInfo.CodecProfileLevel.AVCProfileHigh);
  System.out.println(report.toString());
 }
}