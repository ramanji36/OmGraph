package com.om.omgraph;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.AtomicFile;
import android.view.View;
import android.view.Window;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

public class MainActivity extends Activity {
    private static final int PICK = 1, SAVE = 2;
    private WebView web;
    private AtomicFile file;
    private final SyncCore sync = new SyncCore();
    private final ExecutorService net = Executors.newSingleThreadExecutor();
    private ValueCallback<Uri[]> picking;
    private String exporting;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        file = new AtomicFile(new File(getFilesDir(), "graph.json"));
        if (b != null) exporting = b.getString("exporting");
        web = new WebView(this);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setTextZoom(100);
        web.addJavascriptInterface(new Bridge(), "Native");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, String url) {
                if (url.startsWith("file:///android_asset/") || url.startsWith("about:")) return false;
                if (url.startsWith("https://") || url.startsWith("http://")) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                    } catch (RuntimeException e) {
                        toast("No browser found");
                    }
                }
                return true; // only the app's own pages may load here
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (picking != null) picking.onReceiveValue(null);
                picking = cb;
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("*/*");
                try {
                    startActivityForResult(i, PICK);
                } catch (RuntimeException e) {
                    picking = null;
                    return false;
                }
                return true;
            }
        });
        setContentView(web);
        web.loadUrl("file:///android_asset/index.html");
    }

    @Override
    protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        if (exporting != null && exporting.length() < 200000) b.putString("exporting", exporting);
    }

    @Override
    protected void onPause() {
        web.evaluateJavascript("window.omFlush&&omFlush()", null);
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.evaluateJavascript("window.omResume&&omResume()", null);
    }

    @Override
    protected void onDestroy() {
        net.shutdownNow();
        web.destroy();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("window.omBack?omBack():false", new ValueCallback<String>() {
            @Override
            public void onReceiveValue(String v) {
                if (!"true".equals(v)) moveTaskToBack(true);
            }
        });
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        Uri u = res == RESULT_OK && data != null ? data.getData() : null;
        if (req == PICK && picking != null) {
            picking.onReceiveValue(u == null ? null : new Uri[] {u});
            picking = null;
        } else if (req == SAVE) {
            if (u != null && exporting != null) {
                try {
                    OutputStream o = getContentResolver().openOutputStream(u, "wt");
                    o.write(exporting.getBytes(StandardCharsets.UTF_8));
                    o.close();
                    toast("Saved");
                } catch (Exception e) {
                    toast("Could not save the file");
                }
            }
            exporting = null;
        }
    }

    private void toast(String t) {
        Toast.makeText(this, t, Toast.LENGTH_SHORT).show();
    }

    private void reply(final int id, final JSONObject r) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (!isDestroyed()) web.evaluateJavascript("omReply(" + id + "," + JSONObject.quote(r.toString()) + ")", null);
            }
        });
    }

    private final class Bridge {
        @JavascriptInterface
        public String load() {
            try {
                return new String(file.readFully(), StandardCharsets.UTF_8);
            } catch (IOException e) {
                return "";
            }
        }

        @JavascriptInterface
        public synchronized boolean save(String json) {
            FileOutputStream o = null;
            try {
                o = file.startWrite();
                o.write(json.getBytes(StandardCharsets.UTF_8));
                file.finishWrite(o);
                return true;
            } catch (IOException e) {
                if (o != null) file.failWrite(o);
                return false;
            }
        }

        @JavascriptInterface
        public void sync(final int id, final String host, final String cloud, final String code, final boolean create, final String msg) {
            net.execute(new Runnable() {
                @Override
                public void run() {
                    JSONObject r = new JSONObject();
                    try {
                        try {
                            r.put("body", sync.exchange(host, cloud, code, create, msg));
                            r.put("host", sync.host);
                        } catch (SyncCore.WrongCode e) {
                            r.put("error", "code");
                        } catch (Exception e) {
                            r.put("error", "offline");
                        }
                    } catch (org.json.JSONException e) {
                        return;
                    }
                    reply(id, r);
                }
            });
        }

        @JavascriptInterface
        public void bars(final String color, final boolean dark) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    Window w = getWindow();
                    int c;
                    try {
                        c = Color.parseColor(color);
                    } catch (IllegalArgumentException e) {
                        return;
                    }
                    w.setStatusBarColor(c);
                    w.setNavigationBarColor(c);
                    web.setBackgroundColor(c);
                    // 0x10 = SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
                    w.getDecorView().setSystemUiVisibility(dark ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | 0x10);
                }
            });
        }

        @JavascriptInterface
        public void export(final String name, final String type, final String text) {
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    exporting = text;
                    Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    i.addCategory(Intent.CATEGORY_OPENABLE);
                    i.setType(type);
                    i.putExtra(Intent.EXTRA_TITLE, name);
                    try {
                        startActivityForResult(i, SAVE);
                    } catch (RuntimeException e) {
                        toast("No file app found");
                    }
                }
            });
        }

        @JavascriptInterface
        public String device() {
            return Build.MODEL;
        }
    }
}
