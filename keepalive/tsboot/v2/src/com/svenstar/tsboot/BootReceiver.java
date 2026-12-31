package com.svenstar.tsboot;
import android.app.job.*;
import android.content.*;

public class BootReceiver extends BroadcastReceiver {
    public void onReceive(Context c, Intent i) {
        String a = i.getAction();
        if (Intent.ACTION_BOOT_COMPLETED.equals(a) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(a))
            ensure(c, a);
    }

    static void ensure(Context c, String reason) {
        EventLog.write(c, reason);
        try {
            JobScheduler js = c.getSystemService(JobScheduler.class);
            if (js.getPendingJob(1001) == null && js.schedule(new JobInfo.Builder(1001,
                    new ComponentName(c, WatchdogJob.class)).setPeriodic(900000L)
                    .setPersisted(true).build()) != JobScheduler.RESULT_SUCCESS)
                EventLog.write(c, "定时任务注册失败");
        } catch (RuntimeException e) { EventLog.write(c, "job " + e.getClass().getSimpleName()); }
        start(c);
    }

    static void start(Context c) {
        try {
            if (c.startForegroundService(new Intent(c, KeeperService.class)) == null)
                EventLog.write(c, "系统未启动服务");
        } catch (RuntimeException e) { EventLog.write(c, "service " + e.getClass().getSimpleName()); }
    }
}
