package com.rxsh.animations;

import android.animation.ArgbEvaluator;
import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.view.View;
import android.view.animation.PathInterpolator;

/** A UISwitch look-alike: green pill track, white knob with soft shadow, animated. */
final class IosSwitch extends View {

    interface OnChange { void onChange(boolean checked); }

    private final Ui ui;
    private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint knob = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF rect = new RectF();
    private final ArgbEvaluator argb = new ArgbEvaluator();
    private boolean checked;
    private float pos;          // 0 = off, 1 = on
    private ValueAnimator anim;
    private OnChange listener;

    IosSwitch(Context c, Ui ui) {
        super(c);
        this.ui = ui;
        knob.setColor(Color.WHITE);
        knob.setShadowLayer(ui.dp(2.5f), 0, ui.dp(1.5f), 0x33000000);
        setLayerType(LAYER_TYPE_SOFTWARE, null);   // needed for the knob shadow
        setOnClickListener(v -> setChecked(!checked, true, true));
        setContentDescription("switch");
    }

    void setOnChange(OnChange l) { listener = l; }

    boolean isChecked() { return checked; }

    void setChecked(boolean value, boolean animate, boolean fromUser) {
        if (value == checked && (anim == null || !anim.isRunning())) { pos = value ? 1 : 0; invalidate(); return; }
        checked = value;
        if (anim != null) anim.cancel();
        if (!animate) { pos = value ? 1 : 0; invalidate(); }
        else {
            anim = ValueAnimator.ofFloat(pos, value ? 1 : 0);
            anim.setDuration(260);
            anim.setInterpolator(new PathInterpolator(0.25f, 1.1f, 0.4f, 1f)); // slight iOS-like overshoot
            anim.addUpdateListener(a -> { pos = (float) a.getAnimatedValue(); invalidate(); });
            anim.start();
        }
        if (fromUser && listener != null) listener.onChange(value);
    }

    @Override
    protected void onMeasure(int w, int h) {
        setMeasuredDimension(ui.dp(51) + ui.dp(4), ui.dp(31) + ui.dp(4));
    }

    @Override
    protected void onDraw(Canvas c) {
        float pad = ui.dp(2), w = ui.dp(51), h = ui.dp(31);
        float p = Math.max(0f, Math.min(1f, pos));
        track.setColor((int) argb.evaluate(p, ui.fillOff, ui.green));
        rect.set(pad, pad, pad + w, pad + h);
        c.drawRoundRect(rect, h / 2, h / 2, track);
        float r = ui.dp(13.5f), inset = ui.dp(2);
        float cx = pad + inset + r + pos * (w - 2 * inset - 2 * r);
        c.drawCircle(cx, pad + h / 2, r, knob);
    }
}
