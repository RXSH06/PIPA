package com.rxsh.animations;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;

/** iOS Settings-style icon tile: colored rounded square with a simple white glyph. */
final class IconDrawable extends Drawable {

    enum Kind {
        ANIMATIONS(0xFF0A84FF, 0xFF0060DF),
        ISLAND(0xFF5E5CE6, 0xFF3F3DB8),
        STATUS_BAR(0xFF30D158, 0xFF1FAE45),
        HOME(0xFFBF5AF2, 0xFF9439C9),
        ASSISTANT(0xFFFF9F0A, 0xFFE07B00),
        EFFECTS(0xFFFF453A, 0xFFD62D24),
        ABOUT(0xFF98989D, 0xFF6E6E73);

        final int top, bottom;
        Kind(int top, int bottom) { this.top = top; this.bottom = bottom; }
    }

    private final Kind kind;
    private final float radius;
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint white = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF r = new RectF();
    private final Path path = new Path();

    IconDrawable(Kind kind, float radiusPx) {
        this.kind = kind;
        this.radius = radiusPx;
        white.setColor(Color.WHITE);
        stroke.setColor(Color.WHITE);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeJoin(Paint.Join.ROUND);
    }

    @Override
    public void draw(Canvas c) {
        Rect b = getBounds();
        float w = b.width(), h = b.height(), x0 = b.left, y0 = b.top;
        fill.setShader(new LinearGradient(0, y0, 0, y0 + h, kind.top, kind.bottom, Shader.TileMode.CLAMP));
        r.set(b);
        c.drawRoundRect(r, radius, radius, fill);
        stroke.setStrokeWidth(w * 0.085f);
        switch (kind) {
            case ANIMATIONS: {   // ball with speed lines
                c.drawCircle(x0 + w * 0.63f, y0 + h * 0.5f, w * 0.17f, white);
                for (float y : new float[]{0.36f, 0.5f, 0.64f})
                    c.drawLine(x0 + w * (y == 0.5f ? 0.17f : 0.24f), y0 + h * y, x0 + w * 0.38f, y0 + h * y, stroke);
                break;
            }
            case ISLAND: {       // floating pill with a small dot
                r.set(x0 + w * 0.2f, y0 + h * 0.39f, x0 + w * 0.8f, y0 + h * 0.61f);
                c.drawRoundRect(r, h * 0.11f, h * 0.11f, white);
                Paint dot = new Paint(Paint.ANTI_ALIAS_FLAG);
                dot.setColor(kind.bottom);
                c.drawCircle(x0 + w * 0.69f, y0 + h * 0.5f, w * 0.05f, dot);
                break;
            }
            case STATUS_BAR: {   // signal bars
                float[] hs = {0.16f, 0.27f, 0.38f};
                for (int i = 0; i < 3; i++) {
                    float left = x0 + w * (0.24f + i * 0.19f);
                    r.set(left, y0 + h * (0.7f - hs[i]), left + w * 0.13f, y0 + h * 0.7f);
                    c.drawRoundRect(r, w * 0.03f, w * 0.03f, white);
                }
                break;
            }
            case HOME: {         // 2x2 app grid
                float s = w * 0.2f, g = w * 0.08f, sx = x0 + (w - 2 * s - g) / 2, sy = y0 + (h - 2 * s - g) / 2;
                for (int i = 0; i < 2; i++) for (int j = 0; j < 2; j++) {
                    r.set(sx + i * (s + g), sy + j * (s + g), sx + i * (s + g) + s, sy + j * (s + g) + s);
                    c.drawRoundRect(r, s * 0.28f, s * 0.28f, white);
                }
                break;
            }
            case ASSISTANT: {    // four-point sparkle
                float cx = x0 + w * 0.5f, cy = y0 + h * 0.5f, R = w * 0.3f, k = w * 0.07f;
                path.reset();
                path.moveTo(cx, cy - R);
                path.quadTo(cx + k, cy - k, cx + R, cy);
                path.quadTo(cx + k, cy + k, cx, cy + R);
                path.quadTo(cx - k, cy + k, cx - R, cy);
                path.quadTo(cx - k, cy - k, cx, cy - R);
                c.drawPath(path, white);
                break;
            }
            case EFFECTS: {      // lightning bolt
                path.reset();
                path.moveTo(x0 + w * 0.56f, y0 + h * 0.16f);
                path.lineTo(x0 + w * 0.28f, y0 + h * 0.55f);
                path.lineTo(x0 + w * 0.48f, y0 + h * 0.55f);
                path.lineTo(x0 + w * 0.42f, y0 + h * 0.84f);
                path.lineTo(x0 + w * 0.72f, y0 + h * 0.43f);
                path.lineTo(x0 + w * 0.52f, y0 + h * 0.43f);
                path.close();
                c.drawPath(path, white);
                break;
            }
            case ABOUT: {        // "i"
                c.drawCircle(x0 + w * 0.5f, y0 + h * 0.3f, w * 0.065f, white);
                c.drawLine(x0 + w * 0.5f, y0 + h * 0.46f, x0 + w * 0.5f, y0 + h * 0.74f, stroke);
                break;
            }
        }
    }

    @Override public void setAlpha(int a) { }
    @Override public void setColorFilter(ColorFilter cf) { }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
