package com.genaijerry.mirror

import androidx.test.ext.junit.runners.AndroidJUnit4
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.test.runTest
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.OkHttpClient
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The app's side of `POST /v1/frames/translate`. The backend here is a fake
 * server in this process: no test sends a frame to a real one, and no test
 * reaches Sarvam.
 */
@RunWith(AndroidJUnit4::class)
class BackendFrameTranslatorTest {

    private val server = MockWebServer()

    @Before
    fun startServer() {
        server.start()
    }

    @After
    fun stopServer() {
        server.close()
    }

    private fun translatorUnderTest(
        appToken: String = "",
        pair: LanguagePair = LanguagePair.Default,
    ) = BackendFrameTranslator(
        languages = { pair },
        baseUrl = server.url("/").toString(),
        appToken = appToken,
    )

    private fun translated(
        recognized: String = "Kerala in Malayalam",
        translation: String = "Kerala",
        hint: String = """{"x": 0.1, "y": 0.4, "width": 0.8, "height": 0.2}""",
        cached: Boolean = false,
        source: String? = null,
    ): MockResponse {
        // source is raw JSON ("\"ja-JP\"" or "null"); null leaves the field out, as an older backend does.
        val sourceField = if (source == null) "" else ", \"source_language\": $source"
        return MockResponse.Builder().code(200).body(
            """
            {"recognized_text": "$recognized", "translated_text": "$translation",
             "region_hint": $hint, "cached": $cached$sourceField}
            """.trimIndent(),
        ).build()
    }

    private fun refused(status: Int, body: String) =
        MockResponse.Builder().code(status).body(body).build()

    /** What the translator threw, or a failure when it threw nothing. */
    private suspend fun failureOf(translator: BackendFrameTranslator): Throwable {
        try {
            translator.translate(aCropOf(NormalizedRect.CENTRE))
        } catch (failure: Throwable) {
            return failure
        }
        throw AssertionError("the translator answered instead of throwing")
    }

    @Test
    fun the_crop_and_the_chosen_pair_are_posted_to_the_frame_endpoint() = runTest {
        server.enqueue(translated())

        translatorUnderTest(pair = LanguagePair("ml-IN", "en-IN"))
            .translate(aCropOf(NormalizedRect(0.1f, 0.4f, 0.8f, 0.2f)))

        val asked = server.takeRequest()
        assertEquals("POST", asked.method)
        assertEquals("/v1/frames/translate", asked.target)
        assertTrue(asked.headers["Content-Type"]!!.startsWith("multipart/form-data"))
        val sent = asked.body!!.utf8()
        assertTrue("the image part is missing", sent.contains("""name="image""""))
        assertTrue("the image is not sent as a JPEG", sent.contains("image/jpeg"))
        assertTrue(sent.contains("""name="source_language""""))
        assertTrue(sent.contains("ml-IN"))
        assertTrue(sent.contains("""name="target_language""""))
        assertTrue(sent.contains("en-IN"))
    }

    @Test
    fun the_pair_is_read_at_the_moment_of_the_call_not_when_the_app_started() = runTest {
        var pair = LanguagePair("ml-IN", "en-IN")
        val translator = BackendFrameTranslator(
            languages = { pair },
            baseUrl = server.url("/").toString(),
            appToken = "",
        )
        server.enqueue(translated())
        server.enqueue(translated())

        translator.translate(aCropOf(NormalizedRect.CENTRE))
        server.takeRequest()
        pair = LanguagePair("ta-IN", "en-IN")
        translator.translate(aCropOf(NormalizedRect.CENTRE))

        assertTrue(server.takeRequest().body!!.utf8().contains("ta-IN"))
    }

    @Test
    fun the_request_carries_the_app_token_this_build_was_given() = runTest {
        server.enqueue(translated())

        translatorUnderTest(appToken = "the-app-token").translate(aCropOf(NormalizedRect.CENTRE))

        assertEquals("Bearer the-app-token", server.takeRequest().headers["Authorization"])
    }

    @Test
    fun a_build_with_no_app_token_sends_no_authorization_at_all() = runTest {
        server.enqueue(translated())

        translatorUnderTest().translate(aCropOf(NormalizedRect.CENTRE))

        assertNull(server.takeRequest().headers["Authorization"])
    }

    @Test
    fun the_text_the_translation_and_where_it_was_read_all_come_back() = runTest {
        server.enqueue(translated(cached = true))

        val answer = translatorUnderTest().translate(aCropOf(NormalizedRect.CENTRE))

        assertEquals("Kerala in Malayalam", answer.recognizedText)
        assertEquals("Kerala", answer.translatedText)
        assertRect(NormalizedRect(0.1f, 0.4f, 0.8f, 0.2f), answer.regionHint)
        assertTrue(answer.cached)
        assertFalse(answer.isBlank)
    }

    @Test
    fun a_crop_with_no_text_in_it_comes_back_as_an_answer_with_nothing_in_it() = runTest {
        server.enqueue(translated(recognized = "", translation = "", hint = "null"))

        val answer = translatorUnderTest().translate(aCropOf(NormalizedRect.CENTRE))

        assertTrue(answer.isBlank)
        assertNull(answer.regionHint)
    }

    @Test(expected = IOException::class)
    fun a_backend_out_of_recognition_allowance_is_a_failed_cycle() = runTest {
        // 429 budget_exhausted, the one the shared allowance answers with.
        server.enqueue(
            MockResponse.Builder().code(429)
                .body("""{"error": {"code": "budget_exhausted", "message": "Try later."}}""")
                .build(),
        )

        translatorUnderTest().translate(aCropOf(NormalizedRect.CENTRE))
    }

    @Test(expected = IOException::class)
    fun a_recognition_that_timed_out_is_a_failed_cycle() = runTest {
        server.enqueue(
            MockResponse.Builder().code(504)
                .body("""{"error": {"code": "recognition_timeout", "message": "Too slow."}}""")
                .build(),
        )

        translatorUnderTest().translate(aCropOf(NormalizedRect.CENTRE))
    }

    @Test(expected = IOException::class)
    fun a_backend_that_takes_the_frame_and_then_goes_quiet_is_a_failed_cycle() = runTest {
        // The third way design.md says a cycle fails, beside a 429 and a 5xx:
        // the backend says nothing at all. The spec's "does not respond within
        // the expected time" is this one, and it only holds if the wait ends.
        server.enqueue(MockResponse.Builder().code(200).headersDelay(1, TimeUnit.MINUTES).build())

        BackendFrameTranslator(
            languages = { LanguagePair.Default },
            baseUrl = server.url("/").toString(),
            appToken = "",
            // The shipped client's own bound is 20 seconds, which is too long
            // to wait for in a unit suite. The test below is what pins that
            // number; this one proves the bound, whatever it is, ends the cycle
            // in a throw rather than leaving it in flight for ever.
            calls = OkHttpClient.Builder().callTimeout(250, TimeUnit.MILLISECONDS).build(),
        ).translate(aCropOf(NormalizedRect.CENTRE))
    }

    @Test
    fun the_backend_gets_twenty_seconds_to_answer_a_frame_and_no_longer() {
        val shipped = framesHttpClient()

        // design.md: "POST /v1/frames/translate (20-second request timeout)".
        // The call timeout is the one that bounds the whole cycle; the other
        // three bound the stages inside it.
        assertEquals(20_000, shipped.callTimeoutMillis)
        assertEquals(20_000, shipped.connectTimeoutMillis)
        assertEquals(20_000, shipped.readTimeoutMillis)
        assertEquals(20_000, shipped.writeTimeoutMillis)
    }

    @Test(expected = IOException::class)
    fun a_language_pair_the_backend_does_not_offer_is_a_failed_cycle() = runTest {
        server.enqueue(
            MockResponse.Builder().code(400)
                .body("""{"error": {"code": "unsupported_language", "message": "No fr-FR."}}""")
                .build(),
        )

        translatorUnderTest(pair = LanguagePair("fr-FR", "en-IN"))
            .translate(aCropOf(NormalizedRect.CENTRE))
    }

    @Test(expected = IOException::class)
    fun an_answer_missing_its_translation_is_refused_rather_than_read_as_a_blank_wall() = runTest {
        // Were this read as "no text", it would wipe a good overlay off the
        // screen on the strength of an answer the app cannot understand.
        server.enqueue(
            MockResponse.Builder().code(200)
                .body("""{"recognized_text": "Kerala in Malayalam"}""")
                .build(),
        )

        translatorUnderTest().translate(aCropOf(NormalizedRect.CENTRE))
    }

    @Test(expected = IOException::class)
    fun an_answer_that_is_not_json_at_all_is_a_failed_cycle() = runTest {
        server.enqueue(MockResponse.Builder().code(200).body("<html>a proxy page</html>").build())

        translatorUnderTest().translate(aCropOf(NormalizedRect.CENTRE))
    }

    @Test
    fun a_pair_set_to_detect_sends_only_the_target_language() = runTest {
        server.enqueue(translated())

        translatorUnderTest(pair = LanguagePair(source = null, target = "en-IN"))
            .translate(aCropOf(NormalizedRect.CENTRE))

        val sent = server.takeRequest().body!!.utf8()
        assertFalse("a source was sent with Detect", sent.contains("""name="source_language""""))
        assertTrue(sent.contains("""name="target_language""""))
        assertTrue(sent.contains("en-IN"))
        assertTrue(sent.contains("""name="image""""))
    }

    @Test
    fun picking_a_source_after_detect_sends_that_source_with_later_frames() = runTest {
        var pair = LanguagePair(source = null, target = "en-IN")
        val translator = BackendFrameTranslator(
            languages = { pair },
            baseUrl = server.url("/").toString(),
            appToken = "",
        )
        server.enqueue(translated(source = "\"ta-IN\""))
        server.enqueue(translated(source = "\"ml-IN\""))

        translator.translate(aCropOf(NormalizedRect.CENTRE))
        val detected = server.takeRequest().body!!.utf8()
        pair = LanguagePair(source = "ml-IN", target = "en-IN")
        val answer = translator.translate(aCropOf(NormalizedRect.CENTRE))
        val overridden = server.takeRequest().body!!.utf8()

        assertFalse(detected.contains("""name="source_language""""))
        assertTrue("the picked source was not sent", overridden.contains("""name="source_language""""))
        assertTrue(overridden.contains("ml-IN"))
        assertEquals("ml-IN", answer.sourceLanguage)
    }

    @Test
    fun the_language_the_backend_used_comes_back_with_the_translation() = runTest {
        server.enqueue(translated(source = "\"ja-JP\""))

        val answer = translatorUnderTest(pair = LanguagePair(null, "en-IN"))
            .translate(aCropOf(NormalizedRect.CENTRE))

        assertEquals("ja-JP", answer.sourceLanguage)
    }

    @Test
    fun a_blank_frame_sent_with_detect_names_no_language() = runTest {
        server.enqueue(translated(recognized = "", translation = "", hint = "null", source = "null"))

        val answer = translatorUnderTest(pair = LanguagePair(null, "en-IN"))
            .translate(aCropOf(NormalizedRect.CENTRE))

        assertTrue(answer.isBlank)
        assertNull(answer.sourceLanguage)
    }

    @Test
    fun an_older_backend_that_names_no_language_still_translates() = runTest {
        server.enqueue(translated())

        val answer = translatorUnderTest().translate(aCropOf(NormalizedRect.CENTRE))

        assertEquals("Kerala", answer.translatedText)
        assertNull(answer.sourceLanguage)
    }

    @Test
    fun a_language_the_backend_could_not_detect_is_told_apart_by_its_code() = runTest {
        server.enqueue(
            refused(
                422,
                """{"error": {"code": "language_not_detected", "message": "No match."}}""",
            ),
        )

        val failure = failureOf(translatorUnderTest(pair = LanguagePair(null, "en-IN")))

        assertTrue("got $failure", failure is LanguageNotDetected)
        // Still an IOException, so every existing failed-cycle path holds.
        assertTrue(failure is IOException)
    }

    @Test
    fun a_422_with_another_code_is_an_ordinary_failed_cycle() = runTest {
        server.enqueue(
            refused(422, """{"error": {"code": "something_else", "message": "No."}}"""),
        )

        val failure = failureOf(translatorUnderTest())

        assertTrue(failure is IOException)
        assertFalse(failure is LanguageNotDetected)
    }

    @Test
    fun a_spent_allowance_is_not_read_as_could_not_detect() = runTest {
        server.enqueue(
            refused(429, """{"error": {"code": "budget_exhausted", "message": "Try later."}}"""),
        )

        val failure = failureOf(translatorUnderTest(pair = LanguagePair(null, "en-IN")))

        assertTrue(failure is IOException)
        assertNotEquals(LanguageNotDetected::class, failure::class)
    }

    @Test
    fun an_error_body_that_is_not_json_is_an_ordinary_failed_cycle() = runTest {
        server.enqueue(refused(422, "<html>a proxy page</html>"))

        val failure = failureOf(translatorUnderTest())

        assertTrue(failure is IOException)
        assertFalse(failure is LanguageNotDetected)
    }
}
