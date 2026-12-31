package com.svenstar.tsboot;

import android.app.Activity;
import android.os.Bundle;
import android.widget.Toast;

public class BootActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        BootReceiver.connectTailscale(this);
        BootReceiver.scheduleWatchdog(this);
        BootReceiver.startKeeper(this);
        Toast.makeText(this, "Tailscale connect sent", Toast.LENGTH_SHORT).show();
        finish();
    }
}
