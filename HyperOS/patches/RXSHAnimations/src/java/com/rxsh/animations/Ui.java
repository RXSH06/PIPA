package com.rxsh.animations;

import android.content.Context;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;

/** iOS / iPadOS-style palette and building blocks (grouped inset lists). */
final class Ui {

    final Context ctx;
    final boolean dark;
    // iOS system colors (light / dark)
    final int bg, card, label, secondary, separator, tint, green, fillOff, segBg, segSelected, rowPressed;

    Ui(Context ctx) {
        this.ctx = ctx;
        dark = (ctx.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        bg          = dark ? 0xFF000000 : 0xFFF2F2F7;   // systemGroupedBackground
        card        = dark ? 0xFF1C1C1E : 0xFFFFFFFF;   // secondarySystemGroupedBackground
        label       = dark ? 0xFFFFFFFF : 0xFF000000;
        secondary   = dark ? 0x99EBEBF5 : 0x993C3C43;   // secondaryLabel
        separator   = dark ? 0xFF38383A : 0xFFC6C6C8;
        tint        = dark ? 0xFF0A84FF : 0xFF007AFF;   // systemBlue
        green       = dark ? 0xFF30D158 : 0xFF34C759;   // systemGreen
        fillOff     = dark ? 0xFF39393D : 0xFFE9E9EA;   // switch off track
        segBg       = dark ? 0x3D767680 : 0x1F767680;   // tertiarySystemFill
        segSelected = dark ? 0xFF636366 : 0xFFFFFFFF;
        rowPressed  = dark ? 0xFF2C2C2E : 0xFFE5E5EA;
    }

    int dp(float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                ctx.getResources().getDisplayMetrics()));
    }

    static GradientDrawable rounded(int color, float radiusPx) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(radiusPx);
        return d;
    }

    TextView text(String s, float sp, int color, boolean bold) {
        TextView t = new TextView(ctx);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        t.setIncludeFontPadding(false);
        return t;
    }

    TextView largeTitle(String s) {
        TextView t = text(s, 34, label, true);
        t.setLetterSpacing(-0.01f);
        t.setPadding(dp(4), dp(8), 0, dp(14));
        return t;
    }

    /** Small gray caps header above a group, like iOS section headers. */
    TextView sectionHeader(String s) {
        TextView t = text(s.toUpperCase(), 13, secondary, false);
        t.setLetterSpacing(0.02f);
        t.setPadding(dp(16), dp(22), dp(16), dp(7));
        return t;
    }

    TextView sectionFooter(String s) {
        TextView t = text(s, 13, secondary, false);
        t.setLineSpacing(dp(2), 1f);
        t.setPadding(dp(16), dp(7), dp(16), 0);
        return t;
    }

    /** Rounded white card that holds rows separated by inset hairlines. */
    final class Group extends LinearLayout {
        private int rows = 0;
        Group() {
            super(ctx);
            setOrientation(VERTICAL);
            setBackground(rounded(card, dp(12)));
            setClipToOutline(true);
        }
        Group add(View row, int separatorInsetDp) {
            if (rows++ > 0) {
                View sep = new View(ctx);
                sep.setBackgroundColor(separator);
                LayoutParams lp = new LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, dp(0.33f)));
                lp.setMarginStart(dp(separatorInsetDp));
                addView(sep, lp);
            }
            addView(row, new LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            return this;
        }
        Group add(View row) { return add(row, 16); }
    }

    /** Standard row: [icon] title / subtitle ........ trailing */
    LinearLayout row(IconDrawable.Kind icon, String title, String subtitle, View trailing) {
        LinearLayout r = new LinearLayout(ctx);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setMinimumHeight(dp(50));
        r.setPadding(dp(16), dp(8), dp(16), dp(8));
        if (icon != null) {
            View tile = new View(ctx);
            tile.setBackground(new IconDrawable(icon, dp(7)));
            LinearLayout.LayoutParams ip = new LinearLayout.LayoutParams(dp(30), dp(30));
            ip.setMarginEnd(dp(14));
            r.addView(tile, ip);
        }
        LinearLayout texts = new LinearLayout(ctx);
        texts.setOrientation(LinearLayout.VERTICAL);
        TextView t = text(title, 17, label, false);
        texts.addView(t);
        if (subtitle != null) {
            TextView s = text(subtitle, 13, secondary, false);
            s.setPadding(0, dp(3), 0, 0);
            texts.addView(s);
        }
        r.addView(texts, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        if (trailing != null) {
            LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            tp.setMarginStart(dp(12));
            r.addView(trailing, tp);
        }
        return r;
    }

    /** Make a row tappable with the iOS gray press highlight. */
    void pressable(View v, Runnable onClick) {
        android.graphics.drawable.StateListDrawable s = new android.graphics.drawable.StateListDrawable();
        s.addState(new int[]{android.R.attr.state_pressed}, new android.graphics.drawable.ColorDrawable(rowPressed));
        s.addState(new int[]{}, new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
        v.setBackground(s);
        v.setClickable(true);
        v.setOnClickListener(x -> onClick.run());
    }

    TextView valueText(String s) {
        TextView t = text(s, 17, secondary, false);
        t.setSingleLine(true);
        t.setEllipsize(TextUtils.TruncateAt.END);
        return t;
    }

    /** Blue action row ("Restart Home screen"), like an iOS button cell. */
    LinearLayout actionRow(String title, Runnable onClick) {
        LinearLayout r = new LinearLayout(ctx);
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setMinimumHeight(dp(50));
        r.setPadding(dp(16), dp(8), dp(16), dp(8));
        r.addView(text(title, 17, tint, false));
        pressable(r, onClick);
        return r;
    }

    /** iOS-style slider: blue fill, light track, white round thumb. */
    SeekBar slider(int max) {
        SeekBar s = new SeekBar(ctx);
        s.setMax(max);
        s.setProgressTintList(ColorStateList.valueOf(tint));
        s.setProgressBackgroundTintList(ColorStateList.valueOf(dark ? 0xFF48484A : 0xFFD1D1D6));
        GradientDrawable thumb = new GradientDrawable();
        thumb.setShape(GradientDrawable.OVAL);
        thumb.setColor(Color.WHITE);
        thumb.setStroke(Math.max(1, dp(0.5f)), dark ? 0x00000000 : 0x26000000);
        thumb.setSize(dp(28), dp(28));
        s.setThumb(thumb);
        s.setThumbOffset(dp(2));
        s.setSplitTrack(false);
        s.setPadding(dp(14), dp(10), dp(14), dp(10));
        return s;
    }

    interface OnSegment { void onSelect(int index); }

    /** iOS UISegmentedControl. */
    final class Segmented extends LinearLayout {
        private final TextView[] items;
        private int selected = -1;
        Segmented(String[] labels, OnSegment cb) {
            super(ctx);
            setOrientation(HORIZONTAL);
            setPadding(dp(2), dp(2), dp(2), dp(2));
            setBackground(rounded(segBg, dp(9)));
            items = new TextView[labels.length];
            for (int i = 0; i < labels.length; i++) {
                final int idx = i;
                TextView t = text(labels[i], 13, label, false);
                t.setGravity(Gravity.CENTER);
                t.setPadding(dp(10), dp(7), dp(10), dp(7));
                t.setOnClickListener(v -> { setSelected(idx); cb.onSelect(idx); });
                addView(t, new LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
                items[i] = t;
            }
        }
        void setSelected(int idx) {
            selected = idx;
            for (int i = 0; i < items.length; i++) {
                boolean on = i == idx;
                items[i].setBackground(on ? rounded(segSelected, dp(7)) : null);
                items[i].setElevation(on ? dp(1.5f) : 0);
                items[i].setTypeface(Typeface.create("sans-serif", on ? Typeface.BOLD : Typeface.NORMAL));
            }
        }
    }
}
