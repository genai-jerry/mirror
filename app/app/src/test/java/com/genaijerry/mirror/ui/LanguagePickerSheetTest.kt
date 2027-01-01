package com.genaijerry.mirror.ui

import androidx.compose.ui.test.assert
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.getUnclippedBoundsInRoot
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.genaijerry.mirror.LanguageCatalogue
import com.genaijerry.mirror.LanguageOption
import com.genaijerry.mirror.LanguagePair
import com.genaijerry.mirror.LanguagePickerState
import com.genaijerry.mirror.LanguagesStatus
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** The picker draws what the backend listed, and nothing of its own. */
@RunWith(AndroidJUnit4::class)
class LanguagePickerSheetTest {

    @get:Rule
    val compose = createComposeRule()

    private val twoSources = LanguageCatalogue(
        sources = listOf(LanguageOption("ml-IN", "Malayalam"), LanguageOption("ta-IN", "Tamil")),
        targets = listOf(LanguageOption("en-IN", "English")),
    )

    private fun sheet(
        state: LanguagePickerState,
        onChoose: (LanguagePair) -> Unit = {},
        onClose: () -> Unit = {},
    ) {
        compose.setContent {
            MirrorTheme { LanguagePickerSheet(state = state, onChoose = onChoose, onClose = onClose) }
        }
    }

    @Test
    fun every_language_the_backend_listed_is_offered() {
        sheet(LanguagePickerState(catalogue = twoSources, status = LanguagesStatus.Loaded))

        compose.onNodeWithTag(LanguagePickerTags.source("ml-IN")).assertIsDisplayed()
        compose.onNodeWithTag(LanguagePickerTags.source("ta-IN")).assertIsDisplayed()
        compose.onNodeWithTag(LanguagePickerTags.target("en-IN")).assertIsDisplayed()
    }

    @Test
    fun choosing_a_source_language_keeps_the_target_as_it_was() {
        var chosen: LanguagePair? = null
        sheet(
            state = LanguagePickerState(catalogue = twoSources, status = LanguagesStatus.Loaded),
            onChoose = { chosen = it },
        )

        compose.onNodeWithTag(LanguagePickerTags.source("ta-IN")).performClick()

        assertEquals(LanguagePair(source = "ta-IN", target = "en-IN"), chosen)
    }

    @Test
    fun detect_is_listed_first_and_chosen_on_a_fresh_install() {
        sheet(LanguagePickerState(catalogue = twoSources, status = LanguagesStatus.Loaded))

        val detect = compose.onNodeWithTag(LanguagePickerTags.DETECT)
        detect.assertIsDisplayed()
        detect.assert(hasText("Chosen"))
        val detectTop = detect.getUnclippedBoundsInRoot().top
        val firstLanguageTop = compose.onNodeWithTag(LanguagePickerTags.source("ml-IN"))
            .getUnclippedBoundsInRoot().top
        assertTrue("Detect is not above the languages", detectTop < firstLanguageTop)
        compose.onNodeWithTag(LanguagePickerTags.source("ml-IN"))
            .assert(hasText("Chosen").not())
    }

    @Test
    fun a_chosen_language_is_shown_chosen_and_detect_is_still_offered() {
        sheet(
            LanguagePickerState(
                pair = LanguagePair(source = "ml-IN", target = "en-IN"),
                catalogue = twoSources,
                status = LanguagesStatus.Loaded,
            ),
        )

        compose.onNodeWithTag(LanguagePickerTags.source("ml-IN"))
            .assert(hasText("Chosen"))
        compose.onNodeWithTag(LanguagePickerTags.DETECT)
            .assertIsDisplayed()
            .assert(hasText("Chosen").not())
    }

    @Test
    fun choosing_detect_after_a_language_clears_the_source_and_keeps_the_target() {
        var chosen: LanguagePair? = null
        sheet(
            state = LanguagePickerState(
                pair = LanguagePair(source = "ta-IN", target = "en-IN"),
                catalogue = twoSources,
                status = LanguagesStatus.Loaded,
            ),
            onChoose = { chosen = it },
        )

        compose.onNodeWithTag(LanguagePickerTags.DETECT).performClick()

        assertEquals(LanguagePair(source = null, target = "en-IN"), chosen)
    }

    @Test
    fun a_language_not_marked_detectable_is_still_a_manual_choice() {
        val catalogue = LanguageCatalogue(
            sources = listOf(
                LanguageOption("ml-IN", "Malayalam", detectable = true),
                LanguageOption("ta-IN", "Tamil", detectable = false),
            ),
            targets = listOf(LanguageOption("en-IN", "English")),
        )
        sheet(LanguagePickerState(catalogue = catalogue, status = LanguagesStatus.Loaded))

        compose.onNodeWithTag(LanguagePickerTags.source("ta-IN")).assertIsDisplayed()
    }

    @Test
    fun the_language_bar_names_detect_when_it_is_the_source() {
        compose.setContent {
            MirrorTheme {
                LanguageBar(
                    state = LanguagePickerState(
                        catalogue = twoSources,
                        status = LanguagesStatus.Loaded,
                    ),
                    onOpenPicker = {},
                )
            }
        }

        compose.onNodeWithText("Detect → English").assertIsDisplayed()
    }

    @Test
    fun the_picker_says_when_the_languages_could_not_be_loaded() {
        sheet(LanguagePickerState(status = LanguagesStatus.Unavailable))

        compose.onNodeWithTag(LanguagePickerTags.UNAVAILABLE).assertIsDisplayed()
    }

    @Test
    fun the_picker_says_while_it_is_still_asking() {
        sheet(LanguagePickerState(status = LanguagesStatus.Loading))

        compose.onNodeWithTag(LanguagePickerTags.LOADING).assertIsDisplayed()
    }

    @Test
    fun closing_the_picker_reports_it() {
        var closed = false
        sheet(
            state = LanguagePickerState(catalogue = twoSources, status = LanguagesStatus.Loaded),
            onClose = { closed = true },
        )

        compose.onNodeWithTag(LanguagePickerTags.CLOSE).performClick()

        assertEquals(true, closed)
    }
}
