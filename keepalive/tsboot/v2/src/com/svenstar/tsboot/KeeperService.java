package com.svenstar.tsboot;

import android.app.*;
import android.content.*;
import android.os.*;
import android.net.*;
import android.provider.Settings;
import java.io.*;

public class KeeperService extends Service {
    private HandlerThread thread;
    private Handler worker;
    private VpnMonitor vpn;
    private final AdbMonitor adb = new AdbMonitor(SystemClock::elapsedRealtime);
    private Boolean previous;
    private volatile boolean stopped;

    public void onCreate() {
        super.onCreate();
        String channel = "tsboot_keeper";
        getSystemService(NotificationManager.class).createNotificationChannel(
            new NotificationChannel(channel,"远程协助",NotificationManager.IMPORTANCE_LOW));
        startForeground(1001, new Notification.Builder(this,channel)
            .setContentTitle("远程协助守护").setContentText("检查 VPN 和本机 ADB 端口")
            .setSmallIcon(android.R.drawable.ic_dialog_info).setOngoing(true).build());
        thread = new HandlerThread("TsBoot-check");
        thread.start();
        worker = new Handler(thread.getLooper());
        vpn = new VpnMonitor(this, worker);
        vpn.start();
        worker.post(this::heal);
        worker.postDelayed(this::confirmVpn, 45000);
        worker.postDelayed(this::check, 60000);
        EventLog.write(this, "守护启动 " + Build.MODEL);
    }

    private static boolean isDangbei() { return "DBBOX-B2S".equals(Build.MODEL); }
    private static boolean isTencent() { return "Q601F".equals(Build.MODEL); }
    private static boolean supported() { return isDangbei() || isTencent(); }

    // 填入本机在 tailnet 中的地址（100.x.x.x）；留空则 confirmVpn 自动跳过，
    // 其余守护逻辑（VPN 监测、ADB 自愈、白名单自愈）不受影响。
    // 公开仓库里不写真实地址，构建前自行替换，或按需扩展为读取 SharedPreferences。
    private static final String OWN_VPN_IP_DANGBEI = "";
    private static final String OWN_VPN_IP_TENCENT = "";

    private static String ownVpnIp() {
        if (isDangbei()) return OWN_VPN_IP_DANGBEI.isEmpty() ? null : OWN_VPN_IP_DANGBEI;
        if (isTencent()) return OWN_VPN_IP_TENCENT.isEmpty() ? null : OWN_VPN_IP_TENCENT;
        return null;
    }

    // Skyworth/Tencent firmware resets its signed background/auto-start whitelists
    // from the cloud at boot or network changes; re-add Tailscale and re-sign.
    private void heal() {
        if (stopped) return;
        try {
            WhitelistHealer.heal(this);
        } catch (RuntimeException e) {
            EventLog.write(this, "白名单自愈异常 " + e.getClass().getSimpleName());
        } finally {
            if (!stopped) worker.postDelayed(this::heal, 20000);
        }
    }

    // Android may bind the always-on VPN without a foreground notification.
    // Send one follow-up only for this installation's own VPN address.
    private void confirmVpn() {
        String expected = ownVpnIp();
        if (stopped || expected == null) return;
        try {
            ConnectivityManager cm = getSystemService(ConnectivityManager.class);
            for (Network n : cm.getAllNetworks()) {
                NetworkCapabilities caps = cm.getNetworkCapabilities(n);
                if (caps == null || !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) continue;
                LinkProperties links = cm.getLinkProperties(n);
                if (links == null) continue;
                for (LinkAddress a : links.getLinkAddresses()) {
                    if (expected.equals(a.getAddress().getHostAddress())) {
                        sendBroadcast(new Intent("com.tailscale.ipn.CONNECT_VPN")
                            .setClassName("com.tailscale.ipn", "com.tailscale.ipn.IPNReceiver"));
                        EventLog.write(this, "已向本机 Tailscale 补发一次连接请求");
                        return;
                    }
                }
            }
        } catch (RuntimeException e) {
            EventLog.write(this, "VPN复查异常 " + e.getClass().getSimpleName());
        }
    }

    private void check() {
        long begin = SystemClock.elapsedRealtime();
        boolean ok = adb.probe();
        if (stopped) return;
        try {
            int enabled = Settings.Global.getInt(getContentResolver(), Settings.Global.ADB_ENABLED, -1);
            if (previous == null || previous != ok)
                EventLog.write(this, "本机 TCP 5555 " + (ok ? "可达" : "失败") + " 调试读数=" + enabled);
            previous = ok;
            if (adb.record(ok, SystemClock.elapsedRealtime() - begin)) recover(enabled);
        } catch (RuntimeException e) {
            EventLog.write(this, "ADB检查异常 " + e.getClass().getSimpleName());
        } finally {
            if (!stopped) worker.postDelayed(this::check, adb.nextDelayMs());
        }
    }

    private void recover(int enabled) {
        // No longer requires having observed adb_enabled=1 earlier in this service
        // lifetime: a ROM update / developer-options reset may boot with it already off.
        if (!supported()) {
            EventLog.write(this, "端口连续失败，非支持机型，跳过恢复");
            return;
        }
        if (enabled == 1) {
            EventLog.write(this, "端口连续失败但调试开关为1，无法仅靠设置恢复");
            return;
        }
        int boot = Settings.Global.getInt(getContentResolver(), Settings.Global.BOOT_COUNT, -1);
        if (boot < 0) return;
        SharedPreferences p = getSharedPreferences("budget", MODE_PRIVATE);
        boolean same = p.getInt("boot", -1) == boot;
        int count = same ? p.getInt("count", 0) : 0;
        long now = SystemClock.elapsedRealtime();
        if (count >= 3 || (same && now - p.getLong("last",0) < AdbMonitor.COOLDOWN_MS)) return;
        if (!p.edit().putInt("boot",boot).putInt("count",count+1).putLong("last",now).commit()) return;
        boolean sent = Settings.Global.putInt(getContentResolver(),Settings.Global.ADB_ENABLED,1);
        int dev = Settings.Global.getInt(getContentResolver(), Settings.Global.DEVELOPMENT_SETTINGS_ENABLED, -1);
        if (dev == 0) {
            Settings.Global.putInt(getContentResolver(), Settings.Global.DEVELOPMENT_SETTINGS_ENABLED, 1);
        }
        EventLog.write(this, sent ? "已请求开启调试(原值" + enabled + " 开发者选项=" + dev + ")，等待复查" : "系统拒绝开启调试");
    }

    protected void dump(FileDescriptor fd, PrintWriter pw, String[] args) {
        pw.println(EventLog.recent(this));
    }
    public int onStartCommand(Intent i,int flags,int id) { return START_STICKY; }
    public IBinder onBind(Intent i) { return null; }
    public void onDestroy() {
        stopped = true;
        vpn.stop();
        worker.removeCallbacksAndMessages(null);
        thread.quitSafely();
        super.onDestroy();
    }
}
