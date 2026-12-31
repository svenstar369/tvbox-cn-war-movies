package com.svenstar.tsboot;

import java.io.IOException;
import java.net.BindException;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.util.function.LongSupplier;

/**
 * Pure JVM boundary tests for {@link AdbMonitor}. Run via main; no test
 * framework dependency is required.
 */
public final class AdbMonitorTest {
    private static int checks;

    public static void main(String[] args) throws Exception {
        testInitialState();
        testProbeAgainstLocalListener();
        testFailureThresholdAndRecheckDelay();
        testSuccessResetsFailureStreak();
        testCooldownBoundary();
        testMaxThreeRepairsPerInstance();
        testSuccessClearsCooldownButKeepsRepairBudget();
        testNegativeElapsedMsIsAccepted();
        System.out.println("AdbMonitorTest: " + checks + " checks passed");
    }

    private static void testInitialState() {
        FakeClock clock = new FakeClock(0L);
        AdbMonitor monitor = new AdbMonitor(clock);
        assertEquals(60_000L, monitor.nextDelayMs(), "initial delay is 60s");
        assertEquals(0, monitor.lastElapsedMs(), "initial elapsed is 0");
    }

    private static void testProbeAgainstLocalListener() throws Exception {
        AdbMonitor monitor = new AdbMonitor();
        ServerSocket server = new ServerSocket();
        try {
            server.setReuseAddress(true);
            try {
                server.bind(new InetSocketAddress("127.0.0.1", 5555));
            } catch (BindException e) {
                // Port already occupied (for example by a real adb daemon):
                // probe must still return a boolean without throwing.
                boolean ignored = monitor.probe();
                check(ignored || !ignored, "probe returns without throwing on busy port");
                System.out.println("NOTE: skipped listener probe checks; port 5555 busy");
                return;
            }

            check(monitor.probe(), "probe true while 127.0.0.1:5555 listens");
            server.close();
            server = null;

            long started = System.nanoTime();
            boolean result = monitor.probe();
            long elapsedMs = (System.nanoTime() - started) / 1_000_000L;
            check(!result, "probe false after listener closed");
            check(elapsedMs <= 2_500L, "closed-port probe returns within timeout window");
        } finally {
            if (server != null) {
                try {
                    server.close();
                } catch (IOException ignored) {
                    // best effort cleanup
                }
            }
        }
    }

    private static void testFailureThresholdAndRecheckDelay() {
        FakeClock clock = new FakeClock(1_000L);
        AdbMonitor monitor = new AdbMonitor(clock);

        check(!monitor.record(false, 5L), "1st failure does not suggest repair");
        assertEquals(10_000L, monitor.nextDelayMs(), "delay after 1st failure is 10s");

        check(!monitor.record(false, 5L), "2nd failure does not suggest repair");
        assertEquals(10_000L, monitor.nextDelayMs(), "delay after 2nd failure is 10s");

        check(monitor.record(false, 5L), "3rd consecutive failure suggests repair");
        assertEquals(60_000L, monitor.nextDelayMs(), "delay in cooldown is 60s");
        assertEquals(5L, monitor.lastElapsedMs(), "elapsed recorded");

        check(!monitor.record(false, 5L), "failure during cooldown does not suggest again");
        assertEquals(60_000L, monitor.nextDelayMs(), "still 60s while cooling down");
    }

    private static void testSuccessResetsFailureStreak() {
        FakeClock clock = new FakeClock(0L);
        AdbMonitor monitor = new AdbMonitor(clock);

        check(!monitor.record(false, 10L), "failure 1");
        check(!monitor.record(false, 10L), "failure 2");
        check(!monitor.record(true, 3L), "success never suggests repair");
        assertEquals(60_000L, monitor.nextDelayMs(), "success returns to 60s delay");

        check(!monitor.record(false, 10L), "new failure 1 after success");
        check(!monitor.record(false, 10L), "new failure 2 after success");
        check(monitor.record(false, 10L), "new failure 3 after success suggests repair");
    }

    private static void testCooldownBoundary() {
        FakeClock clock = new FakeClock(0L);
        AdbMonitor monitor = new AdbMonitor(clock);

        check(!monitor.record(false, 1L), "failure 1");
        check(!monitor.record(false, 1L), "failure 2");
        check(monitor.record(false, 1L), "failure 3 suggests repair at t=0");

        clock.now = AdbMonitor.COOLDOWN_MS - 1L;
        assertEquals(60_000L, monitor.nextDelayMs(), "1ms before cooldown end is 60s");
        check(!monitor.record(false, 1L), "failure 1ms before cooldown end is suppressed");

        clock.now = AdbMonitor.COOLDOWN_MS;
        assertEquals(10_000L, monitor.nextDelayMs(), "at cooldown end failure recheck is 10s");
        check(monitor.record(false, 1L), "at cooldown end failure suggests 2nd repair");
        assertEquals(60_000L, monitor.nextDelayMs(), "new cooldown restarts 60s delay");
    }

    private static void testMaxThreeRepairsPerInstance() {
        FakeClock clock = new FakeClock(0L);
        AdbMonitor monitor = new AdbMonitor(clock);

        check(!monitor.record(false, 1L), "failure 1");
        check(!monitor.record(false, 1L), "failure 2");
        check(monitor.record(false, 1L), "repair #1");

        clock.now = AdbMonitor.COOLDOWN_MS;
        check(monitor.record(false, 1L), "repair #2");

        clock.now = 2L * AdbMonitor.COOLDOWN_MS;
        check(monitor.record(false, 1L), "repair #3");

        clock.now = 3L * AdbMonitor.COOLDOWN_MS;
        check(!monitor.record(false, 1L), "repair #4 refused by per-instance limit");
        assertEquals(10_000L, monitor.nextDelayMs(), "exhausted repairs still recheck at 10s");

        clock.now = 10L * AdbMonitor.COOLDOWN_MS;
        check(!monitor.record(false, 1L), "limit remains enforced later");
    }

    private static void testSuccessClearsCooldownButKeepsRepairBudget() {
        FakeClock clock = new FakeClock(0L);
        AdbMonitor monitor = new AdbMonitor(clock);

        check(!monitor.record(false, 1L), "failure 1");
        check(!monitor.record(false, 1L), "failure 2");
        check(monitor.record(false, 1L), "repair #1");
        check(!monitor.record(true, 2L), "success during cooldown");
        assertEquals(60_000L, monitor.nextDelayMs(), "success keeps normal 60s delay");

        clock.now = 1L;
        check(!monitor.record(false, 1L), "failure 1 after success");
        check(!monitor.record(false, 1L), "failure 2 after success");
        check(monitor.record(false, 1L), "repair #2 after success cleared cooldown");

        check(!monitor.record(true, 1L), "success again");
        clock.now = 2L;
        check(!monitor.record(false, 1L), "failure 1");
        check(!monitor.record(false, 1L), "failure 2");
        check(monitor.record(false, 1L), "repair #3");

        check(!monitor.record(true, 1L), "success after third repair");
        clock.now = 3L;
        check(!monitor.record(false, 1L), "failure 1");
        check(!monitor.record(false, 1L), "failure 2");
        check(!monitor.record(false, 1L), "repair #4 refused even after success");
    }

    private static void testNegativeElapsedMsIsAccepted() {
        FakeClock clock = new FakeClock(-5_000L);
        AdbMonitor monitor = new AdbMonitor(clock);

        // Negative clock must not look like an active cooldown.
        assertEquals(60_000L, monitor.nextDelayMs(), "negative clock initial delay is 60s");
        check(!monitor.record(false, -1L), "failure 1 with negative elapsed");
        check(!monitor.record(false, -1L), "failure 2 with negative elapsed");
        check(monitor.record(false, -1L), "failure 3 suggests repair despite negative values");
    }

    private static void check(boolean condition, String message) {
        checks++;
        if (!condition) {
            throw new AssertionError("FAILED: " + message);
        }
    }

    private static void assertEquals(long expected, long actual, String message) {
        checks++;
        if (expected != actual) {
            throw new AssertionError(
                    "FAILED: " + message + " (expected " + expected + ", actual " + actual + ")");
        }
    }

    private static final class FakeClock implements LongSupplier {
        long now;

        FakeClock(long start) {
            this.now = start;
        }

        @Override
        public long getAsLong() {
            return now;
        }
    }
}
