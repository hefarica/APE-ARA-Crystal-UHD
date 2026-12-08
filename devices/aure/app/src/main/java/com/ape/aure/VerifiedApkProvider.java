package com.ape.aure;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;
import java.util.List;
/** Non-exported, grant-only, read-only APK access; no arbitrary local files. */
public final class VerifiedApkProvider extends ContentProvider {
    @Override public boolean onCreate(){return true;}
    private File file(Uri uri)throws FileNotFoundException{
        List<String> p=uri.getPathSegments();
        if(!"com.ape.aure.updates".equals(uri.getAuthority())||p.size()!=2||!"apk".equals(p.get(0))||!p.get(1).matches("[a-f0-9]{64}\\.apk"))throw new FileNotFoundException("invalid artifact");
        try{
            File root=new File(getContext().getCacheDir(),"aure-apks").getCanonicalFile();
            File f=new File(root,p.get(1)).getCanonicalFile();
            if(!root.equals(f.getParentFile())||!f.isFile())throw new FileNotFoundException("artifact unavailable");
            return f;
        }catch(java.io.IOException e){throw new FileNotFoundException("artifact unavailable");}
    }
    @Override public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
        if(!"r".equals(mode))throw new FileNotFoundException("read only");return ParcelFileDescriptor.open(file(uri),ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public String getType(Uri uri){return "application/vnd.android.package-archive";}
    @Override public Cursor query(Uri uri,String[] projection,String selection,String[] args,String order){
        try{File f=file(uri);String[] cols=projection==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:projection;MatrixCursor out=new MatrixCursor(cols);Object[] row=new Object[cols.length];
            for(int i=0;i<cols.length;i++){if(OpenableColumns.DISPLAY_NAME.equals(cols[i]))row[i]="APE-verified.apk";else if(OpenableColumns.SIZE.equals(cols[i]))row[i]=f.length();}out.addRow(row);return out;
        }catch(FileNotFoundException e){return null;}
    }
    @Override public Uri insert(Uri uri,ContentValues values){throw new UnsupportedOperationException();}
    @Override public int update(Uri uri,ContentValues values,String selection,String[] args){throw new UnsupportedOperationException();}
    @Override public int delete(Uri uri,String selection,String[] args){throw new UnsupportedOperationException();}
}