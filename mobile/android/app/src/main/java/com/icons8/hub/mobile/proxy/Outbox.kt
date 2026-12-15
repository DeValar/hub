package com.icons8.hub.mobile.proxy

import java.util.Base64
import org.json.JSONObject

/**
 * The owner's words on their way to the hub, kept on the phone until the hub answers (spec d3626933 §2.4): a message
 * (POST /api/send) or a card's answer (POST /api/answer) whose X-Hub-Client-Id is the client_id of its body — the core
 * takes a repeat of the same client_id as the same one, so sending it again is safe. Written before it goes; what the
 * hub answers decides its state by the status alone (the body is the page's to read):
 *
 *   waiting   no answer, 5xx, 408, 429 — sent again by the proxy when the hub is back, for RETRY_MS from its first try
 *   answered  any 2xx — the hub has it (accepted or queued: the page reads which from the answer and drops the entry)
 *   refused   4xx but 401, 408, 429 — the page shows why with the words
 *   paused    401 — the page's sign-in is gone: nothing goes until the page asks again (again())
 *   stale     waiting past RETRY_MS — not sent again by itself: the hub may have handed the words on by now (a session
 *             gone), or forgotten the client_id; the person decides
 *
 * Kept sealed in the hub's DataStore (its own folder), one value an entry, in the order they were written.
 */
class Outbox(private val store: DataStore, private val now: () -> Long = System::currentTimeMillis) {
    class Entry(val id: String, val at: Long, val target: String, val type: String, val body: ByteArray,
                val state: String, val status: Int, val answer: ByteArray)

    private val lock = Any()

    /** A request the outbox takes: written now (waiting), or null when it is not one (it goes as any request). */
    fun admit(method: String, target: String, headers: List<Pair<String, String>>, body: ByteArray?): Entry? {
        if (method != "POST" || target.substringBefore('?') !in TARGETS || body == null) return null
        val cid = headers.firstOrNull { it.first.equals(HEADER, true) }?.second ?: return null
        if (!CLIENT_ID.matches(cid) || !contains(body, "\"client_id\":\"$cid\"".toByteArray())) return null
        val type = headers.firstOrNull { it.first.equals("Content-Type", true) }?.second ?: "application/json"
        synchronized(lock) {
            val id = name(cid)
            store.get(listOf(id)).let { if (it.isNotEmpty()) return read(id, it.getValue(id)) }   // the same send again
            val e = Entry(id, now(), target, type, body, WAITING, 0, ByteArray(0))
            return if (write(e)) e else null   // not on the disk (full, too big): it goes as any request
        }
    }

    /** What the hub said to an entry's try (status 0: no answer); -> the entry as it is now, null when it is gone OR
     *  its new state did not reach the disk — then it stays as it was there (waiting: due() gives it again, and the
     *  core takes the repeat as the same send). A caller does not forget an entry on null: get() says which. */
    fun settle(id: String, status: Int, answer: ByteArray): Entry? = synchronized(lock) {
        val e = get(id) ?: return null
        val state = when {
            status in 200..299 -> ANSWERED
            status == 401 -> PAUSED
            status in 400..499 && status != 408 && status != 429 -> REFUSED
            else -> WAITING
        }
        Entry(e.id, e.at, e.target, e.type, e.body, state, status, if (state == WAITING) e.answer else answer).takeIf { write(it) }
    }

    /** The entries to send again now, oldest first; a waiting one past RETRY_MS turns stale here. */
    fun due(): List<Entry> = synchronized(lock) {
        list().filter { it.state == WAITING }.mapNotNull {
            if (now() - it.at < RETRY_MS) it
            else { write(Entry(it.id, it.at, it.target, it.type, it.body, STALE, it.status, it.answer)); null }
        }
    }

    /** Every entry, oldest first (an answered one older than a day goes: the core keeps a client_id for a day). */
    fun list(): List<Entry> = synchronized(lock) {
        store.get(listOf("$PREFIX.*")).mapNotNull { (k, v) -> read(k, v) }.filter {
            val old = it.state == ANSWERED && now() - it.at > DAY_MS
            if (old) store.delete(it.id)
            !old
        }.sortedWith(compareBy({ it.at }, { it.id }))
    }

    fun get(id: String): Entry? = store.get(listOf(id))[id]?.let { read(id, it) }

    /** The person's "send again" (a refused, stale or paused one): waiting anew, its time from now; null when there is
     *  no such entry or its new state did not reach the disk. */
    fun again(id: String): Entry? = synchronized(lock) {
        val e = get(id) ?: return null
        if (e.state == WAITING || e.state == ANSWERED) return e
        Entry(e.id, now(), e.target, e.type, e.body, WAITING, 0, ByteArray(0)).takeIf { write(it) }
    }

    /** -> false when the entry is still on the disk (the page is told, 507, and asks again). */
    fun drop(id: String): Boolean = synchronized(lock) {
        try {
            if (NAME.matches(id)) store.delete(id)
            true
        } catch (e: Exception) {
            false
        }
    }

    /** -> false when it did not reach the disk (full, too big, a failing disk): the caller says so, nothing throws */
    private fun write(e: Entry): Boolean = try {
        store.put(e.id, JSONObject().put("at", e.at).put("target", e.target).put("type", e.type).put("body", b64(e.body))
            .put("state", e.state).put("status", e.status).put("answer", b64(e.answer)).toString().toByteArray())
        true
    } catch (x: Exception) {
        false
    }

    private fun read(id: String, v: ByteArray): Entry? = try {
        val o = JSONObject(String(v))
        Entry(id, o.getLong("at"), o.getString("target"), o.getString("type"), unb64(o.getString("body")),
            o.getString("state"), o.getInt("status"), unb64(o.getString("answer")))
    } catch (e: Exception) {
        null
    }

    companion object {
        const val HEADER = "X-Hub-Client-Id"
        /** The answer the page gets for an entry kept with no answer from the hub: "on the phone, it goes when it can". */
        const val KEPT_HEADER = "X-Hub-Outbox"
        val TARGETS = setOf("/api/send", "/api/answer")
        const val RETRY_MS = 10 * 60_000L
        private const val DAY_MS = 86_400_000L
        const val WAITING = "waiting"
        const val ANSWERED = "answered"
        const val REFUSED = "refused"
        const val PAUSED = "paused"
        const val STALE = "stale"
        private const val PREFIX = "outbox"
        private val CLIENT_ID = Regex("[a-z0-9_-]{8,64}")
        val NAME = Regex("$PREFIX\\.[a-z0-9_-]{8,64}")
        // the entry's name is its client_id: a repeat of the same send finds the one kept; the order is by its time
        private fun name(cid: String) = "$PREFIX.$cid"

        private fun b64(b: ByteArray) = Base64.getEncoder().encodeToString(b)
        private fun unb64(s: String) = Base64.getDecoder().decode(s)

        fun contains(hay: ByteArray, needle: ByteArray): Boolean {
            if (needle.isEmpty() || needle.size > hay.size) return needle.isEmpty()
            outer@ for (i in 0..hay.size - needle.size) {
                for (j in needle.indices) if (hay[i + j] != needle[j]) continue@outer
                return true
            }
            return false
        }
    }
}
