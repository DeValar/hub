package com.icons8.hub.mobile.proxy

import java.io.File
import java.nio.file.Files
import javax.crypto.KeyGenerator
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The hub's stream as the phone last had it (spec d3626933 §2.2): generations that never mix, frames that stop at the
 * first broken one, nothing readable on the disk; and the stream's frames read and written back, by the cases iOS
 * checks too (mobile/test/sse-frames.json).
 */
class FrameStoreTest {
    private val dir: File = Files.createTempDirectory("hub-frames").toFile()
    private val key = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()

    @After fun clean() { dir.deleteRecursively() }

    private fun f(event: String, data: String) = FrameStore.Frame(event, data.toByteArray())
    private fun said(k: FrameStore.Kept?) = k?.frames?.map { "${it.event} ${String(it.data)}" }

    @Test fun aConnectionKeptWholeAndReadByAnotherStore() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "{\"a\":1}"))
        assertTrue(s.append(f("patch", "{\"_n\":1}")))
        assertTrue(s.append(f("patch", "{\"_n\":2}")))
        s.close()
        val k = FrameStore(dir, key).read()!!
        assertEquals(listOf("snapshot {\"a\":1}", "patch {\"_n\":1}", "patch {\"_n\":2}"), said(k))
        assertTrue(k.snapshotBytes > 0 && k.patchBytes > 0)
    }

    @Test fun nothingToAddToBeforeABegin() {
        assertFalse(FrameStore(dir, key).append(f("patch", "{}")))
        assertNull(FrameStore(dir, key).read())
    }

    @Test fun aNewConnectionIsANewGenerationAndTheOldOneGoes() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "one"))
        s.append(f("patch", "1"))
        val g1 = s.read()!!.gen
        s.begin(f("snapshot", "two"))
        val k = s.read()!!
        assertTrue(k.gen > g1)
        assertEquals(listOf("snapshot two"), said(k))
        assertEquals(listOf("current", "gen-${k.gen}", "last"), dir.list()!!.sorted())
        s.close()
        FrameStore(dir, key).apply { begin(f("snapshot", "three")) }.also { assertTrue(it.read()!!.gen > k.gen) }.close()   // counted on after a restart
    }

    @Test fun aSnapshotCutBeforeThePointerTurnedKeepsTheOldGeneration() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "one"))
        s.append(f("patch", "1"))
        s.close()
        val g = s.read()!!.gen
        // a next generation's folder half written, the app gone before the pointer turned to it
        File(dir, "gen-${g + 1}").mkdirs()
        File(dir, "gen-${g + 1}/snapshot").writeBytes(ByteArray(40))
        assertEquals(listOf("snapshot one", "patch 1"), said(FrameStore(dir, key).read()))
    }

    @Test fun anEarlierGenerationsPatchesDoNotOpenUnderALaterSnapshot() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "one"))
        s.append(f("patch", "old-1"))
        s.close()
        val old = File(dir, "gen-${s.read()!!.gen}/patches").readBytes()
        s.begin(f("snapshot", "two"))
        s.close()
        File(dir, "gen-${s.read()!!.gen}/patches").writeBytes(old)   // the patches of before put under the new snapshot
        assertEquals(listOf("snapshot two"), said(FrameStore(dir, key).read()))
    }

    @Test fun readingStopsAtTheFirstBrokenFrame() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "s"))
        for (i in 1..3) s.append(f("patch", "$i"))
        s.close()
        val p = File(dir, "gen-${s.read()!!.gen}/patches")
        val b = p.readBytes()
        p.writeBytes(b.copyOf(b.size - 3))   // the last frame cut short (a crash mid-write)
        assertEquals(listOf("snapshot s", "patch 1", "patch 2"), said(FrameStore(dir, key).read()))
        val c = b.copyOf()
        c[10] = (c[10].toInt() xor 1).toByte()   // the first patch changed on the disk
        p.writeBytes(c)
        assertEquals(listOf("snapshot s"), said(FrameStore(dir, key).read()))
    }

    @Test fun nothingReadableOnTheDiskAndAnotherKeyOpensNothing() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "{\"secret words\":1}"))
        s.append(f("patch", "{\"more secret words\":1}"))
        s.close()
        dir.walkTopDown().filter { it.isFile }.forEach { assertFalse(String(it.readBytes(), Charsets.ISO_8859_1).contains("secret")) }
        assertNull(FrameStore(dir, KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()).read())
    }

    @Test fun dropTakesWhatIsKept() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "one"))
        val g = s.read()!!.gen
        s.drop()
        assertNull(s.read())
        assertFalse(s.append(f("patch", "1")))
        s.begin(f("snapshot", "two"))
        assertTrue(s.read()!!.gen > g)
        s.close()
    }

    @Test fun aGenerationNumberIsNeverUsedAgainAfterADropAndARestart() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "one"))
        s.append(f("patch", "old"))
        s.close()
        val g = s.read()!!.gen
        val old = File(dir, "gen-$g/patches").readBytes()
        s.drop()
        val again = FrameStore(dir, key)   // the app restarted: nothing of before in memory
        again.begin(f("snapshot", "two"))
        again.close()
        val k = again.read()!!
        assertTrue(k.gen > g)
        File(dir, "gen-$g").mkdirs()
        File(dir, "gen-${k.gen}/patches").writeBytes(old)   // a patches file of before put back under the new snapshot
        assertEquals(listOf("snapshot two"), said(FrameStore(dir, key).read()))
    }

    @Test fun aFrameTooBigForTheReaderIsNotKeptAndNothingThrowsOutOfAppend() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "s"))
        assertTrue(s.append(f("patch", "before")))
        assertFalse(s.append(FrameStore.Frame("patch", ByteArray(FrameStore.MOST))))
        assertFalse(s.append(f("patch", "after")))   // nothing more after it: no hole in the replay (a new begin() next)
        s.close()
        assertEquals(listOf("snapshot s", "patch before"), said(FrameStore(dir, key).read()))
        val r = SseFrames()
        val line = ("data: " + "x".repeat(1024 * 1024) + "\n").toByteArray()
        try {
            repeat(70) { r.feed(line) }
            throw AssertionError("a frame past the keeper's most was read")
        } catch (e: IllegalStateException) {
            // refused: the keeper starts its connection anew
        }
    }

    @Test fun tooBigOnceThePatchesOutgrowTheSnapshot() {
        val s = FrameStore(dir, key)
        s.begin(f("snapshot", "x".repeat(1000)))
        assertFalse(s.tooBig())
        repeat(25) { s.append(f("patch", "y".repeat(100))) }
        assertTrue(s.tooBig())
        s.close()
    }

    @Test fun framesByTheSharedCases() {
        val file = listOf("../../test/sse-frames.json", "../test/sse-frames.json").map { File(it) }.first { it.exists() }
        val t = JSONObject(file.readText())
        val read = t.getJSONArray("read")
        for (i in 0 until read.length()) {
            val c = read.getJSONObject(i)
            val r = SseFrames()
            val got = mutableListOf<String>()
            val chunks = c.getJSONArray("chunks")
            for (j in 0 until chunks.length()) r.feed(chunks.getString(j).toByteArray()).forEach { got += "${it.event}|${String(it.data)}" }
            val frames = c.getJSONArray("frames")
            val want = (0 until frames.length()).map { frames.getJSONObject(it).let { x -> "${x.getString("event")}|${x.getString("data")}" } }
            assertEquals(c.getString("why"), want, got)
        }
        val write = t.getJSONArray("write")
        for (i in 0 until write.length()) {
            val c = write.getJSONObject(i)
            assertEquals(c.getString("out"), String(SseFrames.write(c.getString("name"), c.getString("data").toByteArray())))
        }
    }
}
