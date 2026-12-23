package com.om.omgraph;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** Encrypted exchange with the desktop app. No Android imports, so it can be tested on a plain JVM. */
final class SyncCore {
    static final int PORT = 47800, FIND = 47801;

    static final class WrongCode extends IOException {
        WrongCode() { super("code"); }
    }

    /** Host that answered last. */
    String host = "";
    private String keyCode = "";
    private SecretKeySpec key;
    private long lastScan;

    private SecretKeySpec key(String code) throws Exception {
        if (!code.equals(keyCode)) {
            PBEKeySpec spec = new PBEKeySpec(code.toCharArray(), "omgraph-sync-v1".getBytes(StandardCharsets.UTF_8), 60000, 256);
            key = new SecretKeySpec(SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded(), "AES");
            keyCode = code;
            lastScan = System.nanoTime() - 60000000000L;
        }
        return key;
    }

    synchronized String exchange(String hint, String cloud, String code, boolean create, String msg) throws Exception {
        SecretKeySpec k = key(code);
        WrongCode wrong = null;
        if (cloud.length() > 0 && (hint.length() == 0 || hint.equals(cloud))) {
            try {
                return online(cloud, code, create, msg);
            } catch (WrongCode e) {
                wrong = e;
            } catch (IOException e) {
                // no internet, or the server is waking up: use the local network
            }
        } else if (hint.length() > 0) {
            try {
                return post(hint, k, msg);
            } catch (WrongCode e) {
                wrong = e; // the address may now belong to someone else's computer
            } catch (IOException e) {
                // not there any more: look for it
            }
        }
        Set<String> near = discover();
        // Routers and firewalls may drop broadcasts, so knock on each address too, but not constantly.
        if (near.isEmpty() && System.nanoTime() - lastScan > 45000000000L) {
            near = scan();
            lastScan = System.nanoTime();
        }
        for (String h : near) {
            if (h.equals(hint)) continue;
            try {
                return post(h, k, msg);
            } catch (WrongCode e) {
                wrong = e;
            } catch (IOException e) {
                // try the next one
            }
        }
        if (wrong != null) throw wrong;
        throw new IOException("offline");
    }

    private String post(String h, SecretKeySpec k, String msg) throws Exception {
        byte[] iv = new byte[12];
        new SecureRandom().nextBytes(iv);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE, k, new GCMParameterSpec(128, iv));
        c.updateAAD("req".getBytes(StandardCharsets.UTF_8));
        byte[] box = c.doFinal(msg.getBytes(StandardCharsets.UTF_8));
        HttpURLConnection u = (HttpURLConnection) new URL("http://" + h + ":" + PORT + "/s").openConnection();
        try {
            u.setConnectTimeout(2500);
            u.setReadTimeout(20000);
            u.setRequestMethod("POST");
            u.setDoOutput(true);
            u.setInstanceFollowRedirects(false);
            u.setFixedLengthStreamingMode(12 + box.length);
            OutputStream o = u.getOutputStream();
            o.write(iv);
            o.write(box);
            o.close();
            int st = u.getResponseCode();
            if (st == 403) throw new WrongCode();
            if (st != 200) throw new IOException("http " + st);
            byte[] r = readAll(u.getInputStream());
            if (r.length < 28) throw new IOException("short");
            c.init(Cipher.DECRYPT_MODE, k, new GCMParameterSpec(128, r, 0, 12));
            c.updateAAD("res".getBytes(StandardCharsets.UTF_8));
            byte[] out;
            try {
                out = c.doFinal(r, 12, r.length - 12);
            } catch (java.security.GeneralSecurityException e) {
                throw new WrongCode();
            }
            host = h;
            return new String(out, StandardCharsets.UTF_8);
        } finally {
            u.disconnect();
        }
    }

    private String online(String url, String code, boolean create, String msg) throws IOException {
        byte[] b = msg.getBytes(StandardCharsets.UTF_8);
        HttpURLConnection u = (HttpURLConnection) new URL(url + "/api/sync" + (create ? "?create=1" : "")).openConnection();
        try {
            u.setConnectTimeout(6000);
            u.setReadTimeout(75000);
            u.setRequestMethod("POST");
            u.setDoOutput(true);
            u.setInstanceFollowRedirects(false);
            u.setRequestProperty("X-K", code);
            u.setRequestProperty("Content-Type", "application/json");
            u.setFixedLengthStreamingMode(b.length);
            OutputStream o = u.getOutputStream();
            o.write(b);
            o.close();
            int st = u.getResponseCode();
            if (st == 403) throw new WrongCode();
            if (st != 200) throw new IOException("http " + st);
            byte[] r = readAll(u.getInputStream());
            host = url;
            return new String(r, StandardCharsets.UTF_8);
        } finally {
            u.disconnect();
        }
    }

    static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] t = new byte[16384];
        int n;
        while ((n = in.read(t)) > 0) b.write(t, 0, n);
        in.close();
        return b.toByteArray();
    }

    /** Finds computers with the sync port open on this phone's own /24 networks. */
    static Set<String> scan() {
        final Set<String> found = Collections.synchronizedSet(new LinkedHashSet<String>());
        ExecutorService pool = Executors.newFixedThreadPool(48);
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp() || ni.isLoopback()) continue;
                for (InterfaceAddress a : ni.getInterfaceAddresses()) {
                    if (a.getBroadcast() == null || !a.getAddress().isSiteLocalAddress()) continue;
                    String me = a.getAddress().getHostAddress(), net = me.substring(0, me.lastIndexOf('.') + 1);
                    for (int i = 1; i < 255; i++) {
                        final String h = net + i;
                        pool.execute(new Runnable() {
                            @Override
                            public void run() {
                                Socket s = new Socket();
                                try {
                                    s.connect(new InetSocketAddress(h, PORT), 500);
                                    found.add(h);
                                } catch (IOException e) {
                                    // nobody there
                                } finally {
                                    try {
                                        s.close();
                                    } catch (IOException e) {
                                        // already closed
                                    }
                                }
                            }
                        });
                    }
                }
            }
            pool.shutdown();
            pool.awaitTermination(8, TimeUnit.SECONDS);
        } catch (IOException e) {
            // no network
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } finally {
            pool.shutdownNow();
        }
        synchronized (found) {
            return new LinkedHashSet<String>(found);
        }
    }

    /** Asks the local network which computers run OmGraph. */
    static Set<String> discover() {
        Set<String> found = new LinkedHashSet<String>();
        DatagramSocket s = null;
        try {
            s = new DatagramSocket();
            s.setBroadcast(true);
            byte[] q = "OMGRAPH?1".getBytes(StandardCharsets.UTF_8);
            Set<InetAddress> to = new LinkedHashSet<InetAddress>();
            to.add(InetAddress.getByName("255.255.255.255"));
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp()) continue;
                for (InterfaceAddress a : ni.getInterfaceAddresses())
                    if (a.getBroadcast() != null) to.add(a.getBroadcast());
            }
            for (int round = 0; round < 2; round++) {
                for (InetAddress a : to) {
                    try {
                        s.send(new DatagramPacket(q, q.length, a, FIND));
                    } catch (IOException e) {
                        // this interface cannot broadcast
                    }
                }
                long end = System.currentTimeMillis() + 700;
                byte[] b = new byte[64];
                while (true) {
                    int left = (int) (end - System.currentTimeMillis());
                    if (left <= 0) break;
                    s.setSoTimeout(left);
                    DatagramPacket p = new DatagramPacket(b, b.length);
                    try {
                        s.receive(p);
                    } catch (SocketTimeoutException e) {
                        break;
                    }
                    if ("OMGRAPH!1".equals(new String(b, 0, p.getLength(), StandardCharsets.UTF_8)))
                        found.add(p.getAddress().getHostAddress());
                }
                if (!found.isEmpty()) break;
            }
        } catch (IOException e) {
            // no network
        } finally {
            if (s != null) s.close();
        }
        return found;
    }
}
