package com.genaijerry.mirror

import android.graphics.Rect
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Where the detector says the text is, turned into fractions of the view.
 *
 * The analyzer itself needs a camera frame and ML Kit's native library, so a
 * person on a phone proves it (the system test plans' cases). This covers the
 * pieces of it that run without them: the step that decides where on screen
 * the app believes the text sits, and the step that joins what the Latin and
 * the Japanese recognizers found on one frame.
 */
@RunWith(AndroidJUnit4::class)
class CameraTextAnalyzerTest {

    @Test
    fun a_detected_box_becomes_its_share_of_the_frame() {
        val box = Rect(/* left = */ 160, /* top = */ 120, /* right = */ 480, /* bottom = */ 240)

        val region = box.asNormalized(width = 640, height = 480)

        assertRect(NormalizedRect(x = 0.25f, y = 0.25f, width = 0.5f, height = 0.25f), region)
    }

    @Test
    fun a_box_the_detector_ran_past_the_frame_is_cut_back_to_the_view() {
        val box = Rect(/* left = */ -40, /* top = */ 0, /* right = */ 700, /* bottom = */ 480)

        val region = box.asNormalized(width = 640, height = 480)

        assertRect(NormalizedRect(x = 0f, y = 0f, width = 1f, height = 1f), region)
    }

    private val malayalamSign = NormalizedRect(x = 0.1f, y = 0.1f, width = 0.3f, height = 0.1f)
    private val japaneseSign = NormalizedRect(x = 0.5f, y = 0.6f, width = 0.4f, height = 0.2f)

    private fun finding(vararg regions: NormalizedRect) =
        RegionLocator { onFound, _ -> onFound(regions.toList()) }

    private val refusing = RegionLocator { _, onFailed -> onFailed(IllegalStateException("refused")) }

    @Test
    fun the_rectangles_both_recognizers_found_are_joined() {
        val told = mutableListOf<List<NormalizedRect>>()

        locateOneAfterAnother(listOf(finding(malayalamSign), finding(japaneseSign))) { told += it }

        assertEquals(listOf(listOf(malayalamSign, japaneseSign)), told)
    }

    @Test
    fun a_recognizer_that_refuses_the_frame_still_lets_the_other_ones_text_through() {
        val told = mutableListOf<List<NormalizedRect>>()

        locateOneAfterAnother(listOf(refusing, finding(japaneseSign))) { told += it }
        locateOneAfterAnother(listOf(finding(malayalamSign), refusing)) { told += it }

        assertEquals(listOf(listOf(japaneseSign), listOf(malayalamSign)), told)
    }

    @Test
    fun a_recognizer_that_cannot_start_counts_as_one_that_found_no_text() {
        val told = mutableListOf<List<NormalizedRect>>()
        val throwing = RegionLocator { _, _ -> error("no model") }

        locateOneAfterAnother(listOf(finding(malayalamSign), throwing)) { told += it }

        assertEquals(listOf(listOf(malayalamSign)), told)
    }

    @Test
    fun a_frame_both_recognizers_refuse_is_told_as_a_frame_with_no_text() {
        val told = mutableListOf<List<NormalizedRect>>()

        locateOneAfterAnother(listOf(refusing, refusing)) { told += it }

        assertEquals(listOf(emptyList<NormalizedRect>()), told)
    }

    @Test
    fun the_tracker_is_told_once_per_frame_only_after_the_last_recognizer_answers() {
        val told = mutableListOf<List<NormalizedRect>>()
        var answerJapanese: (() -> Unit)? = null
        var japaneseStarted = false
        val latin = finding(malayalamSign)
        val japanese = RegionLocator { onFound, _ ->
            japaneseStarted = true
            answerJapanese = { onFound(listOf(japaneseSign)) }
        }

        locateOneAfterAnother(listOf(latin, japanese)) { told += it }

        assertEquals(true, japaneseStarted)
        assertEquals(emptyList<List<NormalizedRect>>(), told)
        answerJapanese!!()
        assertEquals(listOf(listOf(malayalamSign, japaneseSign)), told)
    }

    @Test
    fun the_second_recognizer_starts_only_after_the_first_answers() {
        var answerLatin: (() -> Unit)? = null
        var japaneseStarted = false
        val latin = RegionLocator { onFound, _ -> answerLatin = { onFound(emptyList()) } }
        val japanese = RegionLocator { onFound, _ ->
            japaneseStarted = true
            onFound(emptyList())
        }

        locateOneAfterAnother(listOf(latin, japanese)) {}

        assertEquals(false, japaneseStarted)
        answerLatin!!()
        assertEquals(true, japaneseStarted)
    }

    @Test
    fun a_recognizer_that_answers_twice_is_heard_once() {
        val told = mutableListOf<List<NormalizedRect>>()
        val twice = RegionLocator { onFound, onFailed ->
            onFound(listOf(malayalamSign))
            onFailed(IllegalStateException("late"))
        }

        locateOneAfterAnother(listOf(twice, finding(japaneseSign))) { told += it }

        assertEquals(listOf(listOf(malayalamSign, japaneseSign)), told)
    }
}
