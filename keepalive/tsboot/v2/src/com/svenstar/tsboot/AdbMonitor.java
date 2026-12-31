package com.svenstar.tsboot;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.function.LongSupplier;

/**
 * Local-only ADB port health monitor.
 *
 * <p>Probes only 127.0.0.1:5555 and tracks consecutive probe failures to decide
 * when a repair should be suggested. It never performs repairs or device
 * operations itself; callers own any follow-up action.</p>
 *
 * <p>State is per instance: three consecutive failures suggest a repair,
 * a successful probe clears the failure streak, suggested repairs are rate
 * limited by a 30 minute cooldown, and at most three repairs are suggested
 * over the lifetime of one instance.</p>
 */
public final class AdbMonitor {
    static final String ADB_HOST = "127.0.0.1";
    static final int ADB_PORT = 5555;
    static final int PROBE_TIMEOUT_MS = 2000;

    static final int FAILURE_THRESHOLD = 3;
    static final int MAX_REPAIRS = 3;
    static final long COOLDOWN_MS = 30L * 60L * 1000L;

    static final long NORMAL_DELAY_MS = 60_000L;
    static final long FAILURE_RECHECK_DELAY_MS = 10_000L;
    static final long COOLDOWN_DELAY_MS = 60_000L;

    private final LongSupplier clockMs;

    private int consecutiveFailures;
    private int repairCount;
    private long cooldownUntilMs = Long.MIN_VALUE;
    private long lastElapsedMs;

    public AdbMonitor() {
        this(() -> System.nanoTime() / 1_000_000L);
    }

    /** Test seam: inject a monotonic millisecond clock. */
    AdbMonitor(LongSupplier clockMs) {
        if (clockMs == null) {
            throw new NullPointerException("clockMs");
        }
        this.clockMs = clockMs;
    }

    /**
     * Attempts a TCP connection to 127.0.0.1:5555 with a 2 second timeout.
     *
     * @return true if the connection was established, false otherwise
     */
    public boolean probe() {
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress(ADB_HOST, ADB_PORT), PROBE_TIMEOUT_MS);
            return true;
        } catch (IOException | RuntimeException e) {
            return false;
        }
    }

    /**
     * Records one probe result.
     *
     * @param ok whether the probe connected successfully
     * @param elapsedMs probe duration in milliseconds (recorded, not used for
     *                  the failure decision)
     * @return true when this failure completes the failure streak and a repair
     *         is suggested, subject to the cooldown and per-instance limit
     */
    public synchronized boolean record(boolean ok, long elapsedMs) {
        lastElapsedMs = elapsedMs;
        if (ok) {
            consecutiveFailures = 0;
            cooldownUntilMs = Long.MIN_VALUE;
            return false;
        }

        if (consecutiveFailures < FAILURE_THRESHOLD) {
            consecutiveFailures++;
        }
        if (consecutiveFailures < FAILURE_THRESHOLD) {
            return false;
        }
        if (repairCount >= MAX_REPAIRS) {
            return false;
        }

        long now = clockMs.getAsLong();
        if (cooldownUntilMs != Long.MIN_VALUE && now < cooldownUntilMs) {
            return false;
        }

        repairCount++;
        cooldownUntilMs = now + COOLDOWN_MS;
        return true;
    }

    /**
     * Returns the delay before the next probe.
     *
     * @return 60 seconds normally or while in cooldown, 10 seconds while
     *         failures are being rechecked outside cooldown
     */
    public synchronized long nextDelayMs() {
        long now = clockMs.getAsLong();
        if (cooldownUntilMs != Long.MIN_VALUE && now < cooldownUntilMs) {
            return COOLDOWN_DELAY_MS;
        }
        if (consecutiveFailures > 0) {
            return FAILURE_RECHECK_DELAY_MS;
        }
        return NORMAL_DELAY_MS;
    }

    synchronized long lastElapsedMs() {
        return lastElapsedMs;
    }
}
