package com.icons8.hub.mobile.hubview

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RectF
import android.graphics.Shader
import android.view.View
import org.json.JSONArray
import org.json.JSONObject

/**
 * The list's skeleton as the hub's page draws it before its first snapshot: the same plates, at the same places, in the same
 * colours: the app opens on the screen that is coming, never an empty window that reads as a hang. Nothing is drawn anew here — the plates
 * are the shell's skeleton.json (in the app with the shell, assets `public/`), which mobile/tools/skeleton.py measures from
 * the page's own skeleton and tests/test_web_e2e.py checks against it. Only the plates: the head of the list (the hub's
 * name, the chips, ☰) is the page's own type and comes with the page, in place. The page's band of light sweeps the list here
 * too, the same band (its colour, width, sweep and curve are the file's, measured from the page) on the same phase — the wall
 * clock's, as the page runs its own — so when the page's skeleton takes the place of this one the band goes on where it was;
 * none when the system's animations are off (the page's reduced motion follows the same switch). The same view as the iOS
 * SkeletonView.
 */
class SkeletonView(context: Context, dark: Boolean) : View(context) {
    class Plate(val x: Float?, val end: Float?, val y: Float, val w: Float, val h: Float, val r: Float)
    /** The band of light: `width` a part of the list's, sweeping from `from` to `to` band widths in `ms`, linear, endless. */
    class Shine(val light: Int, val dark: Int, val width: Float, val from: Float, val to: Float, val ms: Long)
    class Spec(val plates: List<Plate>, val listTop: Float, val listStart: Float, val listEnd: Float, val fadeIn: Float,
               val fadeOut: Float, val groundLight: Int, val groundDark: Int, val plateLight: Int, val plateDark: Int,
               val shine: Shine?)

    /** Where the page's viewport begins in this view (under the status bar and the window's strip), px: the plates' 0. */
    var contentTop = 0
        set(v) { if (field != v) { field = v; invalidate() } }
    /** Where it ends, from this view's bottom (the gesture bar the page lives above), px. */
    var bottomInset = 0
        set(v) { if (field != v) { field = v; invalidate() } }

    private val spec = load(context)
    /** The ground the plates lie on (the page's own, from the file); null — no file. */
    val ground: Int? get() = spec?.let { if (dark) it.groundDark else it.groundLight }
    /** The night's colours or the day's: a day/night switch while the view shows (the activity is kept through it) takes
     *  the new ones. */
    var dark = dark
        set(v) {
            if (field == v) return
            field = v
            ground?.let { setBackgroundColor(it) }
            invalidate()
        }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val fade = Paint().apply { xfermode = PorterDuffXfermode(PorterDuff.Mode.DST_IN) }
    private val light = Paint()
    private val box = RectF()
    private val bandAt = Matrix()
    private var bandWidth = -1f
    private var bandColor = 0
    private var fadeTop = Float.NaN
    private var fadeBottom = Float.NaN

    init {
        isClickable = false
        // plates say nothing to TalkBack; a debug build names the view for the e2e (uiautomator sees where it stands)
        if ((context.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0) {
            contentDescription = "hub-skeleton"
        } else {
            importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
        }
        ground?.let { setBackgroundColor(it) }
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val s = spec ?: return
        val d = resources.displayMetrics.density
        // a right-to-left language: the page mirrors its plates and its band (inline start, sk-shine-rtl) — so does this,
        // all of it across the middle
        val turn = canvas.save()
        if (resources.configuration.layoutDirection == LAYOUT_DIRECTION_RTL) canvas.scale(-1f, 1f, width / 2f, 0f)
        drawSkeleton(canvas, s, d)
        canvas.restoreToCount(turn)
    }

    private fun drawSkeleton(canvas: Canvas, s: Spec, d: Float) {
        fill.color = if (dark) s.plateDark else s.plateLight
        val listTop = contentTop + s.listTop * d
        val listBottom = (height - bottomInset).toFloat()
        // the limits' plate in the chips' row: above the list, no fade
        for (p in s.plates) if (p.y < s.listTop) plate(canvas, p, d)
        if (listBottom <= listTop) return
        // the rows and the groups' headings, faded at both ends as the page's list is (its mask): drawn in a layer, then cut
        val layer = canvas.saveLayer(0f, listTop, width.toFloat(), listBottom, null)
        for (p in s.plates) if (p.y >= s.listTop) plate(canvas, p, d)
        val sh = s.shine
        if (sh != null && ValueAnimator.areAnimatorsEnabled()) {
            // the band over the plates, inside the list's box across, where the wall clock's phase puts it; drawn again next frame
            val start = s.listStart * d
            val across = (width - start - s.listEnd * d).coerceAtLeast(0f)
            val w = across * sh.width
            val x = start + w * (sh.from + (sh.to - sh.from) * phase(System.currentTimeMillis(), sh.ms).toFloat())
            val c = if (dark) sh.dark else sh.light
            // the gradient is made once for its width and colour, then only moved: not two new objects a frame for the wait
            if (bandWidth != w || bandColor != c) {
                light.shader = LinearGradient(0f, 0f, w, 0f, intArrayOf(c and 0x00FFFFFF, c, c and 0x00FFFFFF), null, Shader.TileMode.CLAMP)
                bandWidth = w
                bandColor = c
            }
            bandAt.setTranslate(x, 0f)
            light.shader.setLocalMatrix(bandAt)
            canvas.save()
            canvas.clipRect(start, listTop, start + across, listBottom)
            canvas.drawRect(x, listTop, x + w, listBottom, light)
            canvas.restore()
            postInvalidateOnAnimation()
        }
        if (fadeTop != listTop || fadeBottom != listBottom) {   // the list's fade: made again only when the list moves
            val h = listBottom - listTop
            fade.shader = LinearGradient(0f, listTop, 0f, listBottom, intArrayOf(0, Color.BLACK, Color.BLACK, 0),
                floatArrayOf(0f, (s.fadeIn * d / h).coerceIn(0f, 1f), ((h - s.fadeOut * d) / h).coerceIn(0f, 1f), 1f), Shader.TileMode.CLAMP)
            fadeTop = listTop
            fadeBottom = listBottom
        }
        canvas.drawRect(0f, listTop, width.toFloat(), listBottom, fade)
        canvas.restoreToCount(layer)
    }

    private fun plate(canvas: Canvas, p: Plate, d: Float) {
        val x = p.x?.let { it * d } ?: (width - ((p.end ?: 0f) + p.w) * d)
        box.set(x, contentTop + p.y * d, x + p.w * d, contentTop + (p.y + p.h) * d)
        canvas.drawRoundRect(box, p.r * d, p.r * d, fill)
    }

    companion object {
        private var kept: Spec? = null

        /** The file of this build (null — not there or not readable: no plates, the ground alone). */
        fun load(context: Context): Spec? = kept ?: try {
            context.assets.open("public/skeleton.json").use { parse(String(it.readBytes(), Charsets.UTF_8)) }
        } catch (_: Exception) {
            null
        }.also { kept = it }

        fun parse(text: String): Spec? = try {
            val o = JSONObject(text)
            val list = o.getJSONObject("list")
            val g = o.getJSONObject("ground")
            val c = o.getJSONObject("plate")
            val a = o.getJSONArray("plates")
            Spec((0 until a.length()).map { i ->
                val p = a.getJSONObject(i)
                Plate(if (p.has("x")) p.getDouble("x").toFloat() else null, if (p.has("end")) p.getDouble("end").toFloat() else null,
                    p.getDouble("y").toFloat(), p.getDouble("w").toFloat(), p.getDouble("h").toFloat(), p.optDouble("r", 0.0).toFloat())
            }.filter { it.x != null || it.end != null }, list.optDouble("top", 0.0).toFloat(), list.optDouble("start", 0.0).toFloat(),
                list.optDouble("end", 0.0).toFloat(), list.optDouble("fadeIn", 0.0).toFloat(),
                list.optDouble("fadeOut", 0.0).toFloat(), color(g.getJSONArray("light")), color(g.getJSONArray("dark")),
                color(c.getJSONArray("light")), color(c.getJSONArray("dark")), shine(o.optJSONObject("shine")))
        } catch (_: Exception) {
            null
        }

        /** The file's band, or null (none in the file, or one this view cannot run: only a linear sweep is drawn, as the page has it). */
        fun shine(o: JSONObject?): Shine? = try {
            if (o == null || o.optString("easing") != "linear") null else {
                val w = o.getDouble("width").toFloat()
                val ms = o.getDouble("ms").toLong()
                if (w <= 0f || ms <= 0L) null else Shine(color(o.getJSONArray("light")), color(o.getJSONArray("dark")), w,
                    o.getDouble("from").toFloat(), o.getDouble("to").toFloat(), ms)
            }
        } catch (_: Exception) {
            null
        }

        /** Where the band is at a moment, 0..<1 of its sweep: the wall clock's phase (Unix ms % one sweep), the page's own
         *  (js/skeleton.js alignListBand) — two skeletons on one phone show one band. */
        fun phase(nowMs: Long, sweepMs: Long): Double = Math.floorMod(nowMs, sweepMs).toDouble() / sweepMs

        /** How far a system bar (`bar`: its inset from an edge of the window) reaches into a view whose own edge stands
         *  `edge` from the same edge of the window, px: what the view must leave free (none when its parent already did). */
        fun under(bar: Int, edge: Int): Int = (bar - edge).coerceAtLeast(0)

        /** [r, g, b, a] — 0…255 and an alpha 0…1, as the page's CSS has it. */
        fun color(a: JSONArray): Int = (Math.round(a.getDouble(3) * 255).toInt() shl 24) or (a.getInt(0) shl 16) or
            (a.getInt(1) shl 8) or a.getInt(2)   // Color.argb, without the framework (the JVM tests)
    }
}
