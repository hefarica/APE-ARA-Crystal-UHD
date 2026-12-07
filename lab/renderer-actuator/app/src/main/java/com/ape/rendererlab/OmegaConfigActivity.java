package com.ape.rendererlab;
import android.app.Activity;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import java.io.File;
import java.io.FileInputStream;
import java.io.ByteArrayOutputStream;
import org.json.JSONObject;
import android.os.Bundle;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.text.InputType;
import android.util.Base64;
import android.widget.*;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

public final class OmegaConfigActivity extends Activity {
    private static final String ALIAS="ape_omega_renderer_token";
    private static SecretKey key()throws Exception{
        KeyStore store=KeyStore.getInstance("AndroidKeyStore");store.load(null);
        if(!store.containsAlias(ALIAS)){
            KeyGenerator gen=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
            gen.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
             .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());gen.generateKey();
        }
        return (SecretKey)store.getKey(ALIAS,null);
    }
    static String readToken(Context c){
        try{
            String s=c.getSharedPreferences("omega_config",MODE_PRIVATE).getString("cipher","");
            if(s.isEmpty())return null;String[] p=s.split(":");
            Cipher cp=Cipher.getInstance("AES/GCM/NoPadding");cp.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(p[0],Base64.NO_WRAP)));
            return new String(cp.doFinal(Base64.decode(p[1],Base64.NO_WRAP)),StandardCharsets.UTF_8);
        }catch(Exception e){return null;}
    }
    private static String encrypt(String token)throws Exception{
        Cipher cp=Cipher.getInstance("AES/GCM/NoPadding");cp.init(Cipher.ENCRYPT_MODE,key());
        return Base64.encodeToString(cp.getIV(),Base64.NO_WRAP)+":"+Base64.encodeToString(cp.doFinal(token.getBytes(StandardCharsets.UTF_8)),Base64.NO_WRAP);
    }
    /** One-shot provisioning for this owned debug lab via its private app directory. */
    static boolean importPrivateBootstrap(Context c){
        if((c.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE)==0)return false;
        File f=new File(c.getFilesDir(),"omega-bootstrap.json");
        if(!f.isFile())return false;
        try{
            if(f.length()<1||f.length()>1024)return false;
            ByteArrayOutputStream b=new ByteArrayOutputStream();
            try(FileInputStream in=new FileInputStream(f)){
                byte[] buf=new byte[256];int n;while((n=in.read(buf))!=-1){b.write(buf,0,n);if(b.size()>1024)return false;}
            }
            JSONObject j=new JSONObject(new String(b.toByteArray(),StandardCharsets.UTF_8));
            String endpoint=j.getString("endpoint"),token=j.getString("token"),profile=j.getString("profile");
            if(j.length()!=3||!endpoint.equals("https://iptv-ape.duckdns.org/ape/ott/omega-renderer")||
               !token.matches("[A-Za-z0-9_-]{32,128}")||!profile.matches("P[0-5](\\.5)?"))return false;
            return c.getSharedPreferences("omega_config",Context.MODE_PRIVATE).edit().putString("endpoint",endpoint)
                .putString("cipher",encrypt(token)).putString("profile",profile).commit();
        }catch(Exception e){return false;}finally{f.delete();}
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);l.setPadding(24,24,24,24);
        TextView t=new TextView(this);t.setText("APE OMEGA | Configuración del motor externo. OTT conserva la navegación. Selección explícita; no se intercepta otra aplicación.");l.addView(t);
        EditText e=new EditText(this);e.setSingleLine();e.setHint("https://servidor/ape/ott/omega-renderer");e.setText(getSharedPreferences("omega_config",MODE_PRIVATE).getString("endpoint",""));l.addView(e);
        EditText k=new EditText(this);k.setSingleLine();k.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);k.setHint("Credencial dedicada (no se muestra)");l.addView(k);
        Spinner p=new Spinner(this);String[] ids={"P0","P0.5","P1","P1.5","P2","P2.5","P3","P3.5","P4","P4.5","P5","P5.5"};
        p.setAdapter(new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,ids));
        String saved=getSharedPreferences("omega_config",MODE_PRIVATE).getString("profile","P4");
        for(int j=0;j<ids.length;j++)if(ids[j].equals(saved))p.setSelection(j);l.addView(p);
        Button save=new Button(this);save.setText("Guardar configuración");l.addView(save);
        save.setOnClickListener(v->{try{
            String endpoint=e.getText().toString().trim(),token=k.getText().toString().trim();
            if(!OmegaActivity.validEndpoint(endpoint,false))throw new IllegalArgumentException();
            if(token.isEmpty())token=readToken(this);
            if(token==null||!token.matches("[A-Za-z0-9_-]{32,128}"))throw new IllegalArgumentException();
            getSharedPreferences("omega_config",MODE_PRIVATE).edit().putString("endpoint",endpoint).putString("cipher",encrypt(token)).putString("profile",(String)p.getSelectedItem()).apply();
            k.setText("");Toast.makeText(this,"Configuración guardada",Toast.LENGTH_SHORT).show();finish();
        }catch(Exception ex){Toast.makeText(this,"Configuración inválida",Toast.LENGTH_LONG).show();}});
        setContentView(l);
    }
}