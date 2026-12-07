package com.ape.liveosd;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.List;

/** Only current, expiring signals count. No test, candidate or installed flag is execution. */
final class LiveCapacity {
    final int percent, passed, total;
    final String detail, state;
    final int color;
    private LiveCapacity(int n,int t,String details,boolean online){
        passed=n;total=t;percent=(int)Math.round(100.0*n/t);detail=details;
        state=!online?"SIN ENLACE":percent==100?"FUNCIONAL":"PARCIAL";
        color=!online?0xffff6666:percent==100?0xff55f0a5:0xffffc65a;
    }
    private static void add(List<String> a,String name,boolean pass){a.add((pass?"OK ":"N/D ")+name);}
    static LiveCapacity from(JSONObject s,JSONObject scot,boolean online,long now,String hdmi){
        List<String> a=new ArrayList<>();
        boolean playing=online&&"playing".equals(s.optString("ott_state"));
        add(a,"API",online);
        add(a,"ACK",online&&s.optLong("confirmed_previous_seq",0)>0&&s.optLong("confirmed_previous_seq",0)<s.optLong("sequence",0));
        add(a,"OTT",playing);
        add(a,"Buffer",playing&&s.optLong("buffer_ms",-1)>=3000);
        add(a,"Proteccion",playing&&!s.optBoolean("protect",true)&&s.optLong("ram_mib",-1)>0&&s.optInt("thermal",-1)>=0&&s.optInt("thermal",-1)<3);
        String mode=online?s.optInt("display_width",0)+"x"+s.optInt("display_height",0)+" @ "+String.format(java.util.Locale.ROOT,"%.2f Hz",s.optDouble("display_hz",0)):"";
        add(a,"HDMI",online&&hdmi!=null&&hdmi.equals(mode));
        add(a,"SCOT",scot!=null&&scot.optInt("scot_state",0)==2&&scot.optLong("scot_age_ms",-1)>=0&&scot.optLong("scot_age_ms",9999)<=500);
        add(a,"OTTShim API",online&&s.optBoolean("shim_api_received",false));
        // These are live execution receipts, not presence of a policy, candidate or declaration.
        add(a,"Cadencia",playing&&s.optBoolean("cadence_execution_verified",false));
        add(a,"Crystal/MPEG",playing&&s.optBoolean("external_filters_verified",false));
        add(a,"AISR",playing&&s.optBoolean("aisr_execution_verified",false));
        long ga=online?now-s.optLong("grain_received_elapsed_ms",-1):Long.MAX_VALUE;
        boolean grain=online&&s.optBoolean("grain_config_current",false)&&ga>=0&&ga<=15000;
        add(a,"GRAIN-X API",grain);
        add(a,"GRAIN-X video",playing&&grain&&s.optBoolean("grain_live_execution_verified",false));
        int n=0;StringBuilder b=new StringBuilder();
        for(int i=0;i<a.size();i++){String v=a.get(i);if(v.startsWith("OK "))n++;if(i>0)b.append(i%3==0?"\n":"  |  ");b.append(v);}
        return new LiveCapacity(n,a.size(),b.toString(),online);
    }
}