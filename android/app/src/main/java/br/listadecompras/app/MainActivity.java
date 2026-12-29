package br.listadecompras.app;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import java.io.File;

/**
 * Casca da lista de compras: uma WebView que abre o site do GitHub Pages.
 * Assim a base de nomes e as melhorias da página chegam sem instalar APK novo;
 * o APK só muda quando esta casca muda. Sem internet, a página abre do cache do próprio site.
 */
public class MainActivity extends Activity implements View.OnApplyWindowInsetsListener {
    static final String SITE = "https://hugodalboni.github.io/Lista-de-compras-independente-/";
    static final String SEM_INTERNET = "file:///android_asset/sem-internet.html";
    private static final int PEDIDO_CAMERA_SITE = 1, PEDIDO_CAMERA_FOTO = 2, ESCOLHER_FOTO = 3;

    private WebView web;
    private PermissionRequest pedidoSite;            // site pediu a câmera e esperamos o Android
    private ValueCallback<Uri[]> retornoFoto;         // campo "Foto do código" esperando a foto
    private WebChromeClient.FileChooserParams paramsFoto;
    private Uri fotoTirada;

    /** Só páginas do próprio site rodam dentro do app; o resto abre no navegador. */
    static boolean doSite(Uri u) {
        if (u == null) return false;
        String s = u.toString();
        return s.startsWith(SITE) || s.startsWith(SEM_INTERNET);
    }

    @Override
    protected void onCreate(Bundle salvo) {
        super.onCreate(salvo);
        FrameLayout raiz = new FrameLayout(this);
        web = new WebView(this);
        web.setBackgroundColor(0xFFFFFFFF);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setTextZoom(100);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);   // ler a foto que a câmera devolveu
        web.addJavascriptInterface(new Ponte(this, web), "ListaNativo");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (doSite(r.getUrl())) return false;
                abrirFora(r.getUrl());
                return true;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame() && doSite(r.getUrl()) && !r.getUrl().toString().startsWith(SEM_INTERNET)) {
                    v.loadUrl(SEM_INTERNET);
                }
            }
        });
        web.setWebChromeClient(new Cromo());
        raiz.addView(web);
        raiz.setOnApplyWindowInsetsListener(this);
        setContentView(raiz);
        if (salvo == null || web.restoreState(salvo) == null) web.loadUrl(SITE);
    }

    void recarregar() {
        runOnUiThread(() -> web.loadUrl(SITE));
    }

    void abrirFora(Uri u) {
        String esquema = u.getScheme();
        if (!"https".equals(esquema) && !"http".equals(esquema) && !"mailto".equals(esquema)) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE));
        } catch (ActivityNotFoundException ignorado) { }
    }

    boolean temCamera() {
        return Build.VERSION.SDK_INT < 23 || checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
    }

    private class Cromo extends WebChromeClient {
        /** Câmera ao vivo (Escanear): só libera para o próprio site. */
        @Override
        public void onPermissionRequest(PermissionRequest p) {
            runOnUiThread(() -> {
                boolean querVideo = false;
                for (String r : p.getResources()) if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(r)) querVideo = true;
                if (!querVideo || !SITE.startsWith(p.getOrigin().toString())) { p.deny(); return; }
                if (temCamera()) { p.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE}); return; }
                if (pedidoSite != null) pedidoSite.deny();
                pedidoSite = p;
                requestPermissions(new String[]{Manifest.permission.CAMERA}, PEDIDO_CAMERA_SITE);
            });
        }

        @Override
        public void onPermissionRequestCanceled(PermissionRequest p) {
            if (pedidoSite == p) pedidoSite = null;
        }

        /** "Foto do código": oferece a câmera e a galeria. */
        @Override
        public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> retorno, FileChooserParams params) {
            if (retornoFoto != null) retornoFoto.onReceiveValue(null);
            retornoFoto = retorno;
            paramsFoto = params;
            if (temCamera()) abrirEscolha();
            else requestPermissions(new String[]{Manifest.permission.CAMERA}, PEDIDO_CAMERA_FOTO);
            return true;
        }
    }

    private void abrirEscolha() {
        Intent galeria = paramsFoto.createIntent();
        Intent escolha = Intent.createChooser(galeria, "Foto do código");
        fotoTirada = null;
        if (temCamera()) {
            File f = Arquivos.foto(this);
            f.getParentFile().mkdirs();
            f.delete();
            fotoTirada = Uri.parse("content://" + Arquivos.AUTORIDADE + "/" + Arquivos.FOTO);
            Intent cam = new Intent(MediaStore.ACTION_IMAGE_CAPTURE)
                    .putExtra(MediaStore.EXTRA_OUTPUT, fotoTirada)
                    .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            escolha.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{cam});
        }
        try {
            startActivityForResult(escolha, ESCOLHER_FOTO);
        } catch (ActivityNotFoundException e) {
            retornoFoto.onReceiveValue(null);
            retornoFoto = null;
        }
    }

    @Override
    protected void onActivityResult(int pedido, int resultado, Intent dados) {
        if (pedido != ESCOLHER_FOTO || retornoFoto == null) { super.onActivityResult(pedido, resultado, dados); return; }
        Uri[] r = null;
        if (resultado == RESULT_OK) {
            r = WebChromeClient.FileChooserParams.parseResult(resultado, dados);
            if (r == null && fotoTirada != null && Arquivos.foto(this).length() > 0) r = new Uri[]{fotoTirada};
        }
        retornoFoto.onReceiveValue(r);
        retornoFoto = null;
    }

    @Override
    public void onRequestPermissionsResult(int pedido, String[] perms, int[] res) {
        boolean ok = res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED;
        if (pedido == PEDIDO_CAMERA_SITE && pedidoSite != null) {
            if (ok) pedidoSite.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
            else pedidoSite.deny();
            pedidoSite = null;
        } else if (pedido == PEDIDO_CAMERA_FOTO && retornoFoto != null) {
            abrirEscolha();   // sem a câmera, ainda dá para escolher da galeria
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public WindowInsets onApplyWindowInsets(View v, WindowInsets i) {
        v.setPadding(i.getSystemWindowInsetLeft(), i.getSystemWindowInsetTop(),
                i.getSystemWindowInsetRight(), i.getSystemWindowInsetBottom());
        return i.consumeSystemWindowInsets();
    }

    @Override
    protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        web.saveState(b);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onPause() {
        web.onPause();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }
}
