package com.genaijerry.mirror.ui

import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertTextEquals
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
import com.genaijerry.mirror.NormalizedRect
import com.genaijerry.mirror.TranslatedOverlay
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MainScreenTest {

    @get:Rule
    val compose = createComposeRule()

    private val loaded = LanguagePickerState(
        catalogue = LanguageCatalogue(
            sources = listOf(LanguageOption("ml-IN", "Malayalam")),
            targets = listOf(LanguageOption("en-IN", "English")),
        ),
        status = LanguagesStatus.Loaded,
    )

    private fun screen(
        status: CameraPermissionStatus,
        languages: LanguagePickerState = loaded,
        onRequestPermission: () -> Unit = {},
        onOpenSettings: () -> Unit = {},
        onOpenPicker: () -> Unit = {},
        onClosePicker: () -> Unit = {},
        onChooseLanguages: (LanguagePair) -> Unit = {},
        overlay: TranslatedOverlay? = null,
        notDetected: Boolean = false,
        cameraContent: @Composable () -> Unit = {},
    ) {
        compose.setContent {
            MirrorTheme {
                MainScreen(
                    status = status,
                    onRequestPermission = onRequestPermission,
                    onOpenSettings = onOpenSettings,
                    languages = languages,
                    onOpenPicker = onOpenPicker,
                    onClosePicker = onClosePicker,
                    onChooseLanguages = onChooseLanguages,
                    overlay = overlay,
                    cameraContent = cameraContent,
                    notDetected = notDetected,
                )
            }
        }
    }

    @Test
    fun the_screen_asks_for_the_camera_exactly_once_when_it_opens() {
        var asked = 0

        screen(status = CameraPermissionStatus.NotAsked, onRequestPermission = { asked++ })
        compose.waitForIdle()

        assertEquals(1, asked)
        compose.onNodeWithTag(MainScreenTags.STARTING).assertIsDisplayed()
    }

    @Test
    fun the_camera_view_fills_the_screen_once_the_camera_is_allowed() {
        screen(status = CameraPermissionStatus.Granted, cameraContent = { Text("camera") })

        compose.onNodeWithTag(MainScreenTags.CAMERA).assertIsDisplayed()
    }

    @Test
    fun a_refused_camera_shows_the_way_to_settings() {
        screen(status = CameraPermissionStatus.Denied)

        compose.onNodeWithTag(MainScreenTags.PERMISSION_DENIED).assertIsDisplayed()
    }

    @Test
    fun the_screen_names_the_pair_in_force() {
        screen(
            status = CameraPermissionStatus.Granted,
            languages = loaded.copy(pair = LanguagePair(source = "ml-IN", target = "en-IN")),
        )

        compose.onNodeWithText("Malayalam → English").assertIsDisplayed()
    }

    @Test
    fun the_screen_names_detect_when_it_is_the_source() {
        screen(status = CameraPermissionStatus.Granted)

        compose.onNodeWithText("Detect → English").assertIsDisplayed()
    }

    @Test
    fun the_picker_is_reachable_while_the_camera_is_running() {
        var opened = 0

        screen(status = CameraPermissionStatus.Granted, onOpenPicker = { opened++ })
        compose.onNodeWithTag(LanguagePickerTags.OPEN).performClick()

        assertEquals(1, opened)
    }

    @Test
    fun the_picker_is_not_drawn_until_it_is_opened() {
        screen(status = CameraPermissionStatus.Granted)

        compose.onNodeWithTag(LanguagePickerTags.SHEET).assertDoesNotExist()
    }

    @Test
    fun an_open_picker_is_drawn_over_the_camera() {
        screen(status = CameraPermissionStatus.Granted, languages = loaded.copy(isOpen = true))

        compose.onNodeWithTag(LanguagePickerTags.SHEET).assertIsDisplayed()
    }

    @Test
    fun the_translation_is_drawn_over_the_camera() {
        screen(
            status = CameraPermissionStatus.Granted,
            overlay = TranslatedOverlay(text = "Kerala", region = SOME_TEXT),
            cameraContent = { Text("camera") },
        )

        compose.onNodeWithText("Kerala").assertIsDisplayed()
    }

    @Test
    fun the_overlay_label_takes_the_name_from_the_languages_the_picker_holds() {
        screen(
            status = CameraPermissionStatus.Granted,
            overlay = TranslatedOverlay(
                text = "Kerala",
                region = SOME_TEXT,
                sourceLanguage = "ml-IN",
            ),
            cameraContent = { Text("camera") },
        )

        compose.onNodeWithTag(TranslatedOverlayTags.LABEL).assertTextEquals("From Malayalam")
    }

    @Test
    fun no_translation_is_drawn_while_the_camera_is_still_being_asked_for() {
        screen(
            status = CameraPermissionStatus.NotAsked,
            overlay = TranslatedOverlay(text = "Kerala", region = SOME_TEXT),
        )

        compose.onNodeWithTag(TranslatedOverlayTags.TEXT).assertDoesNotExist()
    }

    @Test
    fun no_could_not_detect_message_shows_while_detection_is_fine() {
        screen(status = CameraPermissionStatus.Granted)

        compose.onNodeWithTag(MainScreenTags.NOT_DETECTED).assertDoesNotExist()
    }

    @Test
    fun a_language_that_could_not_be_detected_shows_the_message_beside_the_overlay() {
        screen(
            status = CameraPermissionStatus.Granted,
            overlay = TranslatedOverlay(text = "Kerala", region = SOME_TEXT),
            notDetected = true,
            cameraContent = { Text("camera") },
        )

        compose.onNodeWithTag(MainScreenTags.NOT_DETECTED).assertIsDisplayed()
        compose.onNodeWithText("Mirror could not tell which language this is.")
            .assertIsDisplayed()
        compose.onNodeWithText("Choose language").assertIsDisplayed()
        compose.onNodeWithText("Kerala").assertIsDisplayed()
    }

    @Test
    fun the_choose_language_button_opens_the_picker() {
        var opened = 0

        screen(
            status = CameraPermissionStatus.Granted,
            notDetected = true,
            onOpenPicker = { opened++ },
        )
        compose.onNodeWithTag(MainScreenTags.NOT_DETECTED_CHOOSE).performClick()

        assertEquals(1, opened)
    }

    private companion object {
        val SOME_TEXT = NormalizedRect(x = 0.1f, y = 0.4f, width = 0.8f, height = 0.1f)
    }
}
