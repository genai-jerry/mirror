package com.genaijerry.mirror.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.genaijerry.mirror.LanguagePair
import com.genaijerry.mirror.LanguagePickerState
import com.genaijerry.mirror.R
import com.genaijerry.mirror.TranslatedOverlay

/** Test tags the unit tests address the screen by. */
object MainScreenTags {
    const val CAMERA = "main.camera"
    const val STARTING = "main.starting"
    const val PERMISSION_DENIED = "main.permissionDenied"
    const val NOT_DETECTED = "main.notDetected"
    const val NOT_DETECTED_CHOOSE = "main.notDetected.choose"
}

/**
 * The whole screen, with no state of its own.
 *
 * Everything that touches the system — asking for the camera permission,
 * opening the settings app, running CameraX, reading the languages from the
 * backend — is passed in, which is what lets the unit tests drive the screen
 * without a device.
 *
 * @param languages the pair in force and the lists the picker offers.
 * @param overlay the translation showing on the camera now, or null for
 *   nothing to draw. It is drawn over [cameraContent], anchored to the place
 *   the text sits in the view.
 * @param notDetected true while the backend's last answer was that it could
 *   not tell which language the text is in. A message then sits at the bottom
 *   of the camera view, below the overlay, with a button that opens the
 *   picker (design decision D10).
 * @param onChooseLanguage what that button does: open the picker.
 * @param cameraContent what fills the screen once the camera may be used. It
 *   is passed in rather than built here because it needs the backend client
 *   the app holds.
 */
@Composable
fun MainScreen(
    status: CameraPermissionStatus,
    onRequestPermission: () -> Unit,
    onOpenSettings: () -> Unit,
    languages: LanguagePickerState,
    onOpenPicker: () -> Unit,
    onClosePicker: () -> Unit,
    onChooseLanguages: (LanguagePair) -> Unit,
    overlay: TranslatedOverlay?,
    cameraContent: @Composable () -> Unit,
    modifier: Modifier = Modifier,
    notDetected: Boolean = false,
    onChooseLanguage: () -> Unit = onOpenPicker,
) {
    Surface(modifier = modifier.fillMaxSize(), color = MaterialTheme.colorScheme.scrim) {
        Box(modifier = Modifier.fillMaxSize()) {
            when (status) {
                CameraPermissionStatus.NotAsked -> {
                    // Ask once, when the screen first appears.
                    LaunchedEffect(Unit) { onRequestPermission() }
                    CenteredMessage(
                        tag = MainScreenTags.STARTING,
                        text = stringResource(R.string.camera_starting),
                    )
                }

                CameraPermissionStatus.Granted ->
                    Box(modifier = Modifier.fillMaxSize().testTag(MainScreenTags.CAMERA)) {
                        cameraContent()
                        // Over the live view, on the words themselves — the
                        // translation is not a panel beside the camera.
                        // The label names the language from the list the
                        // picker already holds.
                        TranslatedOverlayLayer(
                            overlay = overlay,
                            languageName = languages.catalogue::nameOf,
                        )
                        if (notDetected) {
                            NotDetectedMessage(
                                onChooseLanguage = onChooseLanguage,
                                modifier = Modifier.align(Alignment.BottomCenter),
                            )
                        }
                    }

                CameraPermissionStatus.Denied -> PermissionDenied(onOpenSettings)
            }

            // The languages can be changed at any time, so the button sits
            // above whatever the camera is doing underneath.
            LanguageBar(
                state = languages,
                onOpenPicker = onOpenPicker,
                modifier = Modifier.align(Alignment.TopStart).padding(16.dp),
            )

            if (languages.isOpen) {
                LanguagePickerSheet(
                    state = languages,
                    onChoose = onChooseLanguages,
                    onClose = onClosePicker,
                )
            }
        }
    }
}

@Composable
private fun PermissionDenied(onOpenSettings: () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(24.dp)
            .testTag(MainScreenTags.PERMISSION_DENIED),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            text = stringResource(R.string.camera_permission_title),
            style = MaterialTheme.typography.titleLarge,
        )
        Text(
            text = stringResource(R.string.camera_permission_body),
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier.padding(top = 12.dp, bottom = 24.dp),
        )
        Button(onClick = onOpenSettings) {
            Text(stringResource(R.string.camera_permission_open_settings))
        }
    }
}

/**
 * The backend could not tell which language the text is in. The bottom edge
 * is free — the language bar is at the top and the overlay stays on the words
 * — so the message sits there, with the way to choose the language by hand.
 */
@Composable
private fun NotDetectedMessage(onChooseLanguage: () -> Unit, modifier: Modifier = Modifier) {
    Surface(
        modifier = modifier
            .fillMaxWidth()
            .padding(16.dp)
            .testTag(MainScreenTags.NOT_DETECTED),
        shape = MaterialTheme.shapes.medium,
        color = MaterialTheme.colorScheme.surface,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = stringResource(R.string.not_detected_message),
                style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.weight(1f),
            )
            TextButton(
                onClick = onChooseLanguage,
                modifier = Modifier.testTag(MainScreenTags.NOT_DETECTED_CHOOSE),
            ) {
                Text(stringResource(R.string.not_detected_choose))
            }
        }
    }
}

@Composable
private fun CenteredMessage(tag: String, text: String) {
    Box(
        modifier = Modifier.fillMaxSize().testTag(tag),
        contentAlignment = Alignment.Center,
    ) {
        Text(text = text, style = MaterialTheme.typography.bodyLarge)
    }
}
