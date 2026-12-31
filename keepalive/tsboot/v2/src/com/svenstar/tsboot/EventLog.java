package com.svenstar.tsboot;

import android.content.Context;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;

/**
 * 本地事件日志：Logcat（tag=TsBoot）+ 应用私有目录按日滚动文件。
 *
 * <p>规则：</p>
 * <ul>
 *   <li>文件位于 {@code filesDir/tsboot_logs/events-yyyy-MM-dd.log}，仅本应用可访问；</li>
 *   <li>保留最近 7 个自然日（含当天），更早的日志在写入时清理；</li>
 *   <li>单日文件上限 128 KiB，超出后丢弃新事件（仍会输出到 Logcat），文件不会超限；</li>
 *   <li>所有异常均被吞掉，不向调用方抛出；</li>
 *   <li>只记录调用方传入的事件文本与时间戳，不采集设备标识、账号、路径等敏感信息。
 *       调用方也不得传入 token、密码、手机号等敏感内容。</li>
 * </ul>
 *
 * <p>线程安全：写入与读取共用同一把进程内锁。</p>
 */
final class EventLog {

    private static final String TAG = "TsBoot";
    private static final String DIR_NAME = "tsboot_logs";
    private static final String FILE_PREFIX = "events-";
    private static final String FILE_SUFFIX = ".log";

    /** 保留天数（含当天）。 */
    private static final int RETENTION_DAYS = 7;
    /** 单日文件字节上限：128 KiB。 */
    private static final long MAX_DAILY_BYTES = 128L * 1024L;
    /** recent() 返回的最大字节数：4 KiB。 */
    private static final int MAX_RECENT_BYTES = 4 * 1024;
    /** 单条事件最大字符数，避免异常长文本占满当日额度。 */
    private static final int MAX_EVENT_CHARS = 1024;

    private static final Object LOCK = new Object();

    private static final DateTimeFormatter DAY_FORMAT =
            DateTimeFormatter.ofPattern("yyyy-MM-dd", Locale.ROOT);
    private static final DateTimeFormatter TIME_FORMAT =
            DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss.SSS", Locale.ROOT);

    private EventLog() {
    }

    /**
     * 记录一条事件：输出到 Logcat（tag=TsBoot），并追加到应用私有日志文件。
     * 永不抛出异常。
     */
    static void write(Context c, String event) {
        String safe = sanitize(event);
        if (safe.isEmpty()) {
            return;
        }
        try {
            Log.i(TAG, safe);
        } catch (Throwable ignored) {
            // Logcat 不可用时不影响文件记录。
        }
        try {
            if (c == null) {
                return;
            }
            File base = c.getFilesDir();
            if (base == null) {
                return;
            }
            synchronized (LOCK) {
                File dir = new File(base, DIR_NAME);
                if (!dir.isDirectory() && !dir.mkdirs()) {
                    return;
                }
                LocalDate today = LocalDate.now();
                prune(dir, today);
                File file = new File(dir, fileName(today));
                byte[] line = (LocalDateTime.now().format(TIME_FORMAT) + " " + safe + "\n")
                        .getBytes(StandardCharsets.UTF_8);
                if (line.length > MAX_DAILY_BYTES) {
                    return;
                }
                long current = file.length();
                if (current < 0 || current + line.length > MAX_DAILY_BYTES) {
                    return;
                }
                try (FileOutputStream out = new FileOutputStream(file, true)) {
                    out.write(line);
                }
            }
        } catch (Throwable ignored) {
            // 容错：存储异常、权限异常、并发删除等均不崩溃。
        }
    }

    /**
     * 返回最近日志文本（按时间正序），UTF-8 编码后不超过 4 KiB，用于本地展示。
     * 无日志或发生异常时返回空字符串，永不抛出异常。
     */
    static String recent(Context c) {
        try {
            if (c == null) {
                return "";
            }
            File base = c.getFilesDir();
            if (base == null) {
                return "";
            }
            synchronized (LOCK) {
                File dir = new File(base, DIR_NAME);
                if (!dir.isDirectory()) {
                    return "";
                }
                LocalDate today = LocalDate.now();
                LocalDate cutoff = today.minusDays(RETENTION_DAYS - 1L);
                List<File> files = listLogFiles(dir, cutoff);
                if (files.isEmpty()) {
                    return "";
                }
                // 从最新文件向旧文件读取尾部，总量不超过 MAX_RECENT_BYTES。
                List<byte[]> chunks = new ArrayList<>();
                int remaining = MAX_RECENT_BYTES;
                boolean truncatedAtStart = false;
                for (File f : files) {
                    if (remaining <= 0) {
                        break;
                    }
                    long len = f.length();
                    if (len <= 0) {
                        continue;
                    }
                    int want = (int) Math.min(len, (long) remaining);
                    byte[] tail = readTail(f, want);
                    if (tail.length == 0) {
                        continue;
                    }
                    chunks.add(tail);
                    remaining -= tail.length;
                    if (want < len) {
                        // 最旧的那段从行中间截断，展示时需丢弃不完整的首行。
                        truncatedAtStart = true;
                        break;
                    }
                }
                if (chunks.isEmpty()) {
                    return "";
                }
                ByteArrayOutputStream out = new ByteArrayOutputStream(MAX_RECENT_BYTES);
                for (int i = chunks.size() - 1; i >= 0; i--) {
                    out.write(chunks.get(i));
                }
                byte[] all = out.toByteArray();
                int start = 0;
                if (truncatedAtStart) {
                    int nl = -1;
                    for (int i = 0; i < all.length; i++) {
                        if (all[i] == '\n') {
                            nl = i;
                            break;
                        }
                    }
                    if (nl >= 0 && nl + 1 < all.length) {
                        start = nl + 1;
                    } else {
                        // 极端情况（单行超过窗口且无完整行）：保留窗口尾部，避免返回空。
                        start = 0;
                    }
                }
                // 跳过可能残留的 UTF-8 续字节，避免首字符乱码。
                while (start < all.length && (all[start] & 0xC0) == 0x80) {
                    start++;
                }
                if (start >= all.length) {
                    return "";
                }
                int len = all.length - start;
                if (len > MAX_RECENT_BYTES) {
                    len = MAX_RECENT_BYTES;
                }
                return new String(all, start, len, StandardCharsets.UTF_8);
            }
        } catch (Throwable ignored) {
            return "";
        }
    }

    private static String fileName(LocalDate day) {
        return FILE_PREFIX + day.format(DAY_FORMAT) + FILE_SUFFIX;
    }

    /** 清理早于保留窗口的日志文件；单个删除失败不影响其它文件。 */
    private static void prune(File dir, LocalDate today) {
        try {
            LocalDate cutoff = today.minusDays(RETENTION_DAYS - 1L);
            File[] entries = dir.listFiles();
            if (entries == null) {
                return;
            }
            for (File f : entries) {
                if (f == null || !f.isFile()) {
                    continue;
                }
                LocalDate day = parseDay(f.getName());
                if (day != null && day.isBefore(cutoff)) {
                    // 显式单个文件删除，失败忽略。
                    //noinspection ResultOfMethodCallIgnored
                    f.delete();
                }
            }
        } catch (Throwable ignored) {
            // 忽略清理异常。
        }
    }

    /** 列出保留窗口内的日志文件，按日期从新到旧排序。 */
    private static List<File> listLogFiles(File dir, LocalDate cutoff) {
        List<File> result = new ArrayList<>();
        try {
            File[] entries = dir.listFiles();
            if (entries == null) {
                return result;
            }
            for (File f : entries) {
                if (f == null || !f.isFile()) {
                    continue;
                }
                LocalDate day = parseDay(f.getName());
                if (day != null && !day.isBefore(cutoff)) {
                    result.add(f);
                }
            }
            Collections.sort(result, new Comparator<File>() {
                @Override
                public int compare(File a, File b) {
                    // ISO 日期文件名可直接按名称倒序，新的在前。
                    return b.getName().compareTo(a.getName());
                }
            });
        } catch (Throwable ignored) {
            // 返回已收集的部分。
        }
        return result;
    }

    private static LocalDate parseDay(String name) {
        try {
            if (name == null
                    || !name.startsWith(FILE_PREFIX)
                    || !name.endsWith(FILE_SUFFIX)) {
                return null;
            }
            int start = FILE_PREFIX.length();
            int end = name.length() - FILE_SUFFIX.length();
            if (end - start != 10) {
                return null;
            }
            return LocalDate.parse(name.substring(start, end), DAY_FORMAT);
        } catch (Throwable ignored) {
            return null;
        }
    }

    /** 读取文件末尾至多 maxBytes 字节。 */
    private static byte[] readTail(File f, int maxBytes) {
        if (maxBytes <= 0) {
            return new byte[0];
        }
        try (RandomAccessFile raf = new RandomAccessFile(f, "r")) {
            long len = raf.length();
            int toRead = (int) Math.min(len, (long) maxBytes);
            if (toRead <= 0) {
                return new byte[0];
            }
            raf.seek(len - toRead);
            byte[] buf = new byte[toRead];
            int off = 0;
            while (off < toRead) {
                int n = raf.read(buf, off, toRead - off);
                if (n < 0) {
                    break;
                }
                off += n;
            }
            if (off == toRead) {
                return buf;
            }
            byte[] smaller = new byte[off];
            System.arraycopy(buf, 0, smaller, 0, off);
            return smaller;
        } catch (Throwable ignored) {
            return new byte[0];
        }
    }

    /**
     * 归一化事件文本：换行/制表符转空格、去除控制字符、压缩连续空格、裁剪首尾空白并限制长度。
     * 返回空串表示无需记录。
     */
    private static String sanitize(String event) {
        if (event == null || event.isEmpty()) {
            return "";
        }
        StringBuilder sb = new StringBuilder(Math.min(event.length(), MAX_EVENT_CHARS + 4));
        boolean truncated = false;
        boolean prevSpace = false;
        int appended = 0;
        for (int i = 0; i < event.length(); i++) {
            char ch = event.charAt(i);
            char out;
            if (ch == '\r' || ch == '\n' || ch == '\t') {
                out = ' ';
            } else if (ch < 0x20 || ch == 0x7f) {
                continue;
            } else {
                out = ch;
            }
            if (out == ' ') {
                if (prevSpace) {
                    continue;
                }
                prevSpace = true;
            } else {
                prevSpace = false;
            }
            if (appended >= MAX_EVENT_CHARS) {
                truncated = true;
                break;
            }
            sb.append(out);
            appended++;
        }
        int start = 0;
        int end = sb.length();
        while (start < end && sb.charAt(start) == ' ') {
            start++;
        }
        while (end > start && sb.charAt(end - 1) == ' ') {
            end--;
        }
        String s = sb.substring(start, end);
        if (truncated && !s.isEmpty()) {
            if (Character.isHighSurrogate(s.charAt(s.length() - 1))) {
                s = s.substring(0, s.length() - 1);
            }
            s = s + "...";
        }
        return s;
    }
}
