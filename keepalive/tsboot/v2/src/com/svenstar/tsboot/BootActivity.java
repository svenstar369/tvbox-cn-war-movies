package com.svenstar.tsboot;
import android.app.Activity;
import android.os.Bundle;
public class BootActivity extends Activity {
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        BootReceiver.ensure(this, "手动启动");
        finish();
    }
}
