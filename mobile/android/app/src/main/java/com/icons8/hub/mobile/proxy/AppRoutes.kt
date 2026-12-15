package com.icons8.hub.mobile.proxy

import java.net.URLDecoder
import org.json.JSONObject

/**
 * The paths the window's proxy answers itself, never the hub (spec d3626933 §2.1): /__app/… on the page's own origin,
 * behind the same launch secret as every request of the window. What it answers is decided here, apart from moving the
 * bytes (the proxy calls answer() for a target under PREFIX and writes what it gets):
 *
 *   GET    /__app/kv?keys=a,b,feeds.*   200 {"values": {name: text}} — the kept ones of these (a missing one is absent)
 *   PUT    /__app/kv/<name>             204 once on the disk; 400 a bad name, 413 {"error": "too_big" | "full"}
 *   DELETE /__app/kv/<name>             204
 *
 * No store (a window whose hub keeps nothing, the Files port): 404, as a hub without these paths would say. The same
 * as iOS's AppRoutes; the cases both check are mobile/test/app-routes.json.
 */
object AppRoutes {
    const val PREFIX = "/__app/"
    /** The names one GET may ask for. */
    const val MOST_NAMES = 200

    class Answer(val status: Int, val body: ByteArray = ByteArray(0)) {
        val type get() = if (body.isEmpty()) null else "application/json"
    }

    fun mine(target: String) = target.startsWith(PREFIX)

    fun answer(store: DataStore?, method: String, target: String, body: ByteArray?): Answer {
        val path = target.substringBefore('?')
        if (store == null) return error(404, "not_found")
        if (path == "/__app/kv") {
            if (method != "GET") return error(405, "method")
            val q = target.substringAfter('?', "").split('&').map { it.split('=', limit = 2) }
                .firstOrNull { it[0] == "keys" }?.getOrNull(1) ?: ""
            val names = decode(q).split(',').filter { it.isNotEmpty() }
            if (names.size > MOST_NAMES || names.any { !DataStore.NAME.matches(it.removeSuffix(".*")) }) return error(400, "bad_name")
            val values = JSONObject()
            for ((k, v) in store.get(names)) values.put(k, String(v, Charsets.UTF_8))
            return Answer(200, JSONObject().put("values", values).toString().toByteArray())
        }
        if (path.startsWith("/__app/kv/")) {
            val name = decode(path.removePrefix("/__app/kv/"))
            return try {
                when (method) {
                    "PUT" -> { store.put(name, body ?: ByteArray(0)); Answer(204) }
                    "DELETE" -> { store.delete(name); Answer(204) }
                    else -> error(405, "method")
                }
            } catch (e: DataStore.BadName) {
                error(400, "bad_name")
            } catch (e: DataStore.TooBig) {
                error(413, "too_big")
            } catch (e: DataStore.Full) {
                error(413, "full")
            } catch (e: java.io.IOException) {
                error(507, "disk")
            }
        }
        return error(404, "not_found")
    }

    private fun decode(s: String) = try { URLDecoder.decode(s, "UTF-8") } catch (e: Exception) { "\u0000" }

    private fun error(status: Int, code: String) = Answer(status, JSONObject().put("error", code).toString().toByteArray())
}
