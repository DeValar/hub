package com.icons8.hub.mobile

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.animation.ArgbEvaluator
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.drawable.ColorDrawable
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.view.ViewTreeObserver
import android.view.animation.DecelerateInterpolator
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.getcapacitor.BridgeActivity
import com.icons8.hub.mobile.channel.PairPlugin
import com.icons8.hub.mobile.hubview.HubViewPlugin
import com.icons8.hub.mobile.hubview.HubWindow
import com.icons8.hub.mobile.hubview.LoadingView
import com.icons8.hub.mobile.hubview.SkeletonView

class MainActivity : BridgeActivity() {
    private var filesDone: ((Array<Uri>?) -> Unit)? = null
    private var permissionDone: ((Boolean) -> Unit)? = null

    // registered before the activity starts, as the result API requires; the hub's window borrows them
    private val files = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        val done = filesDone
        filesDone = null
        val data = r.data
        val uris = when {
            r.resultCode != Activity.RESULT_OK || data == null -> null
            data.clipData != null -> Array(data.clipData!!.itemCount) { data.clipData!!.getItemAt(it).uri }
            data.data != null -> arrayOf(data.data!!)
            else -> null
        }
        done?.invoke(uris)
    }
    private val permission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        val done = permissionDone
        permissionDone = null
        done?.invoke(ok)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        // opened again from the recent apps, the activity gets the intent it was first opened with — a pairing link of an
        // hour ago must not come back over the screen: such an intent loses its link
        if (savedInstanceState == null && (intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) {
            intent = Intent(intent).setData(null)
        }
        registerPlugin(HubViewPlugin::class.java)
        registerPlugin(PairPlugin::class.java)
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        paintBackground()
        if (savedInstanceState == null) cover()
        // Capacitor's SystemBars paints the window's own ground with the theme's windowBackground (#FAFAFA, #303030 at
        // night) on the main thread's queue, after onCreate; while it pads the window by the system's bars (its "native"
        // insets, until the shell's page reports viewport-fit=cover) that ground is what the bars' places show: painted
        // again after it, on the same queue
        bridge?.executeOnMainThread { paintBackground() }
    }

    private var cover: SkeletonView? = null

    /** The list's skeleton from the activity's first frame (after the system's splash, which can hold only the icon on the
     *  hub's ground): over the shell while it starts and decides. The last hub opening by itself comes in its window with the
     *  same plates (onScreen: this one goes at once); the shell's own screen takes it away (HubView.launched); a shell that
     *  never says so has it fade after a while — never a skeleton for ever. Not when the activity is made again (a day/night
     *  switch keeps it, a recreation after the system took the process has the shell's state to show). */
    private fun cover() {
        val c = SkeletonView(this, night())
        // it takes the touches: the shell's list under it is not seen, a tap on the plates must not open a hub or the scanner
        c.isClickable = true
        findViewById<ViewGroup>(android.R.id.content).addView(c, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.MATCH_PARENT))
        // the page of the hub lives inside the system's bars (HubWindow pads its window by them): the plates too. Taken in
        // every frame from the cover's own place in the window against the window's bars, not from the insets handed down
        // to it: Capacitor's SystemBars pads the window by the bars until the shell's page reports viewport-fit=cover, then
        // hands the bars down instead — and the frame of that switch was drawn before it was laid out: a contentTop from the
        // new insets drew the plates at the old place plus the bar, one frame a status bar lower. The shell tells SystemBars
        // its viewport-fit from the start (capacitor.config.json, initialViewportFitValueHint), so on a WebView that hands
        // the bars down there is no switch; on an older one the window stays padded. Either way the cover stands right
        val eachFrame = ViewTreeObserver.OnPreDrawListener { placePlates(c); true }
        c.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) = v.viewTreeObserver.addOnPreDrawListener(eachFrame)
            override fun onViewDetachedFromWindow(v: View) = v.viewTreeObserver.removeOnPreDrawListener(eachFrame)
        })
        cover = c
        paintBackground()   // the window's own ground is the cover's while it shows: the system's bars show no other colour
        c.postDelayed({ uncover(true) }, COVER_LIMIT)
    }

    private val at = IntArray(2)

    /** The cover's plates under the window's own bars (its root insets), from where the cover stands in this frame. */
    private fun placePlates(c: SkeletonView) {
        val bars = ViewCompat.getRootWindowInsets(c)
            ?.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()) ?: return
        c.getLocationInWindow(at)
        c.contentTop = SkeletonView.under(bars.top, at[1])
        c.bottomInset = SkeletonView.under(bars.bottom, c.rootView.height - at[1] - c.height)
    }

    /** The launch's skeleton goes: at once under a hub's window, by a short fade over the shell's own screen. */
    fun uncover(fade: Boolean) {
        val c = cover ?: return
        cover = null
        val gone = { fading = null; (c.parent as? ViewGroup)?.removeView(c); paintBackground() }
        if (!fade) { gone(); return }
        // over the shell's own screen the window's ground goes from the cover's to the shell's with the fade, the bars too:
        // not at its end at once. Both colours are taken in each frame: a day/night switch during the fade
        // (onConfigurationChanged) gives the rest of it the new ones
        fading = c
        c.animate().alpha(0f).setDuration(LoadingView.FADE).setInterpolator(DecelerateInterpolator())
            .setUpdateListener { a ->
                c.ground?.let { windowGround.color = BLEND.evaluate(a.animatedFraction, it, getColor(R.color.hub_launch_background)) as Int }
            }
            // however the running fade ends, a cancel too (nothing cancels it today; an end action would not run then): the
            // cover goes and the fading one is let go
            .setListener(object : AnimatorListenerAdapter() {
                override fun onAnimationEnd(animation: Animator) = gone()
            }).start()
    }

    /** The launch's cover on its way out (uncover's fade): it follows a day/night switch as the cover does. */
    private var fading: SkeletonView? = null

    companion object {
        const val COVER_LIMIT = 8000L
        private val BLEND = ArgbEvaluator()
    }

    // the manifest keeps the activity through a day/night switch (uiMode), so the colour is taken again then (after the
    // bridge's SystemBars, which paints the theme's ground in super's call)
    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        (cover ?: fading)?.dark = night()   // the launch's cover shown through the switch (or fading) takes the new ground and plates
        paintBackground()
    }

    private fun night() = (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES

    /** The window's own ground: one drawable, its colour changed (also frame by frame in the cover's fade). */
    private val windowGround = ColorDrawable()

    /** the shell's own background (the splash's colour, white or dark at night): no white flash between the splash and the
     *  shell. While the launch's cover shows, the window's own ground is the cover's (the hub's ground): the status bar's and
     *  the gesture bar's places show it whatever lays the content out inside them, as the hub's window shows its own */
    private fun paintBackground() {
        val background = getColor(R.color.hub_launch_background)
        windowGround.color = cover?.ground ?: background
        window.setBackgroundDrawable(windowGround)
        bridge?.webView?.setBackgroundColor(background)
    }

    // the system is short of memory while the app is in front: the hubs' hidden windows go (the one shown stays)
    @Suppress("DEPRECATION")
    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level == TRIM_MEMORY_RUNNING_LOW || level == TRIM_MEMORY_RUNNING_CRITICAL || level >= TRIM_MEMORY_COMPLETE) {
            (bridge?.getPlugin("HubView")?.instance as? HubViewPlugin)?.trimHidden()
        }
    }

    fun windowHost(closed: (String, String) -> Unit, retry: (String) -> Unit = {}, gone: (String) -> Unit = {}) =
        object : HubWindow.Host {
        override fun retry(id: String) = retry(id)

        override fun gone(id: String) = gone(id)

        override fun onScreen() = uncover(false)

        override fun chooseFiles(intent: Intent, done: (Array<Uri>?) -> Unit) {
            filesDone?.invoke(null)   // a chooser still open is answered "nothing" first: the page's callback must fire once
            filesDone = done
            files.launch(intent)
        }

        override fun askPermission(permission: String, done: (Boolean) -> Unit) = this@MainActivity.askPermission(permission, done)

        override fun closed(id: String, why: String) = closed(id, why)
        }

    /** a runtime permission: the system's question once, `done` with the answer (granted already — at once) */
    fun askPermission(permission: String, done: (Boolean) -> Unit) {
        if (checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) {
            done(true)
            return
        }
        permissionDone?.invoke(false)
        permissionDone = done
        this.permission.launch(permission)
    }
}
