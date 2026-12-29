package br.listadecompras.app;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/**
 * Entrega só dois arquivos do cache do app:
 * - o APK baixado da versão nova, para o instalador do Android (só leitura);
 * - a foto do código, que o app de câmera grava e a página lê.
 */
public class Arquivos extends ContentProvider {
    static final String AUTORIDADE = "br.listadecompras.app.arquivos";
    static final String APK = "lista-de-compras.apk";
    static final String FOTO = "foto-do-codigo.jpg";
    static final String TIPO_APK = "application/vnd.android.package-archive";

    static File apk(Context c) {
        return new File(new File(c.getCacheDir(), "atualizacao"), APK);
    }

    static File foto(Context c) {
        return new File(new File(c.getCacheDir(), "fotos"), FOTO);
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String modo) throws FileNotFoundException {
        String nome = uri.getLastPathSegment();
        if (APK.equals(nome)) return ParcelFileDescriptor.open(apk(getContext()), ParcelFileDescriptor.MODE_READ_ONLY);
        if (FOTO.equals(nome)) {
            File f = foto(getContext());
            if (modo != null && modo.contains("w")) {
                f.getParentFile().mkdirs();
                return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_WRITE
                        | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_TRUNCATE);
            }
            return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY);
        }
        throw new FileNotFoundException();
    }

    @Override
    public String getType(Uri uri) {
        return FOTO.equals(uri.getLastPathSegment()) ? "image/jpeg" : TIPO_APK;
    }

    @Override
    public Cursor query(Uri u, String[] p, String s, String[] a, String o) {
        String nome = u.getLastPathSegment();
        File f = APK.equals(nome) ? apk(getContext()) : FOTO.equals(nome) ? foto(getContext()) : null;
        if (f == null) return null;
        MatrixCursor c = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        c.addRow(new Object[]{nome, f.length()});
        return c;
    }

    @Override
    public Uri insert(Uri u, ContentValues v) { return null; }

    @Override
    public int delete(Uri u, String s, String[] a) { return 0; }

    @Override
    public int update(Uri u, ContentValues v, String s, String[] a) { return 0; }
}
