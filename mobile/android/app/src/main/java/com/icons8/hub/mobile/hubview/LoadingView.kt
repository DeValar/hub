package com.icons8.hub.mobile.hubview

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import com.icons8.hub.mobile.R

/**
 * The window's own screen while the hub's page is not there yet (it covers the WebView, in the window's colours): the list's
 * skeleton — the page's own plates at the page's places (SkeletonView) — while it connects and loads, no words, no bar, no
 * spinner (the owner, 14.12: "why can't we show the skeleton at once?"); it fades out over the page once the page has drawn
 * the same skeleton, nothing moves. Why it stopped, with "Try again" and "Back to hubs", on the bare ground.
 */
class LoadingView(context: Context, name: String, private val dark: Boolean,
                  private val retry: () -> Unit, private val back: () -> Unit) : FrameLayout(context) {
    enum class Stage { CONNECTING, LOADING, STATE, FAILED, READY }

    var stage = Stage.CONNECTING
        private set
    /** The plates; the window keeps their top as its page's (HubWindow.stripFor). */
    val skeleton = SkeletonView(context, dark)
    private val ui = Handler(Looper.getMainLooper())
    private val body = LinearLayout(context)
    private val title = TextView(context)
    private val status = TextView(context)
    private val bar = ProgressBar(context, null, android.R.attr.progressBarStyleHorizontal)
    private val spinner = ProgressBar(context)   // connecting: the hub's answer has no measure yet
    private val actions = LinearLayout(context)
    private var expected = 0
    private var firstTime = false

    private val ink = if (dark) Color.rgb(0xEE, 0xEE, 0xF0) else Color.rgb(0x1C, 0x1C, 0x1E)
    private val muted = if (dark) Color.rgb(0xA0, 0xA0, 0xA8) else Color.rgb(0x6B, 0x6B, 0x73)
    private val accent = if (dark) Color.rgb(0x5E, 0x9B, 0xFF) else Color.rgb(0x1F, 0x6F, 0xEB)
    private val track = if (dark) Color.rgb(0x2C, 0x2C, 0x32) else Color.rgb(0xE6, 0xE6, 0xEA)

    init {
        setBackgroundColor(if (dark) Color.rgb(0x12, 0x12, 0x14) else Color.rgb(0xF1, 0xF1, 0xF3))   // the hub's ground (Clean's --c-shell)
        isClickable = true   // over the page when it failed: nothing reaches it
        addView(skeleton, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))
        body.orientation = LinearLayout.VERTICAL
        body.gravity = Gravity.CENTER_HORIZONTAL
        body.alpha = 0f
        val pad = dp(32)
        body.setPadding(pad, 0, pad, 0)
        title.text = name
        title.setTextColor(ink)
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22f)
        title.typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
        title.gravity = Gravity.CENTER
        title.maxLines = 2
        title.ellipsize = android.text.TextUtils.TruncateAt.END   // a long name ends with "…", the status stays below
        status.accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE   // TalkBack says each new status
        status.setTextColor(muted)
        status.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
        status.gravity = Gravity.CENTER
        status.setLineSpacing(0f, 1.15f)
        bar.max = 1000
        bar.progressDrawable = barDrawable()
        bar.isIndeterminate = false
        spinner.indeterminateTintList = android.content.res.ColorStateList.valueOf(accent)
        actions.orientation = LinearLayout.VERTICAL
        actions.gravity = Gravity.CENTER_HORIZONTAL
        actions.visibility = View.GONE
        actions.addView(button(R.string.loading_retry, primary = true) { retry() }, wide())
        actions.addView(button(R.string.loading_back, primary = false) { back() }, wide().apply { topMargin = dp(8) })
        body.addView(title, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
        body.addView(status, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply { topMargin = dp(8) })
        body.addView(spinner, LinearLayout.LayoutParams(dp(28), dp(28)).apply { topMargin = dp(20) })
        body.addView(bar, LinearLayout.LayoutParams(dp(220), dp(4)).apply { topMargin = dp(20) })
        body.addView(actions, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply { topMargin = dp(24) })
        addView(body, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT, Gravity.CENTER))
        // on the way only the skeleton (the owner, 14.12: the skeleton at once — no words, no bar, no spinner); it goes when the
        // page has drawn its first screen (drawn), a failure gets the words and buttons
        connecting()
    }

    /** The skeleton over the page (again after "Try again": the failure's words go). */
    private fun ground() {
        animate().cancel()
        going = false
        body.alpha = 0f
        skeleton.visibility = View.VISIBLE
        visibility = View.VISIBLE
        alpha = 1f
    }

    /** It is on the window and not on its way out: the window looks at the page often while it is (HubWindow.waitForState). */
    val covering get() = visibility == View.VISIBLE && !going

    /** On its way out (the fade runs): away() starts it once — a second start would cancel the first, and a cancelled
     *  animator never runs its end action, leaving the screen over the page, invisible and catching its taps. */
    private var going = false

    /** The screen goes, the page under it shows: the same plates at the same places, so a short fade (ease out; none when the
     *  system's animations are off — the animator's scale is 0), nothing jumps. Once: ground() and failed() stop it. */
    private fun away() {
        if (!covering) return
        going = true
        animate().alpha(0f).setDuration(FADE).setInterpolator(android.view.animation.DecelerateInterpolator()).withEndAction {
            going = false
            visibility = View.GONE
            alpha = 1f
        }.start()
    }

    /** The page has drawn its first screen (its header and the skeleton of the list): the ground goes, the watch goes on. */
    fun drawn() {
        if (stage == Stage.STATE) away()
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun wide() = LinearLayout.LayoutParams(dp(220), dp(48))

    private fun barDrawable(): android.graphics.drawable.Drawable {
        val r = dp(2).toFloat()
        val bg = GradientDrawable().apply { cornerRadius = r; setColor(track) }
        val fg = android.graphics.drawable.ClipDrawable(GradientDrawable().apply { cornerRadius = r; setColor(accent) },
            Gravity.START, android.graphics.drawable.ClipDrawable.HORIZONTAL)
        return android.graphics.drawable.LayerDrawable(arrayOf(bg, fg)).apply {
            setId(0, android.R.id.background)
            setId(1, android.R.id.progress)
        }
    }

    private fun button(text: Int, primary: Boolean, click: () -> Unit) = Button(context).apply {
        setText(text)
        isAllCaps = false
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
        stateListAnimator = null
        val shape = GradientDrawable().apply {
            cornerRadius = dp(12).toFloat()
            // the filled one keeps the light theme's blue in the dark too: white on it is 4.6:1, on the dark accent 2.8:1
            setColor(if (primary) FILL else Color.TRANSPARENT)
        }
        val mask = GradientDrawable().apply { cornerRadius = dp(12).toFloat(); setColor(Color.WHITE) }
        // the press and the keyboard's focus show on it, as on any button of the system
        background = android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(
            if (primary) Color.argb(0x40, 0xFF, 0xFF, 0xFF) else Color.argb(0x24, Color.red(accent), Color.green(accent),
                Color.blue(accent))), shape, mask)
        setTextColor(if (primary) Color.WHITE else accent)
        setOnClickListener { click() }
    }

    /** The hub's hello on its way (again after "Try again"). */
    fun connecting() {
        stage = Stage.CONNECTING
        bar.visibility = View.GONE
        spinner.visibility = View.GONE
        actions.visibility = View.GONE
        ground()
    }

    /** The page on its way (expected — the files of this hub's page last time: no bar to fill any more, kept for the callers). */
    fun loading(expected: Int) {
        stage = Stage.LOADING
        this.expected = if (expected > 0) expected else FIRST_GUESS
        firstTime = expected <= 0
        ground()
    }

    /** n files of the page have come: nothing is drawn by them. */
    fun progress(n: Int) {}

    /** The page's document is in, the hub's state on its way by the page's stream: the ground stays until drawn(). */
    fun waitingState() {
        stage = Stage.STATE
    }

    /** It stopped: the reason in words, "Try again", "Back to hubs"; shown at once (no delay for a failure). */
    fun failed(reason: String) {
        stage = Stage.FAILED
        status.setText(when (reason) {
            "offline" -> R.string.loading_err_offline
            "unreachable" -> R.string.loading_err_unreachable
            "state" -> R.string.loading_err_state
            else -> R.string.loading_err_channel
        })
        bar.visibility = View.GONE
        spinner.visibility = View.GONE
        actions.visibility = View.VISIBLE
        skeleton.visibility = View.GONE   // the words on the bare ground: plates under them would read as a list that is there
        animate().cancel()   // a failure during the fade out: the screen stays, not faded and snapped back
        going = false
        body.animate().cancel()
        body.alpha = 1f
        visibility = View.VISIBLE
        alpha = 1f
    }

    /** The page is there: the screen goes (faded when it was seen). */
    fun ready() {
        stage = Stage.READY
        away()
    }

    companion object {
        const val DELAY = 300L       // a page faster than this never shows the screen
        const val FADE = 180L
        const val FIRST_GUESS = 110  // the files of a hub's page, when this phone has never opened it
        val FILL = Color.rgb(0x1F, 0x6F, 0xEB)
    }
}
