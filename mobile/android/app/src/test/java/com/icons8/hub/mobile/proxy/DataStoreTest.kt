package com.icons8.hub.mobile.proxy

import java.io.File
import java.nio.file.Files
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * What a hub's page asks the phone to keep (spec d3626933 §2.3): kept on the disk sealed with the hub's key, by names
 * the page gives, within the limits; and the /__app/kv answers of the window's proxy, by the cases iOS checks too.
 */
class DataStoreTest {
    private val dir: File = Files.createTempDirectory("hub-data").toFile()
    private fun key(): SecretKey = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
    private val k = key()

    @After fun clean() { dir.deleteRecursively() }

    @Test fun keptAcrossAnotherStoreOfTheSameFolderAndKey() {
        DataStore(dir, k).put("drafts", "half a phrase".toByteArray())
        assertEquals("half a phrase", String(DataStore(dir, k).get(listOf("drafts"))["drafts"]!!))
    }

    @Test fun nothingOnTheDiskReadsAsWritten() {
        val words = "the words of the draft"
        DataStore(dir, k).put("drafts", words.toByteArray())
        val f = dir.listFiles()!!.single()
        assertFalse(String(f.readBytes(), Charsets.ISO_8859_1).contains(words))
        assertEquals(words.length + DataStore.OVERHEAD, f.length().toInt())
    }

    @Test fun anotherKeyOpensNothing() {
        DataStore(dir, k).put("drafts", "x".toByteArray())
        assertTrue(DataStore(dir, key()).get(listOf("drafts")).isEmpty())
    }

    @Test fun aFileMovedUnderAnotherNameDoesNotOpen() {
        val s = DataStore(dir, k)
        s.put("route", "#/s/maps".toByteArray())
        File(dir, "route.v").renameTo(File(dir, "drafts.v"))
        assertTrue(s.get(listOf("drafts", "route")).isEmpty())
    }

    @Test fun aBrokenFileIsNoValue() {
        val s = DataStore(dir, k)
        s.put("route", "#/s/maps".toByteArray())
        val f = File(dir, "route.v")
        val b = f.readBytes()
        b[b.size - 1] = (b[b.size - 1].toInt() xor 1).toByte()
        f.writeBytes(b)
        assertNull(s.get(listOf("route"))["route"])
        f.writeBytes(b.copyOf(5))
        assertNull(s.get(listOf("route"))["route"])
    }

    @Test fun limits() {
        val s = DataStore(dir, k)
        s.put("big", ByteArray(DataStore.VALUE_MAX))
        assertThrows<DataStore.TooBig> { s.put("bigger", ByteArray(DataStore.VALUE_MAX + 1)) }
        for (i in 1 until DataStore.TOTAL_MAX / DataStore.VALUE_MAX) s.put("big$i", ByteArray(DataStore.VALUE_MAX))
        assertThrows<DataStore.Full> { s.put("one-more", ByteArray(1)) }
        s.put("big", ByteArray(10))   // its own earlier value does not count against it
        s.put("one-more", ByteArray(1))
        assertEquals(1, s.get(listOf("one-more"))["one-more"]!!.size)
    }

    @Test fun badNames() {
        val s = DataStore(dir, k)
        for (n in listOf("", ".", "..", "../x", "a/b", "Upper", ".hidden", "x".repeat(81), "a b")) {
            assertThrows<DataStore.BadName>(n) { s.put(n, ByteArray(1)) }
        }
        s.put("x".repeat(80), ByteArray(1))
    }

    @Test fun noTemporaryFilesLeft() {
        val s = DataStore(dir, k)
        repeat(20) { s.put("route", "#/s/$it".toByteArray()) }
        assertEquals(listOf("route.v"), dir.list()!!.toList())
    }

    @Test fun concurrentWritesLeaveOneWholeValue() {
        val s = DataStore(dir, k)
        val pool = Executors.newFixedThreadPool(8)
        val values = (0 until 64).map { i -> ByteArray(4096 + i) { i.toByte() } }
        for (v in values) pool.submit { s.put("anchor", v) }
        pool.shutdown()
        assertTrue(pool.awaitTermination(60, TimeUnit.SECONDS))
        val got = DataStore(dir, k).get(listOf("anchor"))["anchor"]!!
        assertTrue(values.any { it.contentEquals(got) })
    }

    @Test fun wipeTakesEverything() {
        val s = DataStore(dir, k)
        s.put("drafts", "x".toByteArray())
        s.wipe()
        assertFalse(dir.exists())
        assertTrue(s.get(listOf("drafts")).isEmpty())
        s.put("drafts", "y".toByteArray())   // a store used again after it: a folder anew
        assertArrayEquals("y".toByteArray(), s.get(listOf("drafts"))["drafts"])
    }

    // the cases iOS checks too
    @Test fun routesByTheSharedCases() {
        val f = listOf("../../test/app-routes.json", "../test/app-routes.json").map { File(it) }.first { it.exists() }
        val steps = JSONObject(f.readText()).getJSONArray("steps")
        val s = DataStore(dir, k)
        for (i in 0 until steps.length()) {
            val st = steps.getJSONObject(i)
            val body = if (st.has("body")) st.getString("body").toByteArray() else null
            val a = AppRoutes.answer(s, null, st.getString("method"), st.getString("target"), body, !st.optBoolean("unmarked"))
            val what = "${st.getString("method")} ${st.getString("target")}"
            assertEquals(what, st.getInt("status"), a.status)
            if (st.has("values")) {
                val got = JSONObject(String(a.body)).getJSONObject("values")
                val want = st.getJSONObject("values")
                val names = want.keys().asSequence().toSet()
                assertEquals(what, names, got.keys().asSequence().toSet())
                for (n in names) assertEquals(what, want.getString(n), got.getString(n))
            }
        }
        assertEquals(404, AppRoutes.answer(null, null, "GET", "/__app/kv?keys=route", null, true).status)
        assertEquals(404, AppRoutes.answer(s, null, "GET", "/__app/outbox", null, true).status)
        assertTrue(AppRoutes.mine("/__app/kv") && !AppRoutes.mine("/api/stream") && !AppRoutes.mine("/__appx"))
    }

    private inline fun <reified T : Throwable> assertThrows(what: String = "", block: () -> Unit) {
        try {
            block()
        } catch (e: Throwable) {
            if (e is T) return
            throw AssertionError("$what: ${e::class.java.simpleName}", e)
        }
        throw AssertionError("$what: no ${T::class.java.simpleName}")
    }
}
