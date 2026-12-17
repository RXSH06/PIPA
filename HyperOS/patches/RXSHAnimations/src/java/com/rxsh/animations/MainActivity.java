package com.rxsh.animations;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Shader;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.ShapeDrawable;
import android.graphics.drawable.shapes.OvalShape;
import android.os.Build;
import android.os.Bundle;
import android.view.Display;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsetsController;
import android.view.animation.DecelerateInterpolator;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;

import java.util.Locale;

/**
 * RXSH Settings - iPadOS-style settings for RXSH OS on Xiaomi Pad 6.
 * Wide screens: sidebar + detail (like iPadOS Settings). Narrow: list -> detail with back.
 */
public class MainActivity extends Activity {

    enum Page {
        ANIMATIONS("Animations", IconDrawable.Kind.ANIMATIONS),
        ISLAND("Hyper Island", IconDrawable.Kind.ISLAND),
        STATUS_BAR("Status Bar", IconDrawable.Kind.STATUS_BAR),
        HOME("Home Screen", IconDrawable.Kind.HOME),
        ASSISTANT("Google Assistant", IconDrawable.Kind.ASSISTANT),
        EFFECTS("Visual Effects", IconDrawable.Kind.EFFECTS),
        ABOUT("About", IconDrawable.Kind.ABOUT);

        final String title; final IconDrawable.Kind icon;
        Page(String t, IconDrawable.Kind i) { title = t; icon = i; }
    }

    // Measured on pipa at launcher ratio 1.0: app open ~0.88 s, home gesture ~1.17 s
    static final float OPEN_S_AT_1 = 0.88f, HOME_S_AT_1 = 1.17f;

    private Ui ui;
    private Tweaks tw;
    private boolean twoPane;
    private Page current = Page.ANIMATIONS;
    private boolean showingDetail;          // single-pane only
    private FrameLayout detailHost;
    private final View[] sidebarRows = new View[Page.values().length];
    private final TextView[] sidebarTitles = new TextView[Page.values().length];

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        ui = new Ui(this);
        tw = new Tweaks(this);
        twoPane = getResources().getConfiguration().screenWidthDp >= 720;
        if (state != null) {
            current = Page.valueOf(state.getString("page", Page.ANIMATIONS.name()));
            showingDetail = state.getBoolean("detail", false);
        }
        styleWindow();
        build();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putString("page", current.name());
        out.putBoolean("detail", showingDetail);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (detailHost != null) showPage(current, false);   // pick up changes made elsewhere
    }

    @Override
    public void onConfigurationChanged(android.content.res.Configuration cfg) {
        super.onConfigurationChanged(cfg);
        boolean wide = cfg.screenWidthDp >= 720;
        if (wide != twoPane) { twoPane = wide; build(); }   // switch between sidebar+detail and single pane
    }

    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        if (!twoPane && showingDetail) { showingDetail = false; build(); }
        else super.onBackPressed();
    }

    private void styleWindow() {
        getWindow().setStatusBarColor(ui.bg);
        getWindow().setNavigationBarColor(ui.bg);
        getWindow().getDecorView().setBackgroundColor(ui.bg);
        WindowInsetsController c = getWindow().getInsetsController();
        if (c != null) {
            int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
        }
    }

    // ================= layout =================

    private void build() {
        detailHost = null;
        if (twoPane) {
            LinearLayout root = new LinearLayout(this);
            root.setOrientation(LinearLayout.HORIZONTAL);
            root.setBackgroundColor(ui.bg);
            root.addView(buildSidebar(), new LinearLayout.LayoutParams(ui.dp(380), ViewGroup.LayoutParams.MATCH_PARENT));
            View sep = new View(this);
            sep.setBackgroundColor(ui.separator);
            root.addView(sep, new LinearLayout.LayoutParams(Math.max(1, ui.dp(0.33f)), ViewGroup.LayoutParams.MATCH_PARENT));
            detailHost = new FrameLayout(this);
            root.addView(detailHost, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
            setContentView(root);
            showPage(current, false);
        } else if (showingDetail) {
            detailHost = new FrameLayout(this);
            detailHost.setBackgroundColor(ui.bg);
            setContentView(detailHost);
            showPage(current, false);
        } else {
            setContentView(buildSidebar());
        }
    }

    private View buildSidebar() {
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(ui.bg);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(ui.dp(20), ui.dp(18), ui.dp(20), ui.dp(30));
        sv.addView(col);

        col.addView(ui.largeTitle("Settings"));

        // Profile-style card (like the Apple ID card at the top of iPadOS Settings)
        Ui.Group profile = ui.new Group();
        LinearLayout pr = new LinearLayout(this);
        pr.setGravity(Gravity.CENTER_VERTICAL);
        pr.setPadding(ui.dp(16), ui.dp(14), ui.dp(16), ui.dp(14));
        TextView avatar = ui.text("R", 26, Color.WHITE, true);
        avatar.setGravity(Gravity.CENTER);
        ShapeDrawable circle = new ShapeDrawable(new OvalShape());
        circle.getPaint().setShader(new LinearGradient(0, 0, ui.dp(60), ui.dp(60), 0xFF5E5CE6, 0xFFBF5AF2, Shader.TileMode.CLAMP));
        avatar.setBackground(circle);
        pr.addView(avatar, new LinearLayout.LayoutParams(ui.dp(60), ui.dp(60)));
        LinearLayout pt = new LinearLayout(this);
        pt.setOrientation(LinearLayout.VERTICAL);
        pt.setPadding(ui.dp(14), 0, 0, 0);
        pt.addView(ui.text("RXSH OS", 21, ui.label, false));
        TextView sub = ui.text("Xiaomi Pad 6 · HyperOS 3 port", 13, ui.secondary, false);
        sub.setPadding(0, ui.dp(4), 0, 0);
        pt.addView(sub);
        pr.addView(pt);
        profile.add(pr);
        col.addView(profile);

        addSidebarGroup(col, Page.ANIMATIONS, Page.ISLAND, Page.STATUS_BAR, Page.HOME);
        addSidebarGroup(col, Page.ASSISTANT, Page.EFFECTS);
        addSidebarGroup(col, Page.ABOUT);
        highlightSidebar();
        return sv;
    }

    private void addSidebarGroup(LinearLayout col, Page... pages) {
        Ui.Group g = ui.new Group();
        for (Page p : pages) {
            TextView chevron = twoPane ? null : ui.valueText("›");
            LinearLayout row = ui.row(p.icon, p.title, null, chevron);
            row.setMinimumHeight(ui.dp(46));
            ui.pressable(row, () -> onSidebarTap(p));
            sidebarRows[p.ordinal()] = row;
            sidebarTitles[p.ordinal()] = (TextView) ((LinearLayout) row.getChildAt(1)).getChildAt(0);
            g.add(row, 60);
        }
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = ui.dp(22);
        col.addView(g, lp);
    }

    private void onSidebarTap(Page p) {
        current = p;
        if (twoPane) { highlightSidebar(); showPage(p, true); }
        else { showingDetail = true; build(); }
    }

    private void highlightSidebar() {
        if (!twoPane) return;
        for (Page p : Page.values()) {
            View row = sidebarRows[p.ordinal()];
            if (row == null) continue;
            boolean sel = p == current;
            if (sel) row.setBackgroundColor(ui.tint);
            else ui.pressable(row, () -> onSidebarTap(p));
            sidebarTitles[p.ordinal()].setTextColor(sel ? Color.WHITE : ui.label);
        }
    }

    private void showPage(Page p, boolean animate) {
        if (detailHost == null) return;
        ScrollView sv = new ScrollView(this);
        sv.setFillViewport(true);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        int side = twoPane ? ui.dp(36) : ui.dp(20);
        col.setPadding(side, ui.dp(18), side, ui.dp(40));
        sv.addView(col);

        if (!twoPane) {
            TextView back = ui.text("‹ Settings", 17, ui.tint, false);
            back.setPadding(0, ui.dp(4), 0, ui.dp(8));
            back.setOnClickListener(v -> onBackPressed());
            col.addView(back);
        }
        col.addView(ui.largeTitle(p.title));

        switch (p) {
            case ANIMATIONS: buildAnimations(col); break;
            case ISLAND:     buildIsland(col); break;
            case STATUS_BAR: buildStatusBar(col); break;
            case HOME:       buildHome(col); break;
            case ASSISTANT:  buildAssistant(col); break;
            case EFFECTS:    buildEffects(col); break;
            case ABOUT:      buildAbout(col); break;
        }

        detailHost.removeAllViews();
        detailHost.addView(sv);
        if (animate) {   // gentle iOS-like content transition
            sv.setAlpha(0f);
            sv.setTranslationY(ui.dp(14));
            sv.animate().alpha(1f).translationY(0).setDuration(240).setInterpolator(new DecelerateInterpolator(2f)).start();
        }
    }

    // ================= pages =================

    private void addGroup(LinearLayout col, String header, Ui.Group g, String footer) {
        if (header != null) col.addView(ui.sectionHeader(header));
        else {
            View space = new View(this);
            col.addView(space, new LinearLayout.LayoutParams(1, ui.dp(16)));
        }
        col.addView(g);
        if (footer != null) col.addView(ui.sectionFooter(footer));
    }

    private void buildAnimations(LinearLayout col) {
        final float[][] presets = {{0.50f, 0.75f}, {0.40f, 0.50f}, {1.00f, 1.00f}};

        // Presets
        Ui.Group g0 = ui.new Group();
        final TextView[] ratioVal = new TextView[1], scaleVal = new TextView[1], ratioFoot = new TextView[1];
        final SeekBar[] bars = new SeekBar[2];
        final Ui.Segmented[] seg = new Ui.Segmented[1];
        seg[0] = ui.new Segmented(new String[]{"iPadOS", "Fast", "HyperOS default"}, i -> {
            tw.setLauncherRatio(presets[i][0]);
            tw.setAnimScale(presets[i][1]);
            tw.persistAnimScale();
            showPage(Page.ANIMATIONS, false);
        });
        FrameLayout segWrap = new FrameLayout(this);
        segWrap.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        segWrap.addView(seg[0]);
        g0.add(segWrap);
        addGroup(col, "Style", g0, "iPadOS: quick but complete motion. Fast: snappier. HyperOS default: Xiaomi's original speed.");

        // Launcher ratio
        Ui.Group g1 = ui.new Group();
        ratioVal[0] = ui.valueText("");
        g1.add(ui.row(null, "Speed", null, ratioVal[0]));
        bars[0] = ui.slider(70);     // 0.30 .. 1.00
        g1.add(wrapSlider(bars[0], "Faster", "Slower"));
        addGroup(col, "Open app & home gesture", g1, "");
        ratioFoot[0] = (TextView) col.getChildAt(col.getChildCount() - 1);

        // In-app scale
        Ui.Group g2 = ui.new Group();
        scaleVal[0] = ui.valueText("");
        g2.add(ui.row(null, "Speed", null, scaleVal[0]));
        bars[1] = ui.slider(150);    // 0 .. 1.50
        g2.add(wrapSlider(bars[1], "Off", "Slower"));
        addGroup(col, "In-app animations", g2,
                "Menus, dialogs and screen changes inside apps. 1.00× is Android's default.");

        Runnable refresh = () -> {
            float r = tw.launcherRatio(), s = tw.animScale();
            bars[0].setProgress(Math.round(r * 100) - 30);
            bars[1].setProgress(Math.round(s * 100));
            ratioVal[0].setText(String.format(Locale.US, "%.2f×", r));
            scaleVal[0].setText(s == 0f ? "Off" : String.format(Locale.US, "%.2f×", s));
            ratioFoot[0].setText(String.format(Locale.US,
                    "Apps open in about %.2f s and the home gesture takes about %.2f s. The whole animation always plays — only its speed changes.",
                    r * OPEN_S_AT_1, r * HOME_S_AT_1));
            int match = -1;
            for (int i = 0; i < presets.length; i++)
                if (Math.abs(presets[i][0] - r) < 0.01f && Math.abs(presets[i][1] - s) < 0.01f) match = i;
            seg[0].setSelected(match);
        };
        bars[0].setOnSeekBarChangeListener(new SimpleSeek(p -> { tw.setLauncherRatio(snap(p + 30) / 100f); refresh.run(); }));
        bars[1].setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                if (fromUser) { tw.setAnimScale(snap(p) / 100f); refresh.run(); }
            }
            @Override public void onStartTrackingTouch(SeekBar s) { }
            @Override public void onStopTrackingTouch(SeekBar s) { tw.persistAnimScale(); }   // survive reboot
        });
        refresh.run();
    }

    private void buildIsland(LinearLayout col) {
        Ui.Group g = ui.new Group();
        IosSwitch sw = new IosSwitch(this, ui);
        sw.setChecked(tw.islandOn(), false, false);
        sw.setOnChange(tw::setIsland);
        g.add(ui.row(null, "Hyper Island", null, sw));
        addGroup(col, null, g,
                "Shows music, timers, charging and other live activities in a floating island at the top of the screen, like Dynamic Island.");
    }

    private void buildStatusBar(LinearLayout col) {
        Ui.Group g = ui.new Group();
        IosSwitch speed = new IosSwitch(this, ui);
        speed.setChecked(tw.is(Tweaks.Ns.SYSTEM, Tweaks.NET_SPEED, "1", false), false, false);
        speed.setOnChange(on -> { tw.put(Tweaks.Ns.SYSTEM, Tweaks.NET_SPEED, on ? "1" : "0"); tw.mark(Tweaks.M_STATUSBAR); });
        g.add(ui.row(null, "Network speed", "Live upload/download speed", speed));
        IosSwitch icons = new IosSwitch(this, ui);
        icons.setChecked(tw.is(Tweaks.Ns.SYSTEM, Tweaks.NOTIF_ICONS, "1", true), false, false);
        icons.setOnChange(on -> { tw.put(Tweaks.Ns.SYSTEM, Tweaks.NOTIF_ICONS, on ? "1" : "0"); tw.mark(Tweaks.M_STATUSBAR); });
        g.add(ui.row(null, "Notification icons", "App icons next to the clock", icons));
        addGroup(col, null, g, "Turn both off for a clean iPadOS-style status bar: time and date on the left, Wi-Fi and battery on the right.");
    }

    private void buildHome(LinearLayout col) {
        final boolean large = tw.largeIcons();

        // iPadOS-style icon size: Small (with names) / Large (bigger icons, no names)
        Ui.Group g = ui.new Group();
        Ui.Segmented seg = ui.new Segmented(new String[]{"Small", "Large"}, i -> {
            boolean toLarge = i == 1;
            if (toLarge == large) return;
            android.widget.Toast.makeText(this, "Applying… Home screen restarts", android.widget.Toast.LENGTH_SHORT).show();
            tw.applyIcons(toLarge, tw.iconSize(toLarge), () -> showPage(Page.HOME, false));
        });
        seg.setSelected(large ? 1 : 0);
        FrameLayout w = new FrameLayout(this);
        w.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        w.addView(seg);
        g.add(w);

        final TextView sizeVal = ui.valueText(String.format(Locale.US, "%.2f×", tw.iconSize(large)));
        g.add(ui.row(null, large ? "Large icon size" : "Small icon size", null, sizeVal));
        SeekBar bar = ui.slider(40);   // 0.80 .. 1.20
        bar.setProgress(Math.round(tw.iconSize(large) * 100) - 80);
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar s, int p, boolean fromUser) {
                sizeVal.setText(String.format(Locale.US, "%.2f×", (80 + p) / 100f));
            }
            @Override public void onStartTrackingTouch(SeekBar s) { }
            @Override public void onStopTrackingTouch(SeekBar s) {   // apply once, when the finger lifts
                tw.applyIcons(large, (80 + s.getProgress()) / 100f, null);
            }
        });
        g.add(wrapSlider(bar, "Smaller", "Bigger"));
        addGroup(col, "Icon size", g,
                "Large makes icons bigger and hides app names, like iPadOS. The dock never shows names. "
                + "Changes restart the Home screen; root access is needed (Magisk asks once).");

        Ui.Group g2 = ui.new Group();
        g2.add(ui.actionRow("Restart Home screen", () -> {
            tw.restartHome();
            android.widget.Toast.makeText(this, "Home screen restarting…", android.widget.Toast.LENGTH_SHORT).show();
        }));
        addGroup(col, null, g2, "Home screen changes appear after the Home screen restarts.");
    }

    private void buildAssistant(LinearLayout col) {
        Ui.Group g = ui.new Group();
        Ui.Segmented seg = ui.new Segmented(new String[]{"Google Assistant", "Power menu"},
                i -> tw.setPowerOpensAssistant(i == 0));
        seg.setSelected(tw.powerOpensAssistant() ? 0 : 1);
        FrameLayout w = new FrameLayout(this);
        w.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        w.addView(seg);
        g.add(w);
        addGroup(col, "Press and hold power button", g, "Power + Volume Up always opens the power menu.");

        Ui.Group g2 = ui.new Group();
        IosSwitch corner = new IosSwitch(this, ui);
        corner.setChecked(tw.is(Tweaks.Ns.SECURE, Tweaks.CORNER_ASSIST, "1", false), false, false);
        corner.setOnChange(on -> { tw.put(Tweaks.Ns.SECURE, Tweaks.CORNER_ASSIST, on ? "1" : "0"); tw.mark(Tweaks.M_ASSISTANT); });
        g2.add(ui.row(null, "Swipe from corner", "Swipe up diagonally from a bottom corner", corner));
        addGroup(col, "Gestures", g2, null);
    }

    private void buildEffects(LinearLayout col) {
        Ui.Group g = ui.new Group();
        IosSwitch hi = new IosSwitch(this, ui);
        hi.setChecked(tw.highEndEffects(), false, false);
        hi.setOnChange(tw::setHighEndEffects);
        g.add(ui.row(null, "High-end effects", "Flagship blur and animation effects", hi));
        addGroup(col, null, g,
                "HyperOS rates the Snapdragon 870 GPU as mid-range and turns some effects off. This unlocks them; it uses slightly more battery.");

        Ui.Group g2 = ui.new Group();
        g2.add(ui.actionRow("Restart Home screen", () -> {
            tw.restartHome();
            android.widget.Toast.makeText(this, "Home screen restarting…", android.widget.Toast.LENGTH_SHORT).show();
        }));
        addGroup(col, null, g2, "Takes effect on the Home screen after it restarts, and everywhere after a reboot.");
    }

    private void buildAbout(LinearLayout col) {
        Ui.Group g = ui.new Group();
        g.add(ui.row(null, "Name", null, ui.valueText(Build.DISPLAY)));
        g.add(ui.row(null, "Device", null, ui.valueText("Xiaomi Pad 6 (" + Build.DEVICE + ")")));
        g.add(ui.row(null, "HyperOS base", null, ui.valueText(Build.VERSION.INCREMENTAL)));
        g.add(ui.row(null, "Android version", null, ui.valueText(Build.VERSION.RELEASE)));
        g.add(ui.row(null, "Kernel", null, ui.valueText(String.valueOf(System.getProperty("os.version")))));
        g.add(ui.row(null, "Display", null, ui.valueText(displayInfo())));
        addGroup(col, null, g, null);

        Ui.Group g2 = ui.new Group();
        g2.add(ui.row(null, "Maintainer", null, ui.valueText("Rishi")));
        g2.add(ui.row(null, "RXSH Settings", null, ui.valueText("1.3")));
        addGroup(col, null, g2, null);
    }

    private String displayInfo() {
        Display d = getDisplay();
        if (d == null) return "";
        int w = 0, h = 0; float max = 0;
        for (Display.Mode m : d.getSupportedModes()) {
            max = Math.max(max, m.getRefreshRate());
            w = Math.max(m.getPhysicalWidth(), m.getPhysicalHeight());
            h = Math.min(m.getPhysicalWidth(), m.getPhysicalHeight());
        }
        return String.format(Locale.US, "%d × %d · up to %d Hz", w, h, Math.round(max));
    }

    // ================= helpers =================

    private View wrapSlider(SeekBar bar, String left, String right) {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);
        l.setPadding(ui.dp(16), ui.dp(4), ui.dp(16), ui.dp(8));
        l.addView(ui.text(left, 13, ui.secondary, false));
        l.addView(bar, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        l.addView(ui.text(right, 13, ui.secondary, false));
        return l;
    }

    /** Round to the nearest multiple of 5 (slider steps of 0.05). */
    private static int snap(int v) { return Math.round(v / 5f) * 5; }

    interface IntCb { void on(int progress); }

    static final class SimpleSeek implements SeekBar.OnSeekBarChangeListener {
        private final IntCb cb;
        SimpleSeek(IntCb cb) { this.cb = cb; }
        @Override public void onProgressChanged(SeekBar s, int p, boolean fromUser) { if (fromUser) cb.on(p); }
        @Override public void onStartTrackingTouch(SeekBar s) { }
        @Override public void onStopTrackingTouch(SeekBar s) { }
    }
}
