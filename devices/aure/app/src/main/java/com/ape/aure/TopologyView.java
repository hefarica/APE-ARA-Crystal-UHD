package com.ape.aure;
import android.content.Context;
import android.graphics.*;
import android.view.View;
import org.json.*;
/** Each green edge requires measured evidence; installation alone is amber. */
final class TopologyView extends View {
    private final Paint p=new Paint(3);private JSONObject device,top;private long localAge;private boolean transportFresh;
    private static final int DARK=Color.rgb(15,23,42),BOX=Color.rgb(31,41,55),GREEN=Color.rgb(52,211,153),AMBER=Color.rgb(251,191,36),GRAY=Color.rgb(148,163,184),RED=Color.rgb(248,113,113),WHITE=Color.rgb(241,245,249);
    TopologyView(Context c){super(c);setMinimumHeight((int)(300*getResources().getDisplayMetrics().density));setContentDescription("Mapa de conectividad APE");}
    void setData(JSONObject t,JSONObject d,long age,boolean fresh){top=t;device=d;localAge=age;transportFresh=fresh;invalidate();}
    private void line(Canvas c,float x1,float y1,float x2,float y2,int color,boolean dashed){p.setColor(color);p.setStrokeWidth(2.5f);p.setStyle(Paint.Style.STROKE);p.setPathEffect(dashed?new DashPathEffect(new float[]{7,6},0):null);c.drawLine(x1,y1,x2,y2,p);p.setPathEffect(null);p.setStyle(Paint.Style.FILL);}
    private void text(Canvas c,String s,float x,float y,float size,int color,boolean bold){p.setColor(color);p.setTextSize(size);p.setTypeface(bold?Typeface.create("sans-serif",Typeface.BOLD):Typeface.create("sans-serif",Typeface.NORMAL));p.setTextAlign(Paint.Align.CENTER);c.drawText(s,x,y,p);}
    private void box(Canvas c,float x,float y,float w,float h,String a,String b,int col){p.setColor(BOX);p.setStyle(Paint.Style.FILL);c.drawRoundRect(x,y,x+w,y+h,10,10,p);p.setColor(col);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(2);c.drawRoundRect(x,y,x+w,y+h,10,10,p);p.setStyle(Paint.Style.FILL);text(c,a,x+w/2,y+24,15,WHITE,true);text(c,b,x+w/2,y+43,12,col,false);}
    private JSONObject pkg(String id){if(device!=null){JSONArray a=device.optJSONArray("packages");if(a!=null)for(int i=0;i<a.length();i++){JSONObject j=a.optJSONObject(i);if(j!=null&&id.equals(j.optString("id")))return j;}}return new JSONObject();}
    private String pkgText(String id){JSONObject q=pkg(id);JSONObject a=q.optJSONObject("observed");if(a==null)return "sin inventario";String state=a.optString("state","unknown");return "installed".equals(state)?"v"+a.optString("version_code")+" | "+q.optString("action","?"):"missing".equals(state)?"no instalado":"sin verificar";}
    private int pkgColor(String id){JSONObject q=pkg(id);return "NOOP".equals(q.optString("action"))?AMBER:"BLOCKED_SIGNER".equals(q.optString("action"))?RED:GRAY;}
    private boolean service(String key){JSONObject s=top==null?null:top.optJSONObject("services");if(s==null||!s.optBoolean("fresh",false)||!transportFresh)return false;JSONObject live=s.optJSONObject("services");return live!=null&&"active".equals(live.optString(key));}
    @Override protected void onDraw(Canvas c){super.onDraw(c);c.drawColor(DARK);float k=Math.min(getWidth()/940f,getHeight()/310f);if(k<=0)return;c.save();c.translate((getWidth()-940*k)/2,(getHeight()-310*k)/2);c.scale(k,k);
        boolean online=transportFresh&&device!=null&&"ONLINE".equals(device.optString("state"))&&device.optDouble("age_s",999)+localAge/1000.0<=20;
        int link=online?GREEN:GRAY;JSONObject metrics=device==null?null:device.optJSONObject("metrics");
        String player=device==null?"sin inventario":device.optJSONArray("players")==null?"sin inventario":device.optJSONArray("players").length()==0?"genérico":device.optJSONArray("players").optString(0).toUpperCase(java.util.Locale.ROOT);
        text(c,"DISPOSITIVO",146,18,13,GRAY,true);text(c,"TRANSPORTE",415,18,13,GRAY,true);text(c,"VPS / SERVICIOS",760,18,13,GRAY,true);
        // Dashed edges: installed components are not proof of a live processing path.
        line(c,145,86,145,114,AMBER,true);line(c,145,166,145,192,AMBER,true);line(c,145,244,145,268,AMBER,true);
        line(c,270,140,334,140,link,!online);line(c,510,140,573,140,link,!online);line(c,698,140,727,140,service("ape-ott-api")?GREEN:GRAY,!service("ape-ott-api"));
        line(c,635,114,635,76,service("ape-grain-x")?GREEN:GRAY,!service("ape-grain-x"));line(c,635,166,635,202,AMBER,true);line(c,727,140,785,140,AMBER,true);
        box(c,20,31,250,55,player,"instalado / ejecución no atribuida",AMBER);
        box(c,20,114,250,52,"AURE",pkgText("aure"),online?GREEN:GRAY);
        box(c,20,192,250,52,"ARA / Unified",pkgText("unified"),pkgColor("unified"));
        box(c,20,268,250,40,"SCOT / OSD",pkgText("osd"),pkgColor("osd"));
        box(c,334,114,176,52,"HTTPS API",online?"pulso confirmado":"sin pulso fresco",link);
        box(c,573,31,140,52,"GRAIN-X",service("ape-grain-x")?"servicio activo":"sin verificar",service("ape-grain-x")?GREEN:GRAY);
        box(c,573,114,125,52,"APE API",service("ape-ott-api")?"activo":"sin verificar",service("ape-ott-api")?GREEN:GRAY);
        box(c,573,202,180,52,"OMEGA / REA",pkgText("omega"),pkgColor("omega"));
        box(c,785,114,140,52,"ARA / SCOT","sesiones no vinculadas",AMBER);
        String r=metrics==null||metrics.isNull("rtt_ms")?"—":metrics.optString("rtt_ms");
        text(c,"RTT HTTPS: "+r+" ms",418,190,14,online?GREEN:GRAY,true);text(c,metrics==null?"red sin verificar":metrics.optString("network")+" | RAM "+metrics.optString("ram_mib")+" MiB",418,211,12,GRAY,false);
        text(c,"Verde: enlace confirmado / servicio medido",716,280,12,GREEN,false);text(c,"Ámbar: instalado o vínculo no atribuido",716,298,12,AMBER,false);
        c.restore();
    }
}
