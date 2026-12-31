package com.svenstar.tsboot;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.SystemClock;

public class BootReceiver extends BroadcastReceiver {
    private static final String ACTION_RETRY = "com.svenstar.tsboot.RETRY";
    private static final long[] RETRY_DELAYS_MS = {15000L, 45000L, 90000L};

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent.getAction();
        WhitelistHealer.heal(context);
        connectTailscale(context);
        if (Intent.ACTION_BOOT_COMPLETED.equals(action)
                || Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
            scheduleRetries(context);
            scheduleWatchdog(context);
        }
        startKeeper(context);
    }

    static void startKeeper(Context context) {
        try {
            Intent i = new Intent(context, KeeperService.class);
            if (android.os.Build.VERSION.SDK_INT >= 26) {
                context.startForegroundService(i);
            } else {
                context.startService(i);
            }
        } catch (Throwable ignored) {
        }
    }

    // Layer 3: every 15 min, if no VPN network exists, ask Tailscale to reconnect.
    static void scheduleWatchdog(Context context) {
        try {
            JobScheduler js = (JobScheduler) context.getSystemService(Context.JOB_SCHEDULER_SERVICE);
            if (js == null) return;
            JobInfo job = new JobInfo.Builder(1001, new ComponentName(context, WatchdogJob.class))
                    .setPeriodic(15L * 60L * 1000L)
                    .setPersisted(true)
                    .build();
            js.schedule(job);
        } catch (Throwable ignored) {
        }
    }

    static void connectTailscale(Context context) {
        try {
            Intent i = new Intent("com.tailscale.ipn.CONNECT_VPN");
            i.setComponent(new ComponentName("com.tailscale.ipn", "com.tailscale.ipn.IPNReceiver"));
            context.sendBroadcast(i);
        } catch (Throwable ignored) {
        }
    }

    private static void scheduleRetries(Context context) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        for (int n = 0; n < RETRY_DELAYS_MS.length; n++) {
            Intent i = new Intent(ACTION_RETRY);
            i.setClass(context, BootReceiver.class);
            PendingIntent pi = PendingIntent.getBroadcast(
                    context, n, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME,
                    SystemClock.elapsedRealtime() + RETRY_DELAYS_MS[n], pi);
        }
    }
}
