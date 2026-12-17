package com.rxsh.animations;

import android.app.ActivityManager;
import android.content.ContentResolver;
import android.content.Context;
import android.provider.Settings;
import android.widget.Toast;

/** Reads/writes the HyperOS settings that RXSH Settings controls. */
final class Tweaks {

    enum Ns { SYSTEM, SECURE, GLOBAL }

    // ---- keys (all verified on pipa / HyperOS 3) ----
    static final String LAUNCHER_RATIO = "transition_animation_duration_ratio"; // Global float 0..1
    static final String[] ANIM_SCALES = {
            Settings.Global.WINDOW_ANIMATION_SCALE,
            Settings.Global.TRANSITION_ANIMATION_SCALE,
            Settings.Global.ANIMATOR_DURATION_SCALE };
    static final String[] ISLAND_KEYS = {          // Global; SystemUI shows the island only when the launcher "supports" it
            "support_dynamic_island", "support_dynamic_island_blur", "support_dynamic_island_middle" };
    static final String NET_SPEED = "status_bar_show_network_speed";          // System
    static final String NOTIF_ICONS = "status_bar_show_notification_icon";     // System
    static final String NO_LABELS = "miui_home_no_word_model";                 // System, 1 = hide app names
    static final String POWER_KEY = "long_press_power_key";                    // System: launch_google_search | none
    static final String CORNER_ASSIST = "assist_touch_gesture_enabled";        // Secure
    static final String DEVICE_LEVEL = "deviceLevelList";                      // System, g:3 = high GPU tier

    // Markers: the RXSH boot script stops re-applying a section once the user changed it here
    static final String M_ANIM = "rxsh_anim_custom", M_ISLAND = "rxsh_custom_island",
            M_STATUSBAR = "rxsh_custom_statusbar", M_HOME = "rxsh_custom_home",
            M_ASSISTANT = "rxsh_custom_assistant", M_EFFECTS = "rxsh_custom_effects";

    private final Context ctx;
    private final ContentResolver cr;
    private long lastErrorToast;

    Tweaks(Context ctx) {
        this.ctx = ctx;
        this.cr = ctx.getContentResolver();
    }

    /** Returns null if the key is unset or not readable (hidden keys need a system app on Android 12+). */
    String get(Ns ns, String key) {
        try {
            switch (ns) {
                case SYSTEM: return Settings.System.getString(cr, key);
                case SECURE: return Settings.Secure.getString(cr, key);
                default:     return Settings.Global.getString(cr, key);
            }
        } catch (RuntimeException e) {
            return null;
        }
    }

    float getFloat(Ns ns, String key, float def) {
        try { String v = get(ns, key); return v == null ? def : Float.parseFloat(v); }
        catch (NumberFormatException e) { return def; }
    }

    boolean is(Ns ns, String key, String value, boolean defIfMissing) {
        String v = get(ns, key);
        return v == null ? defIfMissing : v.equals(value);
    }

    boolean put(Ns ns, String key, String value) {
        try {
            switch (ns) {
                case SYSTEM: return Settings.System.putString(cr, key, value);
                case SECURE: return Settings.Secure.putString(cr, key, value);
                default:     return Settings.Global.putString(cr, key, value);
            }
        } catch (RuntimeException e) {
            long now = System.currentTimeMillis();
            if (now - lastErrorToast > 3000) {
                lastErrorToast = now;
                Toast.makeText(ctx, "Can't change this yet - reboot once so RXSH Settings runs as a system app",
                        Toast.LENGTH_LONG).show();
            }
            return false;
        }
    }

    void mark(String marker) { put(Ns.GLOBAL, marker, "1"); }

    // ---- feature helpers ----

    float launcherRatio() { return Math.max(0f, Math.min(1f, getFloat(Ns.GLOBAL, LAUNCHER_RATIO, 1f))); }
    float animScale()     { return getFloat(Ns.GLOBAL, Settings.Global.ANIMATOR_DURATION_SCALE, 1f); }

    boolean setLauncherRatio(float r) { boolean ok = put(Ns.GLOBAL, LAUNCHER_RATIO, fmt(r)); if (ok) mark(M_ANIM); return ok; }
    boolean setAnimScale(float s) {
        boolean ok = true;
        for (String k : ANIM_SCALES) ok &= put(Ns.GLOBAL, k, fmt(s));
        if (ok) mark(M_ANIM);
        return ok;
    }

    /**
     * HyperOS (WindowManagerServiceImpl.initAnimationScale) re-applies persist.sys.animation_scale at every boot
     * and only updates that property itself on internal events, so values set via Settings revert to 1.0.
     * Save the property too (needs root, already granted for icon size). Call when the user finishes a change.
     */
    void persistAnimScale() {
        String v = fmt(animScale());
        runRoot("setprop persist.sys.animation_scale " + v + "," + v + "," + v, null,
                "Root access is needed to keep the animation speed after reboot - allow RXSH Settings in Magisk");
    }

    boolean islandOn() { return is(Ns.GLOBAL, ISLAND_KEYS[0], "1", false); }
    void setIsland(boolean on) {
        for (String k : ISLAND_KEYS) put(Ns.GLOBAL, k, on ? "1" : "0");
        mark(M_ISLAND);
    }

    boolean powerOpensAssistant() { return is(Ns.SYSTEM, POWER_KEY, "launch_google_search", false); }
    void setPowerOpensAssistant(boolean assistant) {
        put(Ns.SYSTEM, POWER_KEY, assistant ? "launch_google_search" : "none");
        put(Ns.SYSTEM, "long_press_power_launch_xiaoai", "0");
        put(Ns.GLOBAL, "power_button_long_press", assistant ? "5" : "1");
        mark(M_ASSISTANT);
    }

    boolean highEndEffects() { String v = get(Ns.SYSTEM, DEVICE_LEVEL); return v != null && v.contains("g:3"); }
    void setHighEndEffects(boolean on) {
        put(Ns.SYSTEM, DEVICE_LEVEL, on ? "v:1,c:3,g:3" : "v:1,c:3,g:2");
        mark(M_EFFECTS);
    }

    /** Restart the HyperOS launcher so it re-reads its settings. */
    void restartHome() {
        try {
            ActivityManager am = ctx.getSystemService(ActivityManager.class);
            am.getClass().getMethod("forceStopPackage", String.class).invoke(am, "com.miui.home");
            return;
        } catch (Throwable ignored) { }
        new Thread(() -> {   // fallback: root (Magisk may ask once)
            try { Runtime.getRuntime().exec(new String[]{"su", "-c", "am force-stop com.miui.home"}).waitFor(); }
            catch (Exception ignored) { }
        }).start();
    }

    // ---- Home screen icon size (iPadOS-style Small / Large) ----
    // The HyperOS launcher keeps two icon scales in its own SharedPreferences (clamped 0.8..1.2):
    // "icon_size_scale" with app names, "icon_size_scale_no_word" when names are hidden.
    // Editing another app's prefs needs root, so this goes through su (Magisk asks once).
    static final String LAUNCHER_PREFS = "/data/user_de/0/com.miui.home/shared_prefs/launcher_sharedpreference.xml";
    static final float ICON_MIN = 0.8f, ICON_MAX = 1.2f, ICON_DEFAULT_LARGE = 1.14f, ICON_DEFAULT_SMALL = 1.0f;

    boolean largeIcons() { return is(Ns.SYSTEM, NO_LABELS, "1", false); }

    /** Last size chosen in RXSH Settings for a mode (the launcher's own file isn't readable without root). */
    float iconSize(boolean large) {
        return ctx.getSharedPreferences("rxsh", Context.MODE_PRIVATE)
                .getFloat(large ? "icon_large" : "icon_small", large ? ICON_DEFAULT_LARGE : ICON_DEFAULT_SMALL);
    }

    /** Switch Small/Large and set that mode's icon size, then restart the Home screen. */
    void applyIcons(boolean large, float size, Runnable onDone) {
        float s = Math.max(ICON_MIN, Math.min(ICON_MAX, size));
        ctx.getSharedPreferences("rxsh", Context.MODE_PRIVATE).edit()
                .putFloat(large ? "icon_large" : "icon_small", s).apply();
        String key = large ? "icon_size_scale_no_word" : "icon_size_scale";
        String script =
                "F=" + LAUNCHER_PREFS + "\n" +
                "settings put system " + NO_LABELS + " " + (large ? "1" : "0") + "\n" +
                "settings put global " + M_HOME + " 1\n" +
                "am force-stop com.miui.home\n" +
                "if [ -f \"$F\" ]; then\n" +
                "  sed -i '/name=\"" + key + "\"/d' \"$F\"\n" +
                "  sed -i 's|</map>|    <float name=\"" + key + "\" value=\"" + fmt(s) + "\" />\\n</map>|' \"$F\"\n" +
                "fi\n" +
                "am force-stop com.miui.home\n" +
                "input keyevent KEYCODE_HOME\n";
        runRoot(script, onDone, "Root access is needed for icon size - allow RXSH Settings in Magisk");
    }

    /** Run a shell script as root in the background; reports failure (e.g. root denied) with a toast. */
    void runRoot(String script, Runnable onDone, String failMessage) {
        android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
        new Thread(() -> {
            int code;
            try {
                Process p = Runtime.getRuntime().exec(new String[]{"su"});
                try (java.io.OutputStream os = p.getOutputStream()) {
                    os.write((script + "\nexit\n").getBytes(java.nio.charset.StandardCharsets.UTF_8));
                }
                code = p.waitFor();
            } catch (Exception e) {
                code = -1;
            }
            final boolean ok = code == 0;
            main.post(() -> {
                if (!ok) Toast.makeText(ctx, failMessage, Toast.LENGTH_LONG).show();
                if (onDone != null) onDone.run();
            });
        }).start();
    }

    static String fmt(float v) {
        String s = String.format(java.util.Locale.US, "%.2f", v);
        return s.endsWith("0") ? s.substring(0, s.length() - 1) : s;
    }
}
