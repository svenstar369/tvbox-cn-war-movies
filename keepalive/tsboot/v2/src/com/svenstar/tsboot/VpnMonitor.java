package com.svenstar.tsboot;

import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.os.Handler;
import android.os.SystemClock;

/**
 * 监控设备上是否存在任意 VPN 网络。
 *
 * <p>每 20 秒检查一次；网络恢复后延迟 10 秒复查；多次网络回调会合并去抖。
 * 仅在 VPN 状态发生变化或出现错误时写 EventLog。未检测到 VPN 时，限速向
 * Tailscale 的显式接收器发送连接请求。检测到任意 VPN 时不会发送该请求，
 * 也不会把本地 VPN 存在误报为远端正常。</p>
 */
public final class VpnMonitor {
    private static final long CHECK_INTERVAL_MS = 20_000L;
    private static final long NETWORK_RECHECK_DELAY_MS = 10_000L;
    private static final long CONNECT_RATE_LIMIT_MS = 60_000L;

    private static final String TAILSCALE_PACKAGE = "com.tailscale.ipn";
    private static final String TAILSCALE_RECEIVER = "com.tailscale.ipn.IPNReceiver";
    private static final String ACTION_CONNECT_VPN = "com.tailscale.ipn.CONNECT_VPN";

    private final Context context;
    private final Handler worker;
    private final ConnectivityManager connectivityManager;
    private final Object lock = new Object();

    private boolean started;
    private boolean callbackRegistered;
    private boolean hasState;
    private boolean vpnPresent;
    private boolean hasConnectAttempt;
    private long lastConnectAttemptAt;

    private final Runnable periodicCheck = new Runnable() {
        @Override
        public void run() {
            synchronized (lock) {
                if (!started) {
                    return;
                }
            }

            checkVpnState();

            synchronized (lock) {
                if (!started) {
                    return;
                }
                worker.removeCallbacks(periodicCheck);
                worker.postDelayed(periodicCheck, CHECK_INTERVAL_MS);
            }
        }
    };

    private final Runnable networkRecheck = new Runnable() {
        @Override
        public void run() {
            synchronized (lock) {
                if (!started) {
                    return;
                }
            }
            checkVpnState();
        }
    };

    private final ConnectivityManager.NetworkCallback networkCallback =
            new ConnectivityManager.NetworkCallback() {
                @Override
                public void onAvailable(Network network) {
                    scheduleNetworkRecheck();
                }
            };

    public VpnMonitor(Context c, Handler worker) {
        if (c == null) {
            throw new NullPointerException("context == null");
        }
        if (worker == null) {
            throw new NullPointerException("worker == null");
        }
        Context applicationContext = c.getApplicationContext();
        this.context = applicationContext != null ? applicationContext : c;
        this.worker = worker;
        Object service = this.context.getSystemService(Context.CONNECTIVITY_SERVICE);
        this.connectivityManager =
                service instanceof ConnectivityManager ? (ConnectivityManager) service : null;
    }

    public void start() {
        synchronized (lock) {
            if (started) {
                return;
            }
            started = true;
            hasState = false;
            vpnPresent = false;
            registerNetworkCallbackLocked();
            worker.removeCallbacks(periodicCheck);
            worker.removeCallbacks(networkRecheck);
            worker.post(periodicCheck);
        }
    }

    public void stop() {
        synchronized (lock) {
            started = false;
            worker.removeCallbacks(periodicCheck);
            worker.removeCallbacks(networkRecheck);
            if (callbackRegistered) {
                callbackRegistered = false;
                if (connectivityManager != null) {
                    try {
                        connectivityManager.unregisterNetworkCallback(networkCallback);
                    } catch (RuntimeException e) {
                        log("注销网络回调失败: " + e.getClass().getSimpleName());
                    }
                }
            }
        }
    }

    private void registerNetworkCallbackLocked() {
        if (callbackRegistered) {
            return;
        }
        if (connectivityManager == null) {
            log("注册网络回调失败: ConnectivityManager 不可用");
            return;
        }
        NetworkRequest request = new NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .build();
        try {
            connectivityManager.registerNetworkCallback(request, networkCallback, worker);
            callbackRegistered = true;
        } catch (RuntimeException e) {
            log("注册网络回调失败: " + e.getClass().getSimpleName());
        }
    }

    private void scheduleNetworkRecheck() {
        synchronized (lock) {
            if (!started) {
                return;
            }
            // 去抖：合并短时间内的多次网络恢复回调，只在最后一次之后延迟复查。
            worker.removeCallbacks(networkRecheck);
            worker.postDelayed(networkRecheck, NETWORK_RECHECK_DELAY_MS);
        }
    }

    private void checkVpnState() {
        final boolean present;
        try {
            present = isAnyVpnActive();
        } catch (RuntimeException e) {
            log("检测 VPN 状态失败: " + e.getClass().getSimpleName());
            return;
        }

        boolean changed;
        boolean shouldRequestConnect = false;
        synchronized (lock) {
            if (!started) {
                return;
            }
            if (!hasState) {
                hasState = true;
                vpnPresent = present;
                changed = true;
            } else {
                changed = present != vpnPresent;
                vpnPresent = present;
            }

            if (!present) {
                long now = SystemClock.elapsedRealtime();
                if (!hasConnectAttempt || now - lastConnectAttemptAt >= CONNECT_RATE_LIMIT_MS) {
                    hasConnectAttempt = true;
                    lastConnectAttemptAt = now;
                    shouldRequestConnect = true;
                }
            }
        }

        if (changed) {
            if (present) {
                log("检测到 VPN 网络");
            } else {
                log("未检测到 VPN 网络");
            }
        }

        if (shouldRequestConnect) {
            requestTailscaleConnect();
        }
    }

    @SuppressWarnings("deprecation")
    private boolean isAnyVpnActive() {
        if (connectivityManager == null) {
            throw new IllegalStateException("ConnectivityManager unavailable");
        }
        Network[] networks = connectivityManager.getAllNetworks();
        if (networks == null) {
            return false;
        }
        for (Network network : networks) {
            if (network == null) {
                continue;
            }
            NetworkCapabilities capabilities = connectivityManager.getNetworkCapabilities(network);
            if (capabilities != null
                    && capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
                return true;
            }
        }
        return false;
    }

    private void requestTailscaleConnect() {
        try {
            Intent intent = new Intent(ACTION_CONNECT_VPN);
            intent.setClassName(TAILSCALE_PACKAGE, TAILSCALE_RECEIVER);
            context.sendBroadcast(intent);
        } catch (RuntimeException e) {
            log("发送 Tailscale 连接请求失败: " + e.getClass().getSimpleName());
        }
    }

    private void log(String message) {
        try {
            EventLog.write(context, message);
        } catch (RuntimeException ignored) {
            // 日志写入失败不应影响监控任务。
        }
    }
}
