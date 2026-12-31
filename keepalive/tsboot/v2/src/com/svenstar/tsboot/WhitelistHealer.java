package com.svenstar.tsboot;

import android.content.ContentResolver;
import android.content.Context;
import android.provider.Settings;
import android.util.Base64;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.io.BufferedReader;
import java.io.InputStreamReader;

/**
 * Re-applies Tailscale to the Skyworth background/auto-start whitelists and
 * regenerates the HMAC signatures the vendor framework expects.
 * The vendor "SkyCommonPropertyManager" resets these settings from the cloud
 * at boot / network changes, so KeeperService calls heal() periodically.
 */
public class WhitelistHealer {
    private static final String TS = "com.tailscale.ipn";
    private static String stbId;

    static synchronized String getStbId() {
        if (stbId != null) return stbId;
        String out = "";
        try {
            Process p = Runtime.getRuntime().exec(new String[]{"getprop", "persist.sys.hwconfig.stb_id"});
            BufferedReader br = new BufferedReader(new InputStreamReader(p.getInputStream()));
            String line = br.readLine();
            br.close();
            out = line == null ? "" : line.trim();
            p.destroy();
        } catch (Throwable ignored) {
        }
        stbId = out;
        return stbId;
    }

    static String hmac(String value) {
        try {
            String stb = getStbId();
            if (stb.isEmpty() || value == null) return "";
            String b64 = Base64.encodeToString(value.getBytes("UTF-8"), Base64.NO_WRAP);
            Mac mac = Mac.getInstance("HmacSHA1");
            mac.init(new SecretKeySpec(stb.getBytes("UTF-8"), "HmacSHA1"));
            byte[] raw = mac.doFinal(b64.getBytes("UTF-8"));
            StringBuilder sb = new StringBuilder(raw.length * 2);
            for (byte b : raw) sb.append(String.format("%02x", b & 0xff));
            return sb.toString();
        } catch (Throwable t) {
            return "";
        }
    }

    private static boolean hasToken(String value, String pkg) {
        if (value == null) return false;
        for (String s : value.split("[/,]")) {
            if (s.trim().equals(pkg)) return true;
        }
        return false;
    }

    private static String addToken(String value, String pkg, String sep) {
        String v = value == null ? "" : value.trim();
        if (v.isEmpty()) return pkg;
        return v + sep + pkg;
    }

    private static String removeToken(String value, String pkg) {
        if (value == null) return "";
        StringBuilder sb = new StringBuilder();
        for (String s : value.split("[/,]")) {
            String t = s.trim();
            if (t.isEmpty() || t.equals(pkg)) continue;
            if (sb.length() > 0) sb.append(',');
            sb.append(t);
        }
        return sb.toString();
    }

    private static void putSecure(ContentResolver cr, String key, String value) {
        Settings.Secure.putString(cr, key, value);
    }

    private static Context appCtx;

    private static void putSystem(ContentResolver cr, String key, String value) {
        Settings.System.putString(cr, key, value);
    }

    private static void ensureSignature(ContentResolver cr, String sigKey, String listValue) {
        String h = hmac(listValue);
        if (h.isEmpty()) return;
        if (!h.equals(Settings.Secure.getString(cr, sigKey))) {
            putSecure(cr, sigKey, h);
            log(sigKey + " 签名已重算");
        }
    }

    private static void log(String msg) {
        if (appCtx != null) {
            try {
                EventLog.write(appCtx, "白名单: " + msg);
            } catch (Throwable ignored) {
            }
        }
    }

    /** Secure lists (enable_running_backgroud_components / enable_auto_launch_components): slash separated, prefix match */
    private static void ensureSecureList(ContentResolver cr, String key, String sigKey) {
        String v = Settings.Secure.getString(cr, key);
        if (v == null) return;
        if (!hasToken(v, TS)) {
            putSecure(cr, key, addToken(v, TS, "/"));
            v = Settings.Secure.getString(cr, key);
            if (v == null || !hasToken(v, TS)) return;
            log(key + " 已补回 Tailscale");
        }
        ensureSignature(cr, sigKey, v);
    }

    /** System startup whitelist: exact match list, comma separated */
    private static void ensureSystemStartup(ContentResolver cr) {
        String key = "com.skyworthdigital.startupwhitelist";
        String v = Settings.System.getString(cr, key);
        if (v == null) return;
        if (!hasToken(v, TS)) {
            putSystem(cr, key, addToken(v, TS, ","));
            v = Settings.System.getString(cr, key);
            if (v == null || !hasToken(v, TS)) return;
        }
        ensureSignature(cr, "com.forestdata.setup", v);
    }

    /**
     * System background whitelist: vendor logic spares a process when it IS in
     * enable_running_backgroud_components and NOT in this list, so keep Tailscale out.
     */
    private static void ensureSystemBg(ContentResolver cr) {
        String key = "com.skyworthdigital.backgroundwhitelist";
        String v = Settings.System.getString(cr, key);
        if (v == null) return;
        if (hasToken(v, TS)) {
            putSystem(cr, key, removeToken(v, TS));
            v = Settings.System.getString(cr, key);
            if (v == null) return;
        }
        ensureSignature(cr, "com.forestdata.box", v);
    }

    public static void heal(Context context) {
        appCtx = context.getApplicationContext() != null ? context.getApplicationContext() : context;
        try {
            ContentResolver cr = context.getContentResolver();
            try {
                ensureSecureList(cr, "enable_running_backgroud_components", "com.forestdata.box3");
            } catch (Throwable ignored) {
            }
            try {
                ensureSecureList(cr, "enable_auto_launch_components", "com.forestdata.setup3");
            } catch (Throwable ignored) {
            }
        } catch (Throwable ignored) {
        }
    }
}
