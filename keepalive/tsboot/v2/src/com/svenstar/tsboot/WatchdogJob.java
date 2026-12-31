package com.svenstar.tsboot;
import android.app.job.*;

public class WatchdogJob extends JobService {
    public boolean onStartJob(JobParameters p) {
        BootReceiver.start(this);
        return false;
    }
    public boolean onStopJob(JobParameters p) { return false; }
}
