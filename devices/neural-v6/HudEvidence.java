package com.ape.liveosd;
import org.json.JSONObject;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
/** Parse only the exact on-screen OTT quality label. Never infer width or actual cadence. */
final class HudEvidence {
    private static final Pattern FORMAT=Pattern.compile("^([0-9]{3,4})([pi])(?: +([0-9]{1,3}(?:[.,][0-9]{1,3})?))?(?: +([0-9]{1,5}(?:[.,][0-9]{1,3})?) *(Mbps|Kbps|Mb/s|kb/s))?$",Pattern.CASE_INSENSITIVE);
    static void append(JSONObject out,String label,long epoch,long age) {
        if(label==null||label.length()>80||epoch<1||age<0||age>3000)return;
        Matcher m=FORMAT.matcher(label.trim());
        if(!m.matches())return;
        try {
            int height=Integer.parseInt(m.group(1));
            if(height<100||height>4320)return;
            out.put("ott_hud_epoch",epoch);
            out.put("ott_hud_height",height);
            out.put("ott_hud_interlaced","i".equalsIgnoreCase(m.group(2))?1:0);
            out.put("ott_hud_age_ms",age);
            if(m.group(3)!=null) {
                double f=Double.parseDouble(m.group(3).replace(',','.'));
                if(f>=1&&f<=240)out.put("ott_hud_nominal_fps",f);
            }
            if(m.group(4)!=null) {
                double b=Double.parseDouble(m.group(4).replace(',','.'));
                if(m.group(5).toLowerCase(java.util.Locale.ROOT).startsWith("k"))b/=1000.;
                if(b>=.001&&b<=10000)out.put("ott_hud_bitrate_mbps",b);
            }
        }catch(Exception ignored){}
    }
}
