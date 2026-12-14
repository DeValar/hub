package com.icons8.hub.mobile.hubview

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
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
 * colours (the owner, 14.12: the app opens on the skeleton, never an empty window). Nothing is drawn anew here — the plates
 * are the shell's skeleton.json (in the app with the shell, assets `public/`), which mobile/tools/skeleton.py measures from
 * the page's own skeleton and tests/test_web_e2e.py checks against it. Only the plates: the head of the list (the hub's
 * name, the chips, ☰) is the page's own type and comes with the page, in place. The plates stand still. The same view as the
 * iOS SkeletonView.
 */
class SkeletonView(context: Context, private val dark: Boolean) : View(context) {
    class Plate(val x: Float?, val end: Float?, val y: Float, val w: Float, val h: Float, val r: Float)
    class Spec(val plates: List<Plate>, val listTop: Float, val fadeIn: Float, val fadeOut: Float,
               val groundLight: Int, val groundDark: Int, val plateLight: Int, val plateDark: Int)

    /** Where the page's viewport begins in this view (under the status bar and the window's strip), px: the plates' 0. */
    var contentTop = 0
        set(v) { if (field != v) { field = v; invalidate() } }
    /** Where it ends, from this view's bottom (the gesture bar the page lives above), px. */
    var bottomInset = 0
        set(v) { if (field != v) { field = v; invalidate() } }

    private val spec = load(context)
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val fade = Paint().apply { xfermode = PorterDuffXfermode(PorterDuff.Mode.DST_IN) }
    private val box = RectF()

    init {
        isClickable = false
        // plates say nothing to TalkBack; a debug build names the view for the e2e (uiautomator sees where it stands)
        if ((context.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0) {
            contentDescription = "hub-skeleton"
        } else {
            importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
        }
        spec?.let { setBackgroundColor(if (dark) it.groundDark else it.groundLight) }
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val s = spec ?: return
        val d = resources.displayMetrics.density
        fill.color = if (dark) s.plateDark else s.plateLight
        val listTop = contentTop + s.listTop * d
        val listBottom = (height - bottomInset).toFloat()
        // the limits' plate in the chips' row: above the list, no fade
        for (p in s.plates) if (p.y < s.listTop) plate(canvas, p, d)
        if (listBottom <= listTop) return
        // the rows and the groups' headings, faded at both ends as the page's list is (its mask): drawn in a layer, then cut
        val layer = canvas.saveLayer(0f, listTop, width.toFloat(), listBottom, null)
        for (p in s.plates) if (p.y >= s.listTop) plate(canvas, p, d)
        val h = listBottom - listTop
        fade.shader = LinearGradient(0f, listTop, 0f, listBottom, intArrayOf(0, Color.BLACK, Color.BLACK, 0),
            floatArrayOf(0f, (s.fadeIn * d / h).coerceIn(0f, 1f), ((h - s.fadeOut * d) / h).coerceIn(0f, 1f), 1f), Shader.TileMode.CLAMP)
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
            }.filter { it.x != null || it.end != null }, list.optDouble("top", 0.0).toFloat(), list.optDouble("fadeIn", 0.0).toFloat(),
                list.optDouble("fadeOut", 0.0).toFloat(), color(g.getJSONArray("light")), color(g.getJSONArray("dark")),
                color(c.getJSONArray("light")), color(c.getJSONArray("dark")))
        } catch (_: Exception) {
            null
        }

        /** [r, g, b, a] — 0…255 and an alpha 0…1, as the page's CSS has it. */
        fun color(a: JSONArray): Int = (Math.round(a.getDouble(3) * 255).toInt() shl 24) or (a.getInt(0) shl 16) or
            (a.getInt(1) shl 8) or a.getInt(2)   // Color.argb, without the framework (the JVM tests)
    }
}
