package com.icons8.hub.mobile.hubview

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.animation.DecelerateInterpolator
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import com.icons8.hub.mobile.R

/**
 * The window's own screen while the hub's page is not there yet (it covers the WebView, in the window's colours): the list's
 * skeleton — the page's own plates at the page's places (SkeletonView) — so the app goes from its launch screen to the page
 * with one picture; it fades out over the page once the page has drawn the same skeleton, nothing moves. A wait longer than
 * LATE gets the hub's name and what it waits for ("Connecting…", "Loading the hub…"), coming in quietly over the plates: a
 * slow hub is told from a hung one, and which hub it is. Why it stopped, with "Try again" and "Back to hubs", on the bare
 * ground. For a screen reader it is one element the whole wait: the hub's name and "Loading the hub…".
 */
class LoadingView(context: Context, private val name: String, private val dark: Boolean,
                  private val retry: () -> Unit, private val back: () -> Unit) : FrameLayout(context) {
    enum class Stage { CONNECTING, LOADING, STATE, FAILED, READY }

    var stage = Stage.CONNECTING
        private set
    /** The plates; the window keeps their top as its page's (HubWindow.stripFor). */
    val skeleton = SkeletonView(context, dark)
    private val body = LinearLayout(context)
    private val title = TextView(context)
    private val status = TextView(context)
    private val actions = LinearLayout(context)
    private val late = Runnable { words() }
    /** A wait is counted (since the open, "Try again" or the screen's return): its words are on their way or there. */
    private var waiting = false
    /** The count was set before the screen was on a window: its timer starts when it is attached (a view's run queue). */
    private var countOnAttach = false
    /** This screen in the system's log: its window's lines carry it, so the device test reads one window's lines, not
     *  another's (an id of the object, nothing of the hub). Set before init, which may count a wait already. */
    val mark: String = Integer.toHexString(System.identityHashCode(this))
    /** On its way out (the fade runs): away() starts it once — a second start would cancel the first, and a cancelled
     *  animator never runs its end action, leaving the screen over the page, invisible and catching its taps. */
    private var going = false

    private val ink = if (dark) Color.rgb(0xEE, 0xEE, 0xF0) else Color.rgb(0x1C, 0x1C, 0x1E)
    private val muted = if (dark) Color.rgb(0xA0, 0xA0, 0xA8) else Color.rgb(0x6B, 0x6B, 0x73)
    private val accent = if (dark) Color.rgb(0x5E, 0x9B, 0xFF) else Color.rgb(0x1F, 0x6F, 0xEB)

    /** Its ground: the skeleton's (shell/skeleton.json, the page's own). The window's system bars take it while it shows
     *  (onCover): no white or grey bands above and below the plates. */
    val ground = skeleton.ground ?: if (dark) Color.rgb(0x12, 0x12, 0x14) else Color.rgb(0xF1, 0xF1, 0xF3)
    /** Its plates are up in the window: it and they are set visible, whether the window is on the screen yet or not (a
     *  view's isShown is false for a window not on the screen too, and would move them where it should not). */
    val platesUp get() = visibility == View.VISIBLE && skeleton.visibility == View.VISIBLE
    /** It covers the window (true) or has gone (false). */
    var onCover: ((Boolean) -> Unit)? = null

    init {
        setBackgroundColor(ground)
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
        status.accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE   // TalkBack says why it stopped
        status.setTextColor(muted)
        status.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
        status.gravity = Gravity.CENTER
        status.setLineSpacing(0f, 1.15f)
        actions.orientation = LinearLayout.VERTICAL
        actions.gravity = Gravity.CENTER_HORIZONTAL
        actions.visibility = View.GONE
        actions.addView(button(R.string.loading_retry, primary = true) { retry() }, wide())
        actions.addView(button(R.string.loading_back, primary = false) { back() }, wide().apply { topMargin = dp(8) })
        body.addView(title, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
        body.addView(status, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply { topMargin = dp(8) })
        body.addView(actions, LinearLayout.LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply { topMargin = dp(24) })
        addView(body, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT, Gravity.CENTER))
        connecting()
    }

    /** Over the page while it shows: nothing reaches the page under it (its buttons take theirs first). Taken here, not by
     *  isClickable: TalkBack would offer "double-tap to activate" on a screen that does nothing. */
    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(event: MotionEvent): Boolean = true

    /** The skeleton over the page. A wait under way goes on (its words, once they came, stay and follow the stage); a new one —
     *  at the open, after a failure ("Try again"), after the screen went — counts its LATE again. */
    private fun ground() {
        animate().cancel()
        going = false
        skeleton.visibility = View.VISIBLE
        visibility = View.VISIBLE
        alpha = 1f
        onCover?.invoke(true)
        actions.visibility = View.GONE
        status.setText(if (stage == Stage.CONNECTING) R.string.loading_connecting else R.string.loading_page)
        // one element for a screen reader, the whole wait: the hub's name and that it loads
        contentDescription = context.getString(R.string.loading_page).let { "$name, $it" }
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
        body.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
        if (waiting) return
        waiting = true
        body.animate().cancel()
        body.alpha = 0f
        postDelayed(late, LATE)
        if (isAttachedToWindow) counts() else countOnAttach = true
    }

    /** A view not on a window keeps what it posts and posts it with its whole delay at the attach: the count starts then. */
    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        if (countOnAttach) counts()
    }

    /** The count's start in the system's log: its words come LATE after it (the device test places its screen grabs by it). */
    private fun counts() {
        countOnAttach = false
        Log.i(HubWindow.TAG, "a wait starts (screen $mark), its words in $LATE ms")
    }

    /** The wait's count ends (the screen goes, or it failed): the next one counts anew. */
    private fun waited() {
        waiting = false
        countOnAttach = false
        removeCallbacks(late)
    }

    /** The long wait: the hub's name and what it waits for come in over the plates (ease out; at once when the system's
     *  animations are off — the animator's scale is 0). */
    private fun words() {
        if (!covering || stage == Stage.FAILED || stage == Stage.READY) return
        body.animate().alpha(1f).setDuration(WORDS_FADE).setInterpolator(DecelerateInterpolator()).start()
    }

    /** It is on the window and not on its way out: the window looks at the page often while it is (HubWindow.waitForState). */
    val covering get() = visibility == View.VISIBLE && !going

    /** The screen goes, the page under it shows: the same plates at the same places, so a short fade (ease out; none when the
     *  system's animations are off), nothing jumps. Once: ground() and failed() stop it. */
    private fun away() {
        if (!covering) return
        going = true
        waited()
        animate().alpha(0f).setDuration(FADE).setInterpolator(DecelerateInterpolator()).withEndAction {
            going = false
            visibility = View.GONE
            alpha = 1f
            onCover?.invoke(false)
        }.start()
    }

    /** The page has drawn its first screen (its header and the skeleton of the list): the ground goes, the watch goes on. */
    fun drawn() {
        if (stage == Stage.STATE) away()
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun wide() = LinearLayout.LayoutParams(dp(220), dp(48))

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
        ground()
    }

    /** The page on its way. */
    fun loading() {
        stage = Stage.LOADING
        ground()
    }

    /** The page's document is in, the hub's state on its way by the page's stream: the ground stays until drawn(). */
    fun waitingState() {
        stage = Stage.STATE
    }

    /** It stopped: the reason in words, "Try again", "Back to hubs"; shown at once (no delay for a failure). */
    fun failed(reason: String) {
        stage = Stage.FAILED
        waited()
        status.setText(when (reason) {
            "offline" -> R.string.loading_err_offline
            "unreachable" -> R.string.loading_err_unreachable
            "state" -> R.string.loading_err_state
            else -> R.string.loading_err_channel
        })
        actions.visibility = View.VISIBLE
        skeleton.visibility = View.GONE   // the words on the bare ground: plates under them would read as a list that is there
        animate().cancel()   // a failure during the fade out: the screen stays, not faded and snapped back
        going = false
        body.animate().cancel()
        body.alpha = 1f
        // the name, why and the buttons, each its own element for a screen reader
        contentDescription = null
        importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
        body.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_YES
        visibility = View.VISIBLE
        alpha = 1f
        onCover?.invoke(true)
    }

    /** The page is there: the screen goes (faded when it was seen). */
    fun ready() {
        stage = Stage.READY
        away()
    }

    companion object {
        const val FADE = 180L
        const val LATE = 3000L        // ms of a wait before the hub's name and what it waits for come in
        const val WORDS_FADE = 300L   // their fade in: quiet, they come over plates already there
        val FILL = Color.rgb(0x1F, 0x6F, 0xEB)
    }
}
