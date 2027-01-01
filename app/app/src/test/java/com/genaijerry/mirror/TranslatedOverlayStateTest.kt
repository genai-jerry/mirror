package com.genaijerry.mirror

import java.io.IOException
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The one rule the graceful-degradation scenarios rest on: the last good
 * translation stays on screen until a better one arrives — through a pending
 * cycle, through an outage, through a refused language pair — and only a crop
 * with no text in it clears it.
 */
class TranslatedOverlayStateTest {

    private val state = TranslatedOverlayState()

    @Test
    fun the_translation_is_drawn_where_the_backend_read_the_text() {
        val crop = aCropOf(NormalizedRect(x = 0.2f, y = 0.5f, width = 0.5f, height = 0.2f))

        state.show(crop, aTranslationOf("കേരളം", "Kerala", MIDDLE_OF_THE_CROP))

        assertEquals("Kerala", state.overlay?.text)
        // The hint is fractions of the crop, so x is 0.2 + 0.1 × 0.5.
        assertRect(
            NormalizedRect(x = 0.25f, y = 0.58f, width = 0.4f, height = 0.04f),
            state.overlay?.region,
        )
    }

    @Test
    fun a_backend_that_cannot_say_where_the_text_was_points_at_the_whole_crop() {
        val crop = aCropOf(NormalizedRect(x = 0.2f, y = 0.5f, width = 0.5f, height = 0.2f))

        state.show(crop, aTranslationOf("കേരളം", "Kerala", regionHint = null))

        assertRect(crop.region, state.overlay?.region)
    }

    @Test
    fun nothing_is_drawn_before_the_first_cycle_has_answered() {
        assertNull(state.overlay)
    }

    @Test
    fun a_newer_translation_replaces_the_one_on_screen() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("ഒന്ന്", "One"))

        state.show(aCropOf(SOME_TEXT), aTranslationOf("രണ്ട്", "Two"))

        assertEquals("Two", state.overlay?.text)
    }

    @Test
    fun a_crop_with_no_text_in_it_clears_the_overlay() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("കേരളം", "Kerala"))

        state.show(aCropOf(SOME_TEXT), aBlankWall())

        assertNull(state.overlay)
    }

    @Test
    fun the_last_good_overlay_stays_while_the_next_cycle_is_still_running() {
        val tracker = TextRegionTracker()
        tracker.onTextLocated(listOf(SOME_TEXT))
        val showingMidCycle = mutableListOf<TranslatedOverlay?>()
        // Looks at the screen from inside a cycle: the crop has gone and the
        // answer has not come back, which is the moment ST-3 watches for.
        val translator = FrameTranslator {
            showingMidCycle += state.overlay
            aTranslationOf("കേരളം", "Kerala")
        }

        runBlocking { loopOver(tracker, translator).run(cycles = 3) }

        assertEquals(listOf(null, "Kerala", "Kerala"), showingMidCycle.map { it?.text })
        assertEquals("Kerala", state.overlay?.text)
    }

    @Test
    fun the_last_good_overlay_stays_through_a_backend_that_has_stopped_answering() {
        val tracker = TextRegionTracker()
        tracker.onTextLocated(listOf(SOME_TEXT))
        val translator = FakeFrameTranslator(answer = aTranslationOf("കേരളം", "Kerala"))

        runBlocking {
            val loop = loopOver(tracker, translator)
            loop.run(cycles = 1)
            translator.failure = IOException("the backend is down")
            loop.run(cycles = 3)
        }

        assertEquals("Kerala", state.overlay?.text)
    }

    @Test
    fun the_overlay_catches_up_on_the_first_cycle_that_succeeds_again() {
        val tracker = TextRegionTracker()
        tracker.onTextLocated(listOf(SOME_TEXT))
        val translator = FakeFrameTranslator(
            answer = aTranslationOf("ഒന്ന്", "One"),
            failure = IOException("the backend is down"),
        )

        runBlocking {
            val loop = loopOver(tracker, translator)
            loop.run(cycles = 2)
            translator.failure = null
            translator.answer = aTranslationOf("രണ്ട്", "Two")
            loop.run(cycles = 1)
        }

        assertEquals("Two", state.overlay?.text)
    }

    @Test
    fun the_overlay_moves_with_the_text_while_the_phone_moves() {
        val anchor = NormalizedRect(x = 0.2f, y = 0.5f, width = 0.5f, height = 0.2f)
        state.show(
            aCropOf(anchor.padded(CropGeometry.PADDING_FRACTION)),
            aTranslationOf("കേരളം", "Kerala", MIDDLE_OF_THE_CROP),
        )
        val before = state.overlay!!.region

        // The same text, found a tenth of the view further right and down.
        val moved = NormalizedRect(x = 0.3f, y = 0.6f, width = 0.5f, height = 0.2f)
        state.reanchor(TextAnchor(region = moved, detected = true))

        val after = state.overlay!!.region
        assertEquals("Kerala", state.overlay?.text)
        assertEquals(before.x + 0.1f, after.x, RECT_TOLERANCE)
        assertEquals(before.y + 0.1f, after.y, RECT_TOLERANCE)
        assertEquals(before.width, after.width, RECT_TOLERANCE)
        assertEquals(before.height, after.height, RECT_TOLERANCE)
    }

    @Test
    fun losing_sight_of_the_text_leaves_the_overlay_where_it_was() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("കേരളം", "Kerala"))
        val before = state.overlay

        // Two frames with no text: the next crop is the middle of the view, but
        // the words are not known to have moved there.
        state.reanchor(TextAnchor(region = NormalizedRect.CENTRE, detected = false))

        assertEquals(before, state.overlay)
    }

    @Test
    fun the_camera_stopping_clears_the_overlay() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("കേരളം", "Kerala"))

        state.reanchor(null)

        assertNull(state.overlay)
    }

    @Test
    fun an_anchor_arriving_before_any_translation_draws_nothing() {
        state.reanchor(TextAnchor(region = SOME_TEXT, detected = true))

        assertNull(state.overlay)
    }

    @Test
    fun no_could_not_detect_message_shows_before_anything_has_failed() {
        assertFalse(state.notDetected)
    }

    @Test
    fun a_language_that_could_not_be_detected_raises_the_message_and_keeps_the_overlay() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("കേരളം", "Kerala"))

        state.failed(LanguageNotDetected("the text matches none of the detectable languages"))

        assertTrue(state.notDetected)
        assertEquals("Kerala", state.overlay?.text)
    }

    @Test
    fun a_timeout_or_any_other_failure_shows_no_message() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("കേരളം", "Kerala"))

        state.failed(IOException("timeout"))
        state.failed(IOException("HTTP 429 allowance spent"))
        state.failed(IOException("HTTP 400 language refused"))
        state.failed(IllegalStateException("something else"))

        assertFalse(state.notDetected)
        assertEquals("Kerala", state.overlay?.text)
    }

    @Test
    fun the_message_goes_when_a_later_frame_is_translated() {
        state.failed(LanguageNotDetected("no match"))

        state.show(aCropOf(SOME_TEXT), aTranslationOf("こんにちは", "Hello"))

        assertFalse(state.notDetected)
        assertEquals("Hello", state.overlay?.text)
    }

    @Test
    fun the_message_goes_when_a_later_frame_is_blank() {
        state.failed(LanguageNotDetected("no match"))

        state.show(aCropOf(SOME_TEXT), aBlankWall())

        assertFalse(state.notDetected)
    }

    @Test
    fun choosing_a_language_dismisses_the_message() {
        state.failed(LanguageNotDetected("no match"))

        state.dismissNotDetected()

        assertFalse(state.notDetected)
    }

    @Test
    fun the_refresh_cycle_raises_the_message_and_the_next_answer_clears_it() {
        val tracker = TextRegionTracker()
        tracker.onTextLocated(listOf(SOME_TEXT))
        val translator = FakeFrameTranslator(answer = aTranslationOf("ഒന്ന്", "One"))

        runBlocking {
            val loop = loopOver(tracker, translator)
            loop.run(cycles = 1)
            translator.failure = LanguageNotDetected("no match")
            loop.run(cycles = 1)
            assertTrue(state.notDetected)
            assertEquals("One", state.overlay?.text)
            translator.failure = null
            translator.answer = aTranslationOf("രണ്ട്", "Two")
            loop.run(cycles = 1)
        }

        assertFalse(state.notDetected)
        assertEquals("Two", state.overlay?.text)
    }

    @Test
    fun the_overlay_keeps_the_language_the_backend_named_for_it() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("出口", "Exit", sourceLanguage = "ja-JP"))

        assertEquals("ja-JP", state.overlay?.sourceLanguage)
    }

    @Test
    fun a_backend_that_names_no_language_gives_the_overlay_no_label() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("കേരളം", "Kerala"))

        assertNull(state.overlay?.sourceLanguage)
    }

    @Test
    fun a_newer_translation_replaces_the_language_label_too() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("出口", "Exit", sourceLanguage = "ja-JP"))

        state.show(aCropOf(SOME_TEXT), aTranslationOf("കേരളം", "Kerala", sourceLanguage = "ml-IN"))

        assertEquals("ml-IN", state.overlay?.sourceLanguage)
    }

    @Test
    fun the_language_label_moves_with_the_overlay() {
        val anchor = NormalizedRect(x = 0.2f, y = 0.5f, width = 0.5f, height = 0.2f)
        state.show(
            aCropOf(anchor.padded(CropGeometry.PADDING_FRACTION)),
            aTranslationOf("出口", "Exit", MIDDLE_OF_THE_CROP, sourceLanguage = "ja-JP"),
        )
        val before = state.overlay!!.region

        state.reanchor(
            TextAnchor(
                region = NormalizedRect(x = 0.3f, y = 0.6f, width = 0.5f, height = 0.2f),
                detected = true,
            ),
        )

        assertEquals("ja-JP", state.overlay?.sourceLanguage)
        assertEquals(before.x + 0.1f, state.overlay!!.region.x, RECT_TOLERANCE)
    }

    @Test
    fun the_language_label_stays_while_the_next_cycle_is_still_running() {
        val tracker = TextRegionTracker()
        tracker.onTextLocated(listOf(SOME_TEXT))
        val labelsMidCycle = mutableListOf<String?>()
        val translator = FrameTranslator {
            labelsMidCycle += state.overlay?.sourceLanguage
            aTranslationOf("出口", "Exit", sourceLanguage = "ja-JP")
        }

        runBlocking { loopOver(tracker, translator).run(cycles = 3) }

        assertEquals(listOf(null, "ja-JP", "ja-JP"), labelsMidCycle)
    }

    @Test
    fun the_language_label_stays_through_a_backend_that_has_stopped_answering() {
        val tracker = TextRegionTracker()
        tracker.onTextLocated(listOf(SOME_TEXT))
        val translator =
            FakeFrameTranslator(answer = aTranslationOf("出口", "Exit", sourceLanguage = "ja-JP"))

        runBlocking {
            val loop = loopOver(tracker, translator)
            loop.run(cycles = 1)
            translator.failure = IOException("the backend timed out")
            loop.run(cycles = 3)
        }

        assertEquals("Exit", state.overlay?.text)
        assertEquals("ja-JP", state.overlay?.sourceLanguage)
    }

    @Test
    fun the_language_label_stays_through_a_language_that_could_not_be_detected() {
        val tracker = TextRegionTracker()
        tracker.onTextLocated(listOf(SOME_TEXT))
        val translator =
            FakeFrameTranslator(answer = aTranslationOf("出口", "Exit", sourceLanguage = "ja-JP"))

        runBlocking {
            val loop = loopOver(tracker, translator)
            loop.run(cycles = 1)
            translator.failure = LanguageNotDetected("language_not_detected")
            loop.run(cycles = 2)
        }

        assertEquals("ja-JP", state.overlay?.sourceLanguage)
    }

    @Test
    fun a_crop_with_no_text_in_it_clears_the_language_label_with_the_overlay() {
        state.show(aCropOf(SOME_TEXT), aTranslationOf("出口", "Exit", sourceLanguage = "ja-JP"))

        state.show(aCropOf(SOME_TEXT), aBlankWall())

        assertNull(state.overlay)
        assertNull(state.overlay?.sourceLanguage)
    }

    /** The real refresh cycle, wired to the overlay the way the screen wires it. */
    private fun loopOver(tracker: TextRegionTracker, translator: FrameTranslator) =
        RefreshLoop(
            tracker = tracker,
            crops = { region -> aCropOf(region) },
            translator = translator,
            clock = { 0L },
            pause = {},
            onCycleTranslated = state::show,
            onCycleFailed = state::failed,
        )

    private companion object {
        val SOME_TEXT = NormalizedRect(x = 0.1f, y = 0.4f, width = 0.8f, height = 0.1f)
    }
}
