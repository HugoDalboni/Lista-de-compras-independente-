package br.listadecompras.app;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** Funções nativas que a página chama por window.ListaNativo (ver index.html, "app Android"). */
public class Ponte {
    /** Só baixa APK das versões publicadas no GitHub da própria lista. */
    static final String ORIGEM = "https://github.com/HugoDalboni/Lista-de-compras-independente-/releases/download/";

    private final MainActivity tela;
    private final WebView web;
    private volatile boolean baixando = false;

    Ponte(MainActivity tela, WebView web) {
        this.tela = tela;
        this.web = web;
    }

    /** A página usa isso para saber que está no app (e não no navegador). */
    @JavascriptInterface
    public boolean podeAtualizar() {
        return true;
    }

    /** Versão do APK instalado, ex.: 1.0.0. */
    @JavascriptInterface
    public String versao() {
        try {
            PackageInfo p = tela.getPackageManager().getPackageInfo(tela.getPackageName(), 0);
            return p.versionName;
        } catch (Exception e) {
            return "0.0.0";
        }
    }

    /** Copiar texto (a WebView nem sempre deixa a página copiar sozinha). */
    @JavascriptInterface
    public boolean copiar(String texto) {
        try {
            ClipboardManager cm = (ClipboardManager) tela.getSystemService(Context.CLIPBOARD_SERVICE);
            cm.setPrimaryClip(ClipData.newPlainText("Lista de compras", texto));
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /** Tela "sem internet": tentar abrir a lista de novo. */
    @JavascriptInterface
    public void recarregar() {
        tela.recarregar();
    }

    /** Baixa o APK novo em segundo plano e abre a tela de instalação do Android. */
    @JavascriptInterface
    public void atualizar(final String url) {
        if (url == null || !url.startsWith(ORIGEM) || !url.endsWith(".apk") || url.contains("..")) {
            avisar("ListaAtualizacao.fim(false)");
            return;
        }
        if (baixando) return;
        baixando = true;
        new Thread(() -> {
            try {
                File apk = Arquivos.apk(tela);
                apk.getParentFile().mkdirs();
                baixar(url, apk);
                Intent i = new Intent(Intent.ACTION_VIEW);
                i.setDataAndType(Uri.parse("content://" + Arquivos.AUTORIDADE + "/" + Arquivos.APK), Arquivos.TIPO_APK);
                i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
                tela.runOnUiThread(() -> tela.startActivity(i));
                avisar("ListaAtualizacao.fim(true)");
            } catch (Exception e) {
                avisar("ListaAtualizacao.fim(false)");
            } finally {
                baixando = false;
            }
        }).start();
    }

    private void baixar(String url, File destino) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setInstanceFollowRedirects(true);   // o GitHub redireciona para o servidor de arquivos dele (também https)
        c.setConnectTimeout(15000);
        c.setReadTimeout(30000);
        if (c.getResponseCode() != 200) throw new Exception("HTTP " + c.getResponseCode());
        long total = c.getContentLengthLong(), lido = 0;
        int ultimo = -1;
        try (InputStream in = c.getInputStream(); OutputStream out = new FileOutputStream(destino)) {
            byte[] b = new byte[64 * 1024];
            for (int n; (n = in.read(b)) > 0; ) {
                out.write(b, 0, n);
                lido += n;
                int pct = total > 0 ? (int) (lido * 100 / total) : -1;
                if (pct >= 0 && pct / 5 != ultimo / 5) {
                    ultimo = pct;
                    avisar("ListaAtualizacao.progresso(" + pct + ")");
                }
            }
        } finally {
            c.disconnect();
        }
    }

    private void avisar(final String js) {
        tela.runOnUiThread(() -> web.evaluateJavascript("window.ListaAtualizacao&&" + js, null));
    }
}
