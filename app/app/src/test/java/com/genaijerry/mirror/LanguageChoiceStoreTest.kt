package com.genaijerry.mirror

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import java.io.File
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.job
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith

/** The chosen pair of languages is written to disk, so it outlives one run. */
@RunWith(AndroidJUnit4::class)
class LanguageChoiceStoreTest {

    @get:Rule
    val folder = TemporaryFolder()

    private fun choiceFile() = File(folder.root, "language-choice.preferences_pb")

    @Test
    fun a_new_install_starts_on_detect_to_english() = runTest {
        val scope = CoroutineScope(Dispatchers.IO + Job())

        val pair = choiceStore(choiceFile(), scope).chosenPair()

        assertEquals(LanguagePair.Default, pair)
        assertEquals(LanguagePair(source = null, target = "en-IN"), pair)
        scope.cancel()
    }

    @Test
    fun the_chosen_pair_is_still_there_the_next_time_the_app_opens() = runTest {
        val file = choiceFile()
        val chosen = LanguagePair(source = "ta-IN", target = "en-IN")

        val firstRun = CoroutineScope(Dispatchers.IO + Job())
        choiceStore(file, firstRun).remember(chosen)
        // The app closes: this store is done with the file.
        firstRun.cancel()
        firstRun.coroutineContext.job.join()

        val nextRun = CoroutineScope(Dispatchers.IO + Job())
        val restored = choiceStore(file, nextRun).chosenPair()
        nextRun.cancel()

        assertEquals(chosen, restored)
    }

    @Test
    fun a_file_the_app_cannot_read_costs_the_choice_and_nothing_more() = runTest {
        val file = choiceFile()
        file.parentFile?.mkdirs()
        file.writeText("this is not a preferences file")
        val scope = CoroutineScope(Dispatchers.IO + Job())

        // Reading it must not throw: the app opens on the default pair instead
        // of crashing every time until someone clears its data.
        val pair = choiceStore(file, scope).chosenPair()

        assertEquals(LanguagePair.Default, pair)
        scope.cancel()
    }

    @Test
    fun detect_is_still_chosen_the_next_time_the_app_opens() = runTest {
        val file = choiceFile()
        val chosen = LanguagePair(source = null, target = "en-IN")

        val firstRun = CoroutineScope(Dispatchers.IO + Job())
        choiceStore(file, firstRun).remember(chosen)
        firstRun.cancel()
        firstRun.coroutineContext.job.join()

        val nextRun = CoroutineScope(Dispatchers.IO + Job())
        val restored = choiceStore(file, nextRun).chosenPair()
        nextRun.cancel()

        assertEquals(chosen, restored)
    }

    @Test
    fun detect_is_written_as_the_word_detect_under_the_source_key() = runTest {
        val file = choiceFile()
        val scope = CoroutineScope(Dispatchers.IO + Job())
        val preferences = languagePreferences(scope) { file }

        LanguageChoiceStore(preferences).remember(LanguagePair(source = null, target = "en-IN"))
        val stored = preferences.data.first()
        scope.cancel()

        assertEquals("detect", stored[stringPreferencesKey("source_language")])
    }

    @Test
    fun a_language_stored_before_detect_existed_is_still_read() = runTest {
        val file = choiceFile()
        val firstRun = CoroutineScope(Dispatchers.IO + Job())
        val preferences = languagePreferences(firstRun) { file }
        preferences.edit { stored ->
            stored[stringPreferencesKey("source_language")] = "ml-IN"
            stored[stringPreferencesKey("target_language")] = "en-IN"
        }
        firstRun.cancel()
        firstRun.coroutineContext.job.join()

        val nextRun = CoroutineScope(Dispatchers.IO + Job())
        val restored = choiceStore(file, nextRun).chosenPair()
        nextRun.cancel()

        assertEquals(LanguagePair("ml-IN", "en-IN"), restored)
    }
}
