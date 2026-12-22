package mkit.ui

import android.content.res.Configuration
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.painter.ColorPainter
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.tooling.preview.PreviewParameter
import androidx.compose.ui.tooling.preview.PreviewParameterProvider
import androidx.compose.ui.unit.dp

/*
 * The kit's preview gallery: every public component in the states the guide draws, so a text size,
 * a language or a dark theme can be judged in Android Studio without running an app.
 *
 * - No resources: colours, strings and marks are built here, so the file needs no R.
 * - The sample brand is teal (hue 221, primary 0E5A6B light); page, card, edge, sub and the lifted
 *   bar come from KitSurfaces.of, like an app's bridge does.
 * - The words are English, German and Russian. The language follows the preview's `locale`, so a
 *   "de" or "ru" preview shows long words wrapping. Every text in the kit wraps and never cuts.
 * - Galleries wrap their height. Full screens, dialogs and sheets have a fixed phone size.
 *
 * The multi-preview annotations below keep each function to one or two lines of annotation.
 */

// ---- the multi-preview annotations ----

/** A gallery in English: normal and small phone, text 1x and 2x, light and dark. */
@Retention(AnnotationRetention.BINARY)
@Target(AnnotationTarget.ANNOTATION_CLASS, AnnotationTarget.FUNCTION)
@Preview(name = "1x light", widthDp = 360, fontScale = 1f)
@Preview(name = "1x dark", widthDp = 360, fontScale = 1f, uiMode = Configuration.UI_MODE_NIGHT_YES)
@Preview(name = "2x light", widthDp = 360, fontScale = 2f)
@Preview(name = "small 1x light", widthDp = 320, fontScale = 1f)
@Preview(name = "small 2x dark", widthDp = 320, fontScale = 2f, uiMode = Configuration.UI_MODE_NIGHT_YES)
internal annotation class KitGallery

/** A gallery with the long German and Russian words. */
@Retention(AnnotationRetention.BINARY)
@Target(AnnotationTarget.ANNOTATION_CLASS, AnnotationTarget.FUNCTION)
@Preview(name = "de 1x light", locale = "de", widthDp = 360, fontScale = 1f)
@Preview(name = "ru 1x dark", locale = "ru", widthDp = 360, fontScale = 1f, uiMode = Configuration.UI_MODE_NIGHT_YES)
@Preview(name = "de small 2x light", locale = "de", widthDp = 320, fontScale = 2f)
@Preview(name = "ru small 2x dark", locale = "ru", widthDp = 320, fontScale = 2f, uiMode = Configuration.UI_MODE_NIGHT_YES)
internal annotation class KitGalleryStress

/** A full screen, dialog or sheet in English at a fixed phone size. */
@Retention(AnnotationRetention.BINARY)
@Target(AnnotationTarget.ANNOTATION_CLASS, AnnotationTarget.FUNCTION)
@Preview(name = "1x light", widthDp = 360, heightDp = 720, fontScale = 1f)
@Preview(name = "1x dark", widthDp = 360, heightDp = 720, fontScale = 1f, uiMode = Configuration.UI_MODE_NIGHT_YES)
@Preview(name = "2x light", widthDp = 360, heightDp = 720, fontScale = 2f)
@Preview(name = "small 1x light", widthDp = 320, heightDp = 568, fontScale = 1f)
@Preview(name = "small 2x dark", widthDp = 320, heightDp = 568, fontScale = 2f, uiMode = Configuration.UI_MODE_NIGHT_YES)
internal annotation class KitScreens

/** A full screen, dialog or sheet with the long German and Russian words. */
@Retention(AnnotationRetention.BINARY)
@Target(AnnotationTarget.ANNOTATION_CLASS, AnnotationTarget.FUNCTION)
@Preview(name = "de 1x light", locale = "de", widthDp = 360, heightDp = 720, fontScale = 1f)
@Preview(name = "ru 1x dark", locale = "ru", widthDp = 360, heightDp = 720, fontScale = 1f, uiMode = Configuration.UI_MODE_NIGHT_YES)
@Preview(name = "de small 2x light", locale = "de", widthDp = 320, heightDp = 568, fontScale = 2f)
@Preview(name = "ru small 2x dark", locale = "ru", widthDp = 320, heightDp = 568, fontScale = 2f, uiMode = Configuration.UI_MODE_NIGHT_YES)
internal annotation class KitScreensStress

/**
 * A gallery for the room (docs/plans/ui-room.md): 360 and 411 wide at text 1x, 1.3x and 2x. 1x is Roomy,
 * 1.3x Snug and 2x Tight on both, so the tiers can be compared side by side.
 */
@Retention(AnnotationRetention.BINARY)
@Target(AnnotationTarget.ANNOTATION_CLASS, AnnotationTarget.FUNCTION)
@Preview(name = "360 1x", widthDp = 360, fontScale = 1f)
@Preview(name = "360 1.3x", widthDp = 360, fontScale = 1.3f)
@Preview(name = "360 2x", widthDp = 360, fontScale = 2f)
@Preview(name = "411 1.3x", widthDp = 411, fontScale = 1.3f)
@Preview(name = "411 2x dark", widthDp = 411, fontScale = 2f, uiMode = Configuration.UI_MODE_NIGHT_YES)
internal annotation class KitRoomGallery

/** A full screen for the room: the same widths and text sizes at a fixed phone height. */
@Retention(AnnotationRetention.BINARY)
@Target(AnnotationTarget.ANNOTATION_CLASS, AnnotationTarget.FUNCTION)
@Preview(name = "360 1x", widthDp = 360, heightDp = 720, fontScale = 1f)
@Preview(name = "360 1.3x", widthDp = 360, heightDp = 720, fontScale = 1.3f)
@Preview(name = "360 2x", widthDp = 360, heightDp = 720, fontScale = 2f)
@Preview(name = "411 1.3x", widthDp = 411, heightDp = 720, fontScale = 1.3f)
@Preview(name = "411 2x dark", widthDp = 411, heightDp = 720, fontScale = 2f, uiMode = Configuration.UI_MODE_NIGHT_YES)
internal annotation class KitRoomScreens

// ---- the sample theme and words ----

/** Picks the words for the preview's language: English, German or Russian. */
private class PvT(private val lang: String) {
    operator fun invoke(en: String, de: String, ru: String): String = when (lang) {
        "de" -> de
        "ru" -> ru
        else -> en
    }
}

/** A teal brand at hue 221. Page, card, edge, sub and the lifted bar come from [KitSurfaces.of]. */
private fun pvColors(dark: Boolean): KitColors {
    val primary = if (dark) Color(0xFF5CC3D6) else Color(0xFF0E5A6B)
    val s = KitSurfaces.of(hue = 221f, dark = dark, primary = primary)
    return if (dark) {
        KitColors(
            page = s.page,
            card = s.card,
            edge = s.edge,
            ink = Color(0xFFE8EEF0),
            sub = s.sub,
            primary = primary,
            onPrimary = Color(0xFF00323B),
            primaryInk = Color(0xFF7FD3E3),
            wash = Color(0xFF123B44),
            tileGlyph = Color(0xFF8EDCEA),
            outline = Color(0xFF8A989D),
            surfaceVariant = Color(0xFF2A3437),
            ok = Color(0xFF6FD39B),
            okWash = Color(0xFF16382A),
            warn = Color(0xFFF2B35A),
            warnWash = Color(0xFF3F3017),
            error = Color(0xFFFF8A80),
            onError = Color(0xFF3B0A06),
            barLifted = s.barLifted,
            scrim = KitScrim.Dark,
            dark = true,
        )
    } else {
        KitColors(
            page = s.page,
            card = s.card,
            edge = s.edge,
            ink = Color(0xFF12202B),
            sub = s.sub,
            primary = primary,
            onPrimary = Color.White,
            primaryInk = Color(0xFF0E5A6B),
            wash = Color(0xFFD7EEF2),
            tileGlyph = Color(0xFF0E5A6B),
            outline = Color(0xFF6B7A80),
            surfaceVariant = Color(0xFFE3E9EB),
            ok = Color(0xFF1B7A43),
            okWash = Color(0xFFDDF1E4),
            warn = Color(0xFF9A5B00),
            warnWash = Color(0xFFFBEBD0),
            error = Color(0xFFB3261E),
            onError = Color.White,
            barLifted = s.barLifted,
            scrim = KitScrim.Light,
            dark = false,
        )
    }
}

/** The theme every preview sits in: light or dark from the preview's uiMode, words from its locale. */
@Composable
private fun PvBox(fill: Boolean = false, content: @Composable (PvT) -> Unit) {
    val dark = isSystemInDarkTheme()
    val lang = LocalConfiguration.current.locales[0].language
    val t = remember(lang) { PvT(lang) }
    val colors = remember(dark) { pvColors(dark) }
    val strings = remember(t) {
        KitStrings(
            back = t("Back", "Zurück", "Назад"),
            close = t("Close", "Schließen", "Закрыть"),
            star = { n -> t("$n of 5 stars", "$n von 5 Sternen", "$n из 5 звезд") },
        )
    }
    KitTheme(colors = colors, strings = strings) {
        Box(
            Modifier
                .then(if (fill) Modifier.fillMaxSize() else Modifier.fillMaxWidth())
                .background(Kit.colors.page),
        ) { content(t) }
    }
}

/** A padded column for a gallery. */
@Composable
private fun PvStack(content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier.fillMaxWidth().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        content = content,
    )
}

/** A small grey line that names the state under it. */
@Composable
private fun PvCaption(text: String) {
    Text(text = text, style = Kit.type.subtitle, color = Kit.colors.sub)
}

/** A stand-in for a drawer button in the page bar's start slot. */
@Composable
private fun PvMenuButton() {
    TapBox(visible = 40.dp, shape = CircleShape, onClick = {}, label = "Menu") {
        Icon(KitIcons.chevron, contentDescription = null, modifier = Modifier.size(22.dp), tint = Kit.colors.ink)
    }
}

/** A stand-in for an app's mark: a rounded primary square with a tick. */
@Composable
private fun PvMark() {
    Box(
        Modifier.size(AboutMarkSize).clip(RoundedCornerShape(22.dp)).background(Kit.colors.primary),
        contentAlignment = Alignment.Center,
    ) {
        Icon(KitIcons.check, contentDescription = null, modifier = Modifier.size(48.dp), tint = Kit.colors.onPrimary)
    }
}

private fun pvLangs(): List<Lang> = listOf(
    Lang("en", "English", "English"),
    Lang("de", "Deutsch", "German"),
    Lang("ru", "Русский", "Russian"),
    Lang("bn", "বাংলা", "Bengali"),
    Lang("fr", "Français", "French"),
    Lang("es", "Español", "Spanish"),
    Lang("ja", "日本語", "Japanese"),
    Lang("pt", "Português", "Portuguese"),
    Lang("tr", "Türkçe", "Turkish"),
)

// ---- page bar, headings ----

@KitGallery
@KitGalleryStress
@Composable
private fun PageBarPreview() = PvBox { t ->
    val short = t("Settings", "Einstellungen", "Настройки")
    val long = t(
        "Notification and reminder settings for every app on this phone",
        "Benachrichtigungs- und Erinnerungseinstellungen für alle Apps auf diesem Telefon",
        "Настройки уведомлений и напоминаний для всех приложений на этом телефоне",
    )
    PvStack {
        PvCaption(t("Not lifted, back arrow", "Nicht angehoben, Zurück-Pfeil", "Не поднята, стрелка назад"))
        PageBar(title = short, onBack = {}, lifted = false)
        PvCaption(t("Lifted, with an action", "Angehoben, mit Aktion", "Поднята, с действием"))
        PageBar(
            title = short,
            onBack = {},
            lifted = true,
            actions = {
                TapBox(visible = 40.dp, shape = CircleShape, onClick = {}, label = t("Info", "Info", "Сведения")) {
                    Icon(KitIcons.info, contentDescription = null, modifier = Modifier.size(22.dp), tint = Kit.colors.ink)
                }
            },
        )
        PvCaption(t("Long title, no back arrow", "Langer Titel, ohne Pfeil", "Длинный заголовок, без стрелки"))
        PageBar(title = long, onBack = null, lifted = false)
        PvCaption(t("Own start item (a drawer button)", "Eigenes Startelement (Menüknopf)", "Свой элемент в начале (кнопка меню)"))
        PageBar(title = short, onBack = null, lifted = false, navigation = { PvMenuButton() })
        PvCaption(t("Long title, lifted, back and action", "Langer Titel, angehoben, Pfeil und Aktion", "Длинный заголовок, поднята, стрелка и действие"))
        PageBar(
            title = long,
            onBack = {},
            lifted = true,
            actions = {
                TapBox(visible = 40.dp, shape = CircleShape, onClick = {}, label = t("Info", "Info", "Сведения")) {
                    Icon(KitIcons.info, contentDescription = null, modifier = Modifier.size(22.dp), tint = Kit.colors.ink)
                }
            },
        )
    }
}

@KitGallery
@KitGalleryStress
@Composable
private fun SectionHeadingPreview() = PvBox { t ->
    Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
        SectionHeading(t("Appearance", "Darstellung", "Оформление"), first = true)
        PvCaption(t("The first heading has no gap above.", "Die erste Überschrift hat keinen Abstand oben.", "У первого заголовка нет отступа сверху."))
        SectionHeading(t("Notifications and reminders", "Benachrichtigungen und Erinnerungen", "Уведомления и напоминания"))
        SectionHeading(
            t(
                "Background synchronisation and backup settings",
                "Hintergrundsynchronisierungs- und Datensicherungseinstellungen",
                "Параметры фоновой синхронизации и резервного копирования",
            ),
        )
        VersionLine("v1.2.3")
    }
}

// ---- rows ----

@KitGallery
@Composable
private fun RowTrailingPreview() = PvBox { t ->
    UnderControlScope {
        PvStack {
            RowGroup {
                KitRow(
                    title = t("Plain row", "Einfache Zeile", "Простая строка"),
                    subtitle = t("Icon tile, no end item", "Symbol, ohne Endelement", "Значок, без элемента в конце"),
                    icon = KitIcons.info,
                )
                KitRow(
                    title = t("Row with a chevron", "Zeile mit Pfeil", "Строка со стрелкой"),
                    icon = KitIcons.info,
                    trailing = RowTrailing.Chevron,
                    onClick = {},
                )
                KitRow(
                    title = t("Switch on", "Schalter an", "Переключатель включён"),
                    subtitle = t("The whole row toggles", "Die ganze Zeile schaltet um", "Переключается вся строка"),
                    icon = KitIcons.check,
                    trailing = RowTrailing.Switch(checked = true, onChange = {}),
                )
                KitRow(
                    title = t("Switch off", "Schalter aus", "Переключатель выключен"),
                    icon = KitIcons.check,
                    trailing = RowTrailing.Switch(checked = false, onChange = {}),
                )
                KitRow(
                    title = t("Theme", "Design", "Тема"),
                    icon = KitIcons.info,
                    trailing = RowTrailing.Value(t("System", "System", "Системная")),
                    onClick = {},
                )
                KitRow(
                    title = t("Version", "Version", "Версия"),
                    icon = KitIcons.info,
                    trailing = RowTrailing.Value("1.2.3", chevron = false),
                )
                KitRow(
                    title = t("Status: ok", "Status: in Ordnung", "Статус: в порядке"),
                    icon = KitIcons.check,
                    trailing = RowTrailing.Status(t("All set", "Alles bereit", "Всё готово"), ChipTone.Ok),
                )
                KitRow(
                    title = t("Status: warn", "Status: Warnung", "Статус: внимание"),
                    icon = KitIcons.warning,
                    tone = TileTone.Warn,
                    trailing = RowTrailing.Status(t("To fix", "Zu beheben", "Исправить"), ChipTone.Warn),
                )
                KitRow(
                    title = t("Status: error", "Status: Fehler", "Статус: ошибка"),
                    icon = KitIcons.error,
                    trailing = RowTrailing.Status(t("Blocked", "Blockiert", "Заблокировано"), ChipTone.Error),
                )
                KitRow(
                    title = t("Status: neutral", "Status: neutral", "Статус: нейтральный"),
                    icon = KitIcons.info,
                    tone = TileTone.Neutral,
                    trailing = RowTrailing.Status(t("Off", "Aus", "Выкл."), ChipTone.Neutral),
                )
                KitRow(
                    title = t("Back up now", "Jetzt sichern", "Создать копию"),
                    subtitle = t("Last backup yesterday", "Letzte Sicherung gestern", "Последняя копия вчера"),
                    icon = KitIcons.updateDown,
                    trailing = RowTrailing.Pill(t("Back up", "Sichern", "Копия"), KitIcons.updateDown, {}),
                    onClick = {},
                )
                KitRow(
                    title = t("A Pro feature", "Eine Pro-Funktion", "Функция Pro"),
                    icon = KitIcons.crown,
                    tone = TileTone.Gold,
                    trailing = RowTrailing.ProTag({}),
                    onClick = {},
                )
                KitRow(
                    title = t("A Pro switch", "Ein Pro-Schalter", "Переключатель Pro"),
                    subtitle = t("The crown sits after the title", "Die Krone steht nach dem Titel", "Корона стоит после названия"),
                    icon = KitIcons.info,
                    pro = true,
                    trailing = RowTrailing.Switch(true, {}),
                )
                KitRow(
                    title = t("Downloading", "Wird heruntergeladen", "Загрузка"),
                    subtitle = t("45 percent", "45 Prozent", "45 процентов"),
                    icon = KitIcons.updateDown,
                    trailing = RowTrailing.Progress(45),
                )
                KitRow(
                    title = t("Downloading, size unknown", "Download, Größe unbekannt", "Загрузка, размер неизвестен"),
                    icon = KitIcons.updateDown,
                    trailing = RowTrailing.Progress(null),
                )
                KitRow(
                    title = t("Checking", "Wird geprüft", "Проверка"),
                    icon = KitIcons.info,
                    trailing = RowTrailing.Spinner,
                )
                KitRow(
                    title = t("Version 1.3.0", "Version 1.3.0", "Версия 1.3.0"),
                    subtitle = t("Ready to download", "Bereit zum Herunterladen", "Готово к загрузке"),
                    icon = KitIcons.updateDown,
                    titleTag = t("New", "Neu", "Новое"),
                    trailing = RowTrailing.Chevron,
                    onClick = {},
                )
                KitRow(
                    title = t("Disabled row", "Deaktivierte Zeile", "Недоступная строка"),
                    subtitle = t("45 percent opacity, no ripple", "45 Prozent Deckkraft, ohne Welle", "45 процентов непрозрачности, без волны"),
                    icon = KitIcons.info,
                    trailing = RowTrailing.Chevron,
                    enabled = false,
                    onClick = {},
                )
            }
        }
    }
}

@KitGallery
@KitGalleryStress
@Composable
private fun RowLongTextPreview() = PvBox { t ->
    val title = t(
        "Backup reminder notifications",
        "Benachrichtigungseinstellungen für Sicherungserinnerungen",
        "Предварительное уведомление о резервном копировании",
    )
    val sub = t(
        "Choose how often the app reminds you to back up your notes to this phone",
        "Lege fest, wie oft dich die App daran erinnert, deine Notizen auf diesem Telefon zu sichern",
        "Выберите, как часто приложение напоминает сохранять ваши заметки на этом телефоне",
    )
    UnderControlScope {
        PvStack {
            RowGroup {
                KitRow(title = title, subtitle = sub, icon = KitIcons.info)
                KitRow(title = title, subtitle = sub, icon = KitIcons.info, trailing = RowTrailing.Chevron, onClick = {})
                KitRow(title = title, subtitle = sub, icon = KitIcons.check, trailing = RowTrailing.Switch(true, {}))
                KitRow(
                    title = title,
                    subtitle = sub,
                    icon = KitIcons.info,
                    trailing = RowTrailing.Value(t("Every other week", "Alle zwei Wochen", "Раз в две недели")),
                    onClick = {},
                )
                KitRow(
                    title = title,
                    subtitle = sub,
                    icon = KitIcons.warning,
                    tone = TileTone.Warn,
                    trailing = RowTrailing.Status(
                        t("Needs your attention", "Erfordert deine Aufmerksamkeit", "Требует вашего внимания"),
                        ChipTone.Warn,
                    ),
                )
                KitRow(
                    title = title,
                    subtitle = sub,
                    icon = KitIcons.updateDown,
                    trailing = RowTrailing.Pill(t("Back up", "Sichern", "Копия"), KitIcons.updateDown, {}),
                    onClick = {},
                )
                KitRow(
                    title = title,
                    icon = KitIcons.crown,
                    tone = TileTone.Gold,
                    trailing = RowTrailing.ProTag({}),
                    titleTag = t("New", "Neu", "Новое"),
                    onClick = {},
                )
                KitRow(title = title, subtitle = sub, icon = KitIcons.updateDown, trailing = RowTrailing.Progress(70))
                KitRow(title = title, subtitle = sub, icon = KitIcons.updateDown, trailing = RowTrailing.Progress(null))
                KitRow(title = title, subtitle = sub, icon = KitIcons.info, trailing = RowTrailing.Spinner)
            }
        }
    }
}

@KitGallery
@KitGalleryStress
@Composable
private fun RowOptionsPreview() = PvBox { t ->
    val title = t("Quarterly report", "Quartalsbericht", "Квартальный отчёт")
    val query = t("port", "icht", "чёт")
    val highlighted = buildAnnotatedString {
        val at = title.indexOf(query, ignoreCase = true)
        if (at < 0) {
            append(title)
        } else {
            append(title.substring(0, at))
            withStyle(SpanStyle(fontWeight = FontWeight.ExtraBold, color = Kit.colors.primaryInk)) {
                append(title.substring(at, at + query.length))
            }
            append(title.substring(at + query.length))
        }
    }
    val userData = t(
        "Shared/Documents/2026/Reports/quarterly-report-final-version-with-all-the-comments.pdf",
        "Geteilt/Dokumente/2026/Berichte/quartalsbericht-endfassung-mit-allen-kommentaren.pdf",
        "Общие/Документы/2026/Отчёты/квартальный-отчёт-итоговая-версия-со-всеми-комментариями.pdf",
    )
    PvStack {
        PvCaption(t("Danger: error title and tile", "Gefahr: Titel und Kachel in Fehlerfarbe", "Опасность: заголовок и плитка цвета ошибки"))
        RowGroup {
            KitRow(
                title = t("Delete all notes", "Alle Notizen löschen", "Удалить все заметки"),
                subtitle = t("This cannot be undone", "Das lässt sich nicht rückgängig machen", "Это нельзя отменить"),
                icon = KitIcons.error,
                tone = TileTone.Danger,
                danger = true,
                onClick = {},
            )
        }
        PvCaption(t("An app icon, full tile (Image)", "Ein App-Symbol, volle Kachel (Bild)", "Значок приложения на всю плитку (картинка)"))
        RowGroup {
            KitRow(
                title = t("Demo", "Demo", "Demo"),
                subtitle = t("com.example.demo", "com.example.demo", "com.example.demo"),
                iconPainter = ColorPainter(Color(0xFFE08A3C)),
                tone = TileTone.Image,
                onClick = {},
            )
        }
        PvCaption(t("Highlighted title (a search match)", "Hervorgehobener Titel (Suchtreffer)", "Выделенный заголовок (совпадение поиска)"))
        RowGroup {
            KitRow(title = title, titleAnnotated = highlighted, icon = KitIcons.info, onClick = {})
        }
        PvCaption(t("User data subtitle cut to 1 line, then 2", "Untertitel aus Nutzerdaten auf 1 Zeile gekürzt, dann 2", "Подпись из данных пользователя: 1 строка, затем 2"))
        RowGroup {
            KitRow(title = title, subtitle = userData, subtitleDataLines = 1, icon = KitIcons.info, onClick = {})
            KitRow(title = title, subtitle = userData, subtitleDataLines = 2, icon = KitIcons.info, onClick = {})
        }
    }
}

@KitGallery
@Composable
private fun IconTilePreview() = PvBox { t ->
    PvStack {
        PvCaption(t("Accent, Warn, Gold, Neutral", "Akzent, Warnung, Gold, Neutral", "Акцент, внимание, золото, нейтральный"))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            IconTile(KitIcons.info, TileTone.Accent)
            IconTile(KitIcons.warning, TileTone.Warn)
            IconTile(KitIcons.crown, TileTone.Gold)
            IconTile(KitIcons.check, TileTone.Neutral)
            IconTile(KitIcons.crown, TileTone.Gold, size = 48.dp)
        }
        PvCaption(t("Danger, Image (an app icon, full tile)", "Gefahr, Bild (App-Symbol, volle Kachel)", "Опасность, картинка (значок приложения на всю плитку)"))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            IconTile(KitIcons.error, TileTone.Danger)
            IconTile(KitIcons.restart, TileTone.Danger)
            IconTile(ColorPainter(Color(0xFFE08A3C)), TileTone.Image)
        }
    }
}

/** A list page with a drawer button in the bar and a footer pinned under the list. */
@KitScreens
@KitScreensStress
@Composable
private fun KitScreenFooterPreview() = PvBox(fill = true) { t ->
    UnderControlScope {
        KitScreen(
            title = t("Backups", "Sicherungen", "Резервные копии"),
            onBack = null,
            navigation = { PvMenuButton() },
            footer = {
                ButtonPair(
                    main = ButtonSpec(t("Back up now", "Jetzt sichern", "Создать копию"), {}, ButtonKind.Main),
                    quiet = null,
                    big = true,
                )
            },
        ) {
            item { SectionHeading(t("Saved copies", "Gespeicherte Kopien", "Сохранённые копии"), first = true) }
            items(14) { i ->
                Box(Modifier.padding(bottom = 8.dp)) {
                    KitRow(
                        title = t("Copy $i", "Kopie $i", "Копия $i"),
                        subtitle = t("Yesterday", "Gestern", "Вчера"),
                        icon = KitIcons.updateDown,
                        onClick = {},
                    )
                }
            }
        }
    }
}

/** A settings screen: where several switch rows with long titles flip every control under its text at big text. */
@KitScreens
@KitScreensStress
@Composable
private fun UnderControlScreenPreview() = PvBox(fill = true) { t ->
    UnderControlScope {
        KitScreen(title = t("Settings", "Einstellungen", "Настройки"), onBack = {}) {
            item { SectionHeading(t("Notifications", "Benachrichtigungen", "Уведомления"), first = true) }
            item {
                RowGroup {
                    KitRow(
                        title = t("Daily reminder", "Tägliche Erinnerung", "Ежедневное напоминание"),
                        subtitle = t("At nine in the morning", "Um neun Uhr morgens", "В девять утра"),
                        icon = KitIcons.info,
                        trailing = RowTrailing.Switch(true, {}),
                    )
                    KitRow(
                        title = t(
                            "Background synchronisation",
                            "Hintergrundsynchronisierung",
                            "Фоновая синхронизация",
                        ),
                        icon = KitIcons.restart,
                        trailing = RowTrailing.Switch(false, {}),
                    )
                    KitRow(
                        title = t("Reminder sound", "Erinnerungston", "Звук напоминания"),
                        icon = KitIcons.info,
                        trailing = RowTrailing.Value(t("Default", "Standard", "По умолчанию")),
                        onClick = {},
                    )
                }
            }
            item { SectionHeading(t("Backup", "Sicherung", "Резервные копии")) }
            item {
                RowGroup {
                    KitRow(
                        title = t("Back up now", "Jetzt sichern", "Создать копию"),
                        icon = KitIcons.updateDown,
                        trailing = RowTrailing.Pill(t("Back up", "Sichern", "Копия"), null, {}),
                        onClick = {},
                    )
                    KitRow(
                        title = t("Automatic backup", "Automatische Sicherung", "Автоматическое копирование"),
                        icon = KitIcons.updateDown,
                        trailing = RowTrailing.Status(t("All set", "Alles bereit", "Всё готово"), ChipTone.Ok),
                    )
                }
            }
            item { VersionLine("v1.2.3") }
        }
    }
}

// ---- buttons, chips, notes ----

@KitGallery
@KitGalleryStress
@Composable
private fun ButtonsPreview() = PvBox { t ->
    val save = t("Save", "Speichern", "Сохранить")
    PvStack {
        PvCaption("KitButton: Main, Quiet, Tonal, Danger, Outline")
        KitButton(label = save, onClick = {}, kind = ButtonKind.Main)
        KitButton(label = t("Cancel", "Abbrechen", "Отмена"), onClick = {}, kind = ButtonKind.Quiet)
        KitButton(label = t("Learn more", "Mehr erfahren", "Подробнее"), onClick = {}, kind = ButtonKind.Tonal)
        KitButton(label = t("Delete", "Löschen", "Удалить"), onClick = {}, kind = ButtonKind.Danger)
        KitButton(label = t("Not now", "Nicht jetzt", "Не сейчас"), onClick = {}, kind = ButtonKind.Outline)
        PvCaption(t("With icon, big, loading, disabled", "Mit Symbol, groß, lädt, deaktiviert", "Со значком, большая, загрузка, недоступна"))
        KitButton(label = t("Back up", "Sichern", "Копия"), onClick = {}, icon = KitIcons.updateDown)
        KitButton(label = save, onClick = {}, big = true, fullWidth = true)
        KitButton(label = t("Saving", "Wird gespeichert", "Сохранение"), onClick = {}, loading = true, fullWidth = true)
        KitButton(label = save, onClick = {}, enabled = false, fullWidth = true)
        KitButton(label = t("Cancel", "Abbrechen", "Отмена"), onClick = {}, kind = ButtonKind.Outline, enabled = false, fullWidth = true)
        PvCaption(t("Long label wraps", "Langes Label bricht um", "Длинная подпись переносится"))
        KitButton(
            label = t(
                "Allow notification access in system settings",
                "Benachrichtigungszugriff in den Systemeinstellungen erlauben",
                "Разрешить доступ к уведомлениям в системных настройках",
            ),
            onClick = {},
            icon = KitIcons.info,
            fullWidth = true,
        )
        PvCaption("Pill")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Pill(label = t("Update", "Aktualisieren", "Обновить"), onClick = {}, icon = KitIcons.updateDown)
            Pill(label = t("Restart", "Neustart", "Перезапуск"), onClick = {})
            Pill(label = t("Off", "Aus", "Выкл."), onClick = {}, enabled = false)
        }
        PvCaption(t("Pill kinds: Main, Tonal, Quiet", "Pill-Arten: Haupt, Getönt, Leise", "Виды кнопки-таблетки: основная, тональная, тихая"))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Pill(label = t("Back up", "Sichern", "Копия"), onClick = {}, kind = PillKind.Main)
            Pill(label = t("Back up", "Sichern", "Копия"), onClick = {}, kind = PillKind.Tonal)
            Pill(label = t("Back up", "Sichern", "Копия"), onClick = {}, kind = PillKind.Quiet)
            Pill(label = t("Back up", "Sichern", "Копия"), onClick = {}, kind = PillKind.Quiet, enabled = false)
        }
    }
}

@KitGallery
@KitGalleryStress
@Composable
private fun ButtonPairPreview() = PvBox { t ->
    val save = t("Save", "Speichern", "Сохранить")
    val cancel = t("Cancel", "Abbrechen", "Отмена")
    val longMain = t(
        "Allow notification access",
        "Benachrichtigungszugriff erlauben",
        "Разрешить доступ к уведомлениям",
    )
    val longQuiet = t("Maybe later, thank you", "Vielleicht später, danke", "Возможно, позже, спасибо")
    PvStack {
        PvCaption(t("Side by side when the labels fit", "Nebeneinander, wenn die Labels passen", "Рядом, если подписи помещаются"))
        ButtonPair(
            main = ButtonSpec(save, {}, ButtonKind.Main),
            quiet = ButtonSpec(cancel, {}, ButtonKind.Quiet),
        )
        PvCaption(t("Stacked, main on top, when a label needs 2 lines", "Gestapelt, Hauptaktion oben, wenn ein Label 2 Zeilen braucht", "Друг под другом, главная сверху, если подписи нужно 2 строки"))
        ButtonPair(
            main = ButtonSpec(longMain, {}, ButtonKind.Main),
            quiet = ButtonSpec(longQuiet, {}, ButtonKind.Quiet),
        )
        PvCaption(t("Three answers", "Drei Antworten", "Три ответа"))
        ButtonPair(
            main = ButtonSpec(save, {}, ButtonKind.Main),
            extra = ButtonSpec(t("Discard", "Verwerfen", "Отбросить"), {}, ButtonKind.Danger),
            quiet = ButtonSpec(cancel, {}, ButtonKind.Quiet),
        )
        PvCaption(t("No main", "Ohne Hauptaktion", "Без главной"))
        ButtonPair(
            main = null,
            extra = ButtonSpec(t("Never", "Nie", "Никогда"), {}, ButtonKind.Quiet),
            quiet = ButtonSpec(t("Not now", "Nicht jetzt", "Не сейчас"), {}, ButtonKind.Quiet),
        )
        PvCaption(t("One button alone", "Ein Button allein", "Одна кнопка"))
        ButtonPair(main = ButtonSpec(save, {}, ButtonKind.Main), quiet = null)
        PvCaption(t("Big: 52 high pills (a page footer)", "Groß: 52 hohe Pills (Seitenfuß)", "Большие: таблетки высотой 52 (низ страницы)"))
        ButtonPair(
            main = ButtonSpec(save, {}, ButtonKind.Main),
            quiet = ButtonSpec(cancel, {}, ButtonKind.Quiet),
            big = true,
        )
        PvCaption(t("Round: 48 high pills", "Rund: 48 hohe Pills", "Круглые: таблетки высотой 48"))
        ButtonPair(
            main = ButtonSpec(save, {}, ButtonKind.Main),
            quiet = ButtonSpec(cancel, {}, ButtonKind.Quiet),
            round = true,
        )
    }
}

@KitGallery
@KitGalleryStress
@Composable
private fun ChipsPreview() = PvBox { t ->
    PvStack {
        PvCaption("StatusChip")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StatusChip(t("All set", "Alles bereit", "Всё готово"), ChipTone.Ok)
            StatusChip(t("To fix", "Zu beheben", "Исправить"), ChipTone.Warn)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StatusChip(t("Blocked", "Blockiert", "Заблокировано"), ChipTone.Error)
            StatusChip(t("Off", "Aus", "Выкл."), ChipTone.Neutral)
        }
        StatusChip(
            t("Needs your attention before you go on", "Erfordert deine Aufmerksamkeit, bevor du weitermachst", "Требует вашего внимания, прежде чем продолжить"),
            ChipTone.Warn,
        )
        PvCaption("ChoiceChip")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            ChoiceChip(label = t("Daily", "Täglich", "Ежедневно"), selected = true, onClick = {})
            ChoiceChip(label = t("Weekly", "Wöchentlich", "Еженедельно"), selected = false, onClick = {})
        }
        ChoiceChip(
            label = t("Every other week", "Alle zwei Wochen im Wechsel", "Раз в две недели по очереди"),
            selected = false,
            onClick = {},
        )
        PvCaption("Pro: ProCrown, ProTag, OwnedChip")
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            ProCrown(size = 24.dp)
            ProCrown(size = 32.dp, turned = true)
            ProTag(onClick = {})
            OwnedChip(t("Lifetime", "Lebenslang", "Навсегда"))
            OwnedChip(t("Monthly", "Monatlich", "Ежемесячно"))
        }
    }
}

@KitGallery
@KitGalleryStress
@Composable
private fun InlineNotePreview() = PvBox { t ->
    PvStack {
        InlineNote(t("Your notes stay on this phone.", "Deine Notizen bleiben auf diesem Telefon.", "Ваши заметки остаются на этом телефоне."), NoteTone.Info)
        InlineNote(t("Battery saver may delay reminders.", "Der Energiesparmodus kann Erinnerungen verzögern.", "Режим экономии заряда может задерживать напоминания."), NoteTone.Warn)
        InlineNote(t("The backup could not be saved.", "Die Sicherung konnte nicht gespeichert werden.", "Не удалось сохранить резервную копию."), NoteTone.Error)
        InlineNote(t("Backup saved.", "Sicherung gespeichert.", "Копия сохранена."), NoteTone.Ok)
        InlineNote(t("Nothing to restore.", "Nichts wiederherzustellen.", "Нечего восстанавливать."), NoteTone.Quiet)
        InlineNote(
            t(
                "Reminders for notes in a locked folder arrive without the note text, so nobody reads it over your shoulder.",
                "Erinnerungen für Notizen in einem gesperrten Ordner erscheinen ohne den Notiztext, damit niemand mitliest.",
                "Напоминания о заметках в защищённой папке приходят без текста заметки, чтобы никто не прочитал его через плечо.",
            ),
            NoteTone.Info,
        )
        InlineIconText(
            text = t("Icon inline before the first word", "Symbol vor dem ersten Wort", "Значок перед первым словом"),
            icon = KitIcons.starFilled,
            style = Kit.type.subtitle,
            color = Kit.colors.ink,
            iconTint = Kit.colors.primaryInk,
        )
    }
}

@KitRoomGallery
@KitGalleryStress
@Composable
private fun InlineWarnPreview() = PvBox { t ->
    // 16 apart: two tappable lines both reach out (see KitInlineWarn).
    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        KitInlineWarn(
            text = t("May start a few minutes late. Tap to fix", "Startet eventuell ein paar Minuten zu spät. Zum Beheben tippen", "Может начаться на несколько минут позже. Нажмите, чтобы исправить"),
            onClick = {},
        )
        KitInlineWarn(
            text = t(
                "Forwarding is paused on this phone. Tap to see what is sent and turn it on.",
                "Die Weiterleitung ist auf diesem Telefon pausiert. Tippe, um zu sehen, was gesendet wird, und schalte sie ein.",
                "Пересылка на этом телефоне приостановлена. Нажмите, чтобы увидеть, что отправляется, и включить её.",
            ),
            onClick = {},
        )
        KitInlineWarn(
            text = t("Rings silently until you allow sound.", "Klingelt lautlos, bis du Ton erlaubst.", "Звонит беззвучно, пока вы не разрешите звук."),
            action = KitInlineAction(t("Allow", "Erlauben", "Разрешить"), KitIcons.check) {},
        )
        KitInlineWarn(
            text = t("The backup could not be saved.", "Die Sicherung konnte nicht gespeichert werden.", "Не удалось сохранить резервную копию."),
            tone = NoteTone.Error,
            onClick = {},
        )
        KitInlineWarn(
            text = t("Battery saver may delay reminders.", "Der Energiesparmodus kann Erinnerungen verzögern.", "Режим экономии заряда может задерживать напоминания."),
        )
        KitInlineWarn(
            text = t("Also on at this time: Work hours", "Auch zu dieser Zeit aktiv: Arbeitszeit", "В это же время включено: Рабочие часы"),
            tone = NoteTone.Info,
            expanded = false,
            onClick = {},
        )
        KitInlineWarn(
            text = t("Also on at this time: Work hours", "Auch zu dieser Zeit aktiv: Arbeitszeit", "В это же время включено: Рабочие часы"),
            tone = NoteTone.Info,
            expanded = true,
            onClick = {},
        )
    }
}

// ---- dialogs and sheets ----

@KitScreens
@KitScreensStress
@Composable
private fun DialogPlainPreview() = PvBox(fill = true) { t ->
    KitDialog(
        onDismiss = {},
        title = t("Delete this backup?", "Diese Sicherung löschen?", "Удалить эту копию?"),
        body = t(
            "The backup is removed from this phone. Your notes stay as they are.",
            "Die Sicherung wird von diesem Telefon entfernt. Deine Notizen bleiben unverändert erhalten.",
            "Копия будет удалена с этого телефона. Ваши заметки останутся без изменений.",
        ),
        buttons = DialogButtons(
            main = ButtonSpec(t("Delete", "Löschen", "Удалить"), {}, ButtonKind.Danger),
            quiet = ButtonSpec(t("Cancel", "Abbrechen", "Отмена"), {}, ButtonKind.Quiet),
        ),
    )
}

@KitScreens
@KitScreensStress
@Composable
private fun DialogCenteredPreview() = PvBox(fill = true) { t ->
    KitDialog(
        onDismiss = {},
        title = t("Backup finished", "Sicherung abgeschlossen", "Копирование завершено"),
        body = t(
            "Your notes are saved in the folder you chose.",
            "Deine Notizen sind im gewählten Ordner gespeichert.",
            "Ваши заметки сохранены в выбранной папке.",
        ),
        centered = true,
        content = {
            InlineNote(
                text = t("12 notes, 3 pictures", "12 Notizen, 3 Bilder", "12 заметок, 3 картинки"),
                tone = NoteTone.Ok,
            )
        },
        buttons = DialogButtons(
            main = ButtonSpec(t("Done", "Fertig", "Готово"), {}, ButtonKind.Main),
            quiet = null,
        ),
    )
}

@KitScreens
@KitScreensStress
@Composable
private fun DialogThreeAnswersPreview() = PvBox(fill = true) { t ->
    KitDialog(
        onDismiss = {},
        title = t("Leave without saving?", "Ohne Speichern verlassen?", "Выйти без сохранения?"),
        body = t(
            "You changed the reminder settings. Save them before you go.",
            "Du hast die Erinnerungseinstellungen geändert. Speichere sie, bevor du gehst.",
            "Вы изменили настройки напоминаний. Сохраните их, прежде чем уйти.",
        ),
        dismissOnOutside = false,
        buttons = DialogButtons(
            main = ButtonSpec(t("Save changes", "Änderungen speichern", "Сохранить изменения"), {}, ButtonKind.Main),
            extra = ButtonSpec(t("Discard", "Verwerfen", "Отбросить"), {}, ButtonKind.Danger),
            quiet = ButtonSpec(t("Keep editing", "Weiter bearbeiten", "Продолжить правку"), {}, ButtonKind.Quiet),
        ),
    )
}

@KitGallery
@KitGalleryStress
@Composable
private fun PickerRowPreview() = PvBox { t ->
    PvStack {
        SearchField(value = "", onChange = {}, placeholder = t("Search", "Suchen", "Поиск"))
        PickerRow(title = t("Chime", "Glockenspiel", "Перезвон"), chosen = true, onClick = {})
        PickerRow(
            title = t("Gentle morning", "Sanfter Morgen", "Тихое утро"),
            subtitle = t("Soft and slow", "Weich und langsam", "Мягко и медленно"),
            chosen = false,
            onClick = {},
        )
        PickerRow(
            title = t(
                "Geschwindigkeitsbegrenzung warning tone",
                "Geschwindigkeitsbegrenzungswarnton für unterwegs",
                "Предупредительный сигнал ограничения скорости",
            ),
            subtitle = t(
                "A long name and a long note under it, to see the tick stay on the first line",
                "Ein langer Name und eine lange Notiz darunter, damit man sieht, wie das Häkchen in der ersten Zeile bleibt",
                "Длинное название и длинная заметка под ним, чтобы увидеть, как галочка остаётся у первой строки",
            ),
            chosen = true,
            onClick = {},
        )
        PvCaption(t("With an app icon and a play button", "Mit App-Symbol und Wiedergabeknopf", "Со значком приложения и кнопкой воспроизведения"))
        PickerRow(
            title = t("Chime", "Glockenspiel", "Перезвон"),
            subtitle = t("Soft and slow", "Weich und langsam", "Мягко и медленно"),
            chosen = false,
            onClick = {},
            leading = { IconTile(ColorPainter(Color(0xFFE08A3C)), TileTone.Image) },
            trailing = { PvMenuButton() },
        )
        PickerRow(
            title = t(
                "Geschwindigkeitsbegrenzung warning tone",
                "Geschwindigkeitsbegrenzungswarnton für unterwegs",
                "Предупредительный сигнал ограничения скорости",
            ),
            subtitle = t(
                "A long name and a long note under it, to see icon, button and tick stay on the first line",
                "Ein langer Name und eine lange Notiz darunter, damit man sieht, wie Symbol, Knopf und Häkchen in der ersten Zeile bleiben",
                "Длинное название и длинная заметка под ним, чтобы увидеть, как значок, кнопка и галочка остаются у первой строки",
            ),
            chosen = true,
            onClick = {},
            leading = { IconTile(ColorPainter(Color(0xFFE08A3C)), TileTone.Image) },
            trailing = { PvMenuButton() },
        )
    }
}

@KitScreens
@KitScreensStress
@Composable
private fun KitSheetFooterPreview() = PvBox(fill = true) { t ->
    KitSheet(
        onDismiss = {},
        title = t("Choose a sound", "Ton wählen", "Выберите звук"),
        footer = {
            ButtonPair(
                main = ButtonSpec(t("Save", "Speichern", "Сохранить"), {}, ButtonKind.Main),
                quiet = ButtonSpec(t("Cancel", "Abbrechen", "Отмена"), {}, ButtonKind.Quiet),
                big = true,
            )
        },
    ) {
        items(12) { i ->
            PickerRow(
                title = t("Sound $i", "Ton $i", "Звук $i"),
                chosen = i == 1,
                onClick = {},
            )
        }
    }
}

@KitScreens
@KitScreensStress
@Composable
private fun KitSheetPreview() = PvBox(fill = true) { t ->
    KitSheet(
        onDismiss = {},
        title = t("Choose a sound", "Ton wählen", "Выберите звук"),
        search = SheetSearch(value = "", onChange = {}, placeholder = t("Search", "Suchen", "Поиск")),
    ) {
        item {
            PickerRow(title = t("Chime", "Glockenspiel", "Перезвон"), chosen = true, onClick = {})
        }
        item {
            PickerRow(
                title = t("Gentle morning", "Sanfter Morgen", "Тихое утро"),
                subtitle = t("Soft and slow", "Weich und langsam", "Мягко и медленно"),
                chosen = false,
                onClick = {},
            )
        }
        item {
            PickerRow(
                title = t("Benachrichtigungston", "Benachrichtigungston", "Уведомление"),
                subtitle = t("The default sound", "Der Standardton", "Звук по умолчанию"),
                chosen = false,
                onClick = {},
            )
        }
    }
}

@KitScreens
@KitScreensStress
@Composable
private fun LanguageSheetPreview() = PvBox(fill = true) { t ->
    LanguageSheet(
        langs = pvLangs(),
        chosenCode = "de",
        phoneLabel = t("Phone language", "Sprache des Telefons", "Язык телефона"),
        searchLabel = t("Search languages", "Sprachen suchen", "Поиск языков"),
        title = t("Language", "Sprache", "Язык"),
        onPick = {},
        onDismiss = {},
        phoneSubtitle = t("English", "Englisch", "Английский"),
        noMatch = { q -> t("No language matches \"$q\".", "Keine Sprache passt zu \"$q\".", "Нет языка, подходящего к \"$q\".") },
    )
}

// ---- theme card ----

@KitGallery
@KitGalleryStress
@Composable
private fun ThemeCardPreview() = PvBox { t ->
    val labels = ThemeLabels(
        system = t("System", "System", "Системная"),
        light = t("Light", "Hell", "Светлая"),
        dark = t("Dark", "Dunkel", "Тёмная"),
        title = t("Theme", "Design", "Тема"),
    )
    val swatches = listOf(
        Swatch(Color(0xFF0E5A6B), locked = false, label = "Teal"),
        Swatch(Color(0xFFB4501E), locked = true, label = "Orange"),
        Swatch(Color(0xFF6A4BB5), locked = true, label = "Purple"),
        Swatch(Color(0xFF2E7D32), locked = true, label = "Green"),
        Swatch(Color(0xFFC2185B), locked = true, label = "Pink"),
    )
    PvStack {
        PvCaption(t("System chosen, no colours", "System gewählt, ohne Farben", "Выбрана системная, без цветов"))
        ThemeCard(mode = ThemeMode.System, onMode = {}, labels = labels.copy(title = null))
        PvCaption(t("Dark chosen, with the colour row", "Dunkel gewählt, mit Farbzeile", "Выбрана тёмная, с рядом цветов"))
        ThemeCard(mode = ThemeMode.Dark, onMode = {}, labels = labels, swatches = swatches, chosenSwatch = 0)
    }
}

// ---- rating ----

@KitGallery
@Composable
private fun RatingStarsPreview() = PvBox { t ->
    PvStack {
        PvCaption(t("At rest: five hollow stars", "In Ruhe: fünf leere Sterne", "В покое: пять пустых звёзд"))
        RatingStars(onRated = {})
        PvCaption(t("Larger, as on the About page", "Größer, wie auf der Info-Seite", "Крупнее, как на странице О приложении"))
        RatingStars(onRated = {}, size = 36.dp)
    }
}

@KitScreens
@KitScreensStress
@Composable
private fun ReviewFallbackDialogPreview() = PvBox(fill = true) { t ->
    ReviewFallbackDialog(
        title = t("Enjoying Demo?", "Gefällt dir Demo?", "Нравится Demo?"),
        body = t("Tap a star to rate it.", "Tippe auf einen Stern, um zu bewerten.", "Нажмите на звезду, чтобы оценить."),
        neverLabel = t("Never", "Nie", "Никогда"),
        notNowLabel = t("Not now", "Nicht jetzt", "Не сейчас"),
        onRated = {},
        onNever = {},
        onNotNow = {},
        onDismiss = {},
    )
}

@KitScreens
@KitScreensStress
@Composable
private fun FeedbackAskDialogPreview() = PvBox(fill = true) { t ->
    FeedbackAskDialog(
        title = t("Tell us what could be better", "Sag uns, was besser sein könnte", "Расскажите, что можно улучшить"),
        body = t(
            "Your note goes straight to the maker by email.",
            "Deine Nachricht geht per E-Mail direkt an den Entwickler.",
            "Ваше сообщение уйдёт автору напрямую по электронной почте.",
        ),
        sendLabel = t("Send feedback", "Feedback senden", "Отправить отзыв"),
        neverLabel = t("Never", "Nie", "Никогда"),
        notNowLabel = t("Not now", "Nicht jetzt", "Не сейчас"),
        onSend = {},
        onNotNow = {},
        onNever = {},
        onDismiss = {},
    )
}

@KitScreens
@KitScreensStress
@Composable
private fun FeedbackAskDialogNoNeverPreview() = PvBox(fill = true) { t ->
    FeedbackAskDialog(
        title = t("Tell us what could be better", "Sag uns, was besser sein könnte", "Расскажите, что можно улучшить"),
        body = t(
            "Your note goes straight to the maker by email.",
            "Deine Nachricht geht per E-Mail direkt an den Entwickler.",
            "Ваше сообщение уйдёт автору напрямую по электронной почте.",
        ),
        sendLabel = t("Send feedback", "Feedback senden", "Отправить отзыв"),
        neverLabel = null,
        notNowLabel = t("Not now", "Nicht jetzt", "Не сейчас"),
        onSend = {},
        onNotNow = {},
        onNever = null,
        onDismiss = {},
    )
}

// ---- about ----

@KitScreens
@KitScreensStress
@Composable
private fun AboutScreenPreview() = PvBox(fill = true) { t -> PvAbout(t, navigation = null) }

/** About as a drawer page: the menu button in the bar's start slot instead of the back arrow. */
@KitScreens
@Composable
private fun AboutScreenDrawerPreview() = PvBox(fill = true) { t ->
    PvAbout(t, navigation = { PvMenuButton() })
}

/** About with a block of the app's own between the rating and the studio. */
@KitScreens
@KitScreensStress
@Composable
private fun AboutScreenExtraPreview() = PvBox(fill = true) { t ->
    PvAbout(t, navigation = null) {
        Text(
            text = t("A block of the app's own", "Ein eigener Block der App", "Собственный блок приложения"),
            style = Kit.type.cardTitle.kitText(),
            color = Kit.colors.ink,
            textAlign = TextAlign.Center,
        )
    }
}

@Composable
private fun PvAbout(
    t: PvT,
    navigation: (@Composable () -> Unit)?,
    extra: (@Composable ColumnScope.() -> Unit)? = null,
) {
    AboutScreen(
        app = AboutApp(
            name = "Demo",
            version = "v1.2.3",
            mark = { PvMark() },
            line = t(
                "Quick notes that stay on your phone.",
                "Schnelle Notizen, die auf deinem Telefon bleiben.",
                "Быстрые заметки, которые остаются на вашем телефоне.",
            ),
        ),
        rating = AboutRating(
            question = t("Enjoying Demo?", "Gefällt dir Demo?", "Нравится Demo?"),
            onRated = {},
        ),
        studio = AboutStudio(
            makerName = "Sample Studio",
            makerRole = t("Maker of this app", "Entwickler dieser App", "Автор приложения"),
            photo = ColorPainter(Color(0xFF8A9BA0)),
            ask = t(
                "Need an app built for your own idea? Tell us about it.",
                "Brauchst du eine App für deine eigene Idee? Erzähl uns davon.",
                "Нужно приложение для вашей идеи? Расскажите о ней.",
            ),
            startProject = t("Start a project", "Projekt starten", "Начать проект"),
            onStartProject = {},
            website = t("Visit our website", "Unsere Website besuchen", "Открыть наш сайт"),
            onWebsite = {},
            moreApps = t("More apps", "Weitere Apps", "Другие приложения"),
            onMoreApps = {},
            playMark = null,
            onMaker = {},
        ),
        footer = AboutFooter(
            links = listOf(
                t("Privacy", "Datenschutzerklärung", "Конфиденциальность") to {},
                t("Terms", "Nutzungsbedingungen", "Условия использования") to {},
            ),
            note = t("Made with care. All rights reserved.", "Mit Sorgfalt gemacht. Alle Rechte vorbehalten.", "Сделано с заботой. Все права защищены."),
        ),
        title = t("About", "Über die App", "О приложении"),
        onBack = if (navigation == null) ({}) else null,
        extra = extra,
        navigation = navigation,
    )
}

// ---- update ----

@Composable
private fun pvUpdateRowLabels(t: PvT) = UpdateRowLabels(
    version = { v -> t("Version $v", "Version $v", "Версия $v") },
    newTag = t("New", "Neu", "Новое"),
    readyToDownload = t("Ready to download", "Bereit zum Herunterladen", "Готово к загрузке"),
    downloading = t("Downloading...", "Wird heruntergeladen...", "Загрузка..."),
    restartToFinish = t("Restart to finish updating", "Neu starten, um das Update abzuschließen", "Перезапустите, чтобы завершить обновление"),
    update = t("Update", "Aktualisieren", "Обновить"),
    restart = t("Restart", "Neustart", "Перезапуск"),
    versionUnknown = t("Update available", "Update verfügbar", "Доступно обновление"),
    readyToDownloadUnknown = t(
        "A new version is ready to download",
        "Eine neue Version steht zum Herunterladen bereit",
        "Новая версия готова к загрузке",
    ),
)

@KitGallery
@KitGalleryStress
@Composable
private fun UpdateIconPreview() = PvBox { t ->
    val label = t("Update", "Aktualisieren", "Обновить")
    val note = t("Downloading...", "Wird heruntergeladen...", "Загрузка...")
    PvStack {
        PvCaption(t("Waiting: glyph with a dot", "Wartet: Symbol mit Punkt", "Ожидание: значок с точкой"))
        PageBar(
            title = "Demo",
            onBack = null,
            lifted = false,
            actions = { UpdateIcon(state = UpdateUi.Waiting("1.3.0"), onClick = {}, label = label) },
        )
        PvCaption(t("Downloading 45 percent, with its note", "Lädt, 45 Prozent, mit Hinweis", "Загрузка 45 процентов, с пояснением"))
        PageBar(
            title = "Demo",
            onBack = null,
            lifted = false,
            actions = { UpdateIcon(state = UpdateUi.Downloading(45), onClick = {}, label = label, note = note) },
        )
        PvCaption(t("Downloading, size unknown", "Lädt, Größe unbekannt", "Загрузка, размер неизвестен"))
        PageBar(
            title = "Demo",
            onBack = null,
            lifted = false,
            actions = { UpdateIcon(state = UpdateUi.Downloading(null), onClick = {}, label = label) },
        )
        PvCaption(t("Ready: restart glyph", "Bereit: Neustart-Symbol", "Готово: значок перезапуска"))
        PageBar(
            title = "Demo",
            onBack = null,
            lifted = false,
            actions = { UpdateIcon(state = UpdateUi.Ready, onClick = {}, label = label) },
        )
        PvCaption(t("The note on its own", "Der Hinweis allein", "Пояснение отдельно"))
        UpdateNote(note)
    }
}

@KitGallery
@KitGalleryStress
@Composable
private fun UpdateRowPreview() = PvBox { t ->
    val labels = pvUpdateRowLabels(t)
    UnderControlScope {
        PvStack {
            RowGroup {
                UpdateRow(UpdateUi.Waiting("1.3.0"), labels, onUpdate = {}, onRestart = {})
                UpdateRow(UpdateUi.Waiting(null), labels, onUpdate = {}, onRestart = {})
                UpdateRow(UpdateUi.Downloading(45), labels, onUpdate = {}, onRestart = {}, version = "1.3.0")
                UpdateRow(UpdateUi.Downloading(null), labels, onUpdate = {}, onRestart = {}, version = "1.3.0")
                UpdateRow(UpdateUi.Ready, labels, onUpdate = {}, onRestart = {}, version = "1.3.0")
            }
        }
    }
}

@KitScreens
@KitScreensStress
@Composable
private fun RestartDialogPreview() = PvBox(fill = true) { t ->
    RestartDialog(
        appName = "Demo",
        version = "1.3.0",
        labels = RestartDialogLabels(
            title = t("Restart to update?", "Zum Aktualisieren neu starten?", "Перезапустить для обновления?"),
            body = { app, v ->
                val ver = v ?: ""
                t(
                    "Version $ver is ready. $app restarts in a few seconds.",
                    "Version $ver ist bereit. $app startet in wenigen Sekunden neu.",
                    "Версия $ver готова. $app перезапустится через несколько секунд.",
                )
            },
            later = t("Later", "Später", "Позже"),
            restart = t("Restart", "Neustart", "Перезапуск"),
        ),
        onLater = {},
        onRestart = {},
    )
}

internal class KitPreviewRequiredStates : PreviewParameterProvider<RequiredUi> {
    override val values: Sequence<RequiredUi> = sequenceOf(
        RequiredUi.Start,
        RequiredUi.Starting,
        RequiredUi.Downloading(45),
        RequiredUi.Downloading(null),
        RequiredUi.Ready,
        RequiredUi.Installing,
        RequiredUi.Failed,
        RequiredUi.PlayCannot,
    )
}

@KitScreens
@KitScreensStress
@Composable
private fun RequiredUpdateScreenPreview(
    @PreviewParameter(KitPreviewRequiredStates::class) state: RequiredUi,
) = PvBox(fill = true) { t ->
    val labels = RequiredUpdateLabels(
        title = t("Update needed", "Update erforderlich", "Требуется обновление"),
        body = { app ->
            t(
                "This version of $app is too old to keep working. Update to carry on.",
                "Diese Version von $app ist zu alt, um weiterzuarbeiten. Aktualisiere, um fortzufahren.",
                "Эта версия $app слишком старая и больше не работает. Обновитесь, чтобы продолжить.",
            )
        },
        onThisPhone = t("On this phone", "Auf diesem Telefon", "На этом телефоне"),
        newVersion = t("New version", "Neue Version", "Новая версия"),
        newTag = t("New", "Neu", "Новое"),
        update = t("Update", "Aktualisieren", "Обновить"),
        starting = t("Starting the download", "Download wird gestartet", "Загрузка начинается"),
        downloading = { p ->
            if (p == null) {
                t("Downloading...", "Wird heruntergeladen...", "Загрузка...")
            } else {
                t("Downloading $p%", "Wird heruntergeladen $p %", "Загрузка $p %")
            }
        },
        restartNow = t("Restart now", "Jetzt neu starten", "Перезапустить сейчас"),
        installing = t("Installing", "Wird installiert", "Установка"),
        tryAgain = t("Try again", "Erneut versuchen", "Повторить"),
        openPlay = t("Open Google Play", "Google Play öffnen", "Открыть Google Play"),
        readyNote = { app -> t("$app closes and opens again", "$app schließt sich und öffnet sich wieder", "$app закроется и откроется снова") },
        installingNote = { app -> t("$app opens again by itself", "$app öffnet sich von selbst wieder", "$app откроется снова сам") },
        failedNote = t(
            "Download stopped. Check your connection.",
            "Download abgebrochen. Prüfe deine Verbindung.",
            "Загрузка прервана. Проверьте подключение.",
        ),
        playNote = t(
            "Tap Update there, then come back",
            "Dort auf Aktualisieren tippen, dann zurückkommen",
            "Нажмите там «Обновить» и вернитесь",
        ),
    )
    val note = when (state) {
        RequiredUi.Start, RequiredUi.Starting -> t("12.4 MB from Google Play", "12,4 MB von Google Play", "12,4 МБ из Google Play")
        is RequiredUi.Downloading -> t("5.6 of 12.4 MB", "5,6 von 12,4 MB", "5,6 из 12,4 МБ")
        else -> null
    }
    RequiredUpdateScreen(
        state = state,
        labels = labels,
        appName = "Demo",
        currentVersion = "1.2.3",
        newVersion = "1.3.0",
        onUpdate = {},
        onOpenPlay = {},
        onRestart = {},
        mark = { PvMark() },
        note = note,
    )
}

// ---- Pro ----

@KitGallery
@KitGalleryStress
@Composable
private fun ProBannerPreview() = PvBox { t ->
    val title = t("Get Demo Pro", "Demo Pro holen", "Получите Demo Pro")
    val line = t("Backups, themes and more", "Sicherungen, Designs und mehr", "Резервные копии, темы и многое другое")
    val features = listOf(KitIcons.check, KitIcons.restart, KitIcons.updateDown, KitIcons.info, KitIcons.crown)
    PvStack {
        PvCaption(t("Free: the regular price", "Kostenlos: regulärer Preis", "Бесплатно: обычная цена"))
        ProBanner(BannerState.Free, title, line, "$9.99", features, extraCount = 3, onClick = {})
        PvCaption(t("Launch offer: old price struck", "Startangebot: alter Preis durchgestrichen", "Акция: старая цена зачёркнута"))
        ProBanner(BannerState.Offer("$19.99"), title, line, "$9.99", features, extraCount = 3, onClick = {})
        PvCaption(t("Price not loaded", "Preis nicht geladen", "Цена не загружена"))
        ProBanner(BannerState.Free, title, line, null, features, extraCount = 0, onClick = {})
        PvCaption(t("Owned: green tick, no band, no chevron, no tap", "Gekauft: grünes Häkchen, ohne Leiste, Pfeil und Tippen", "Куплено: зелёная галочка, без полосы, стрелки и нажатия"))
        ProBanner(
            BannerState.Owned(t("Every feature is yours", "Alle Funktionen gehören dir", "Все функции теперь ваши")),
            title,
            line,
            null,
            features,
            extraCount = 0,
            onClick = null,
        )
    }
}

internal enum class KitPreviewProCase {
    Free,
    Buying,
    Pending,
    Failed,
    Restoring,
    NothingToRestore,
    PriceLoading,
    PriceNotLoaded,
    OwnedMonthly,
    OwnedLifetime,
}

internal class KitPreviewProCases : PreviewParameterProvider<KitPreviewProCase> {
    override val values: Sequence<KitPreviewProCase> = KitPreviewProCase.values().asSequence()
}

@KitScreens
@KitScreensStress
@Composable
private fun ProSurfacePreview(
    @PreviewParameter(KitPreviewProCases::class) case: KitPreviewProCase,
) = PvBox(fill = true) { t ->
    val phase: ProPhase = when (case) {
        KitPreviewProCase.Free -> ProPhase.Idle
        KitPreviewProCase.Buying -> ProPhase.Buying
        KitPreviewProCase.Pending -> ProPhase.Pending
        KitPreviewProCase.Failed -> ProPhase.Failed(
            t(
                "The purchase did not finish. Nothing was charged.",
                "Der Kauf wurde nicht abgeschlossen. Es wurde nichts abgebucht.",
                "Покупка не завершена. Деньги не списаны.",
            ),
        )
        KitPreviewProCase.Restoring -> ProPhase.Restoring
        KitPreviewProCase.NothingToRestore -> ProPhase.NothingToRestore
        KitPreviewProCase.PriceLoading -> ProPhase.PriceLoading
        KitPreviewProCase.PriceNotLoaded -> ProPhase.PriceNotLoaded
        KitPreviewProCase.OwnedMonthly -> ProPhase.OwnedMonthly(
            renew = t("Renews on 14 January", "Verlängert sich am 14. Januar", "Продлится 14 января"),
            switchToLifetime = SwitchOffer(
                title = t("Switch to lifetime", "Auf lebenslang wechseln", "Перейти на вариант «навсегда»"),
                subtitle = t(
                    "Pay once and stop the monthly charge",
                    "Einmal zahlen und die monatliche Abbuchung beenden",
                    "Заплатите один раз и отключите ежемесячный платёж",
                ),
            ),
        )
        KitPreviewProCase.OwnedLifetime -> ProPhase.OwnedLifetime
    }
    val plans = listOf(
        PlanUi(
            id = "life",
            title = t("Lifetime", "Lebenslang", "Навсегда"),
            price = if (case == KitPreviewProCase.PriceLoading) null else "$9.99",
            period = t("Pay once", "Einmalzahlung", "Платёж один раз"),
            note = t("Offer ends 31 December", "Angebot endet am 31. Dezember", "Акция до 31 декабря"),
            oldPrice = "$19.99",
            badge = t("50% off", "50 % Rabatt", "Скидка 50 %"),
        ),
        PlanUi(
            id = "month",
            title = t("Monthly", "Monatlich", "Ежемесячно"),
            price = if (case == KitPreviewProCase.PriceLoading) null else "$0.99",
            period = t("a month", "im Monat", "в месяц"),
            note = null,
            oldPrice = null,
            badge = null,
        ),
    )
    val ui = ProUi(
        phase = phase,
        plans = plans,
        chosen = "life",
        features = listOf(
            ProFeatureUi(KitIcons.updateDown, t("Back up to your own folder", "Sicherung in einen eigenen Ordner", "Резервные копии в вашу папку")),
            ProFeatureUi(KitIcons.check, t("No ads, ever", "Nie Werbung", "Никакой рекламы")),
            ProFeatureUi(KitIcons.restart, t("Unlimited reminders per note", "Unbegrenzte Erinnerungen pro Notiz", "Неограниченные напоминания для заметки")),
            ProFeatureUi(KitIcons.info, t("Every theme colour", "Alle Farbthemen", "Все цвета темы")),
        ),
        heading = t("Get everything in Pro", "Hol dir alle Funktionen mit Pro", "Получите все возможности Pro"),
        eyebrow = "Demo Pro",
        buyLabel = t("Get Pro for $9.99", "Pro für 9,99 $ holen", "Купить Pro за 9,99 $"),
        termsLine = if (case == KitPreviewProCase.PriceLoading) {
            null
        } else {
            t(
                "Pay once, keep Pro for good.",
                "Einmal zahlen, Pro für immer behalten.",
                "Заплатите один раз и пользуйтесь Pro всегда.",
            )
        },
        termsRoom = t(
            "Pay once, keep Pro for good.",
            "Einmal zahlen, Pro für immer behalten.",
            "Заплатите один раз и пользуйтесь Pro всегда.",
        ),
    )
    val labels = ProLabels(
        notNow = t("Not now", "Nicht jetzt", "Не сейчас"),
        close = t("Close", "Schließen", "Закрыть"),
        restore = t("Restore purchase", "Kauf wiederherstellen", "Восстановить покупку"),
        privacy = t("Privacy", "Datenschutz", "Конфиденциальность"),
        terms = t("Terms", "Nutzungsbedingungen", "Условия"),
        manage = t("Manage in Google Play", "In Google Play verwalten", "Управлять в Google Play"),
        done = t("Done", "Fertig", "Готово"),
        thanks = t("Thanks for getting Pro", "Danke, dass du Pro hast", "Спасибо, что выбрали Pro"),
        chipLifetime = t("Pro lifetime", "Pro lebenslang", "Pro навсегда"),
        chipMonthly = t("Pro monthly", "Pro monatlich", "Pro ежемесячно"),
        buyPending = t("Payment pending", "Zahlung ausstehend", "Платёж в обработке"),
        buyPlain = t("Get Pro", "Pro holen", "Купить Pro"),
        buying = t("Buying", "Kauf läuft", "Покупка"),
        pendingNote = t(
            "Pro turns on once Google Play confirms.",
            "Pro wird aktiv, sobald Google Play bestätigt.",
            "Pro включится, когда Google Play подтвердит платёж.",
        ),
        nothingToRestore = t("Nothing to restore", "Nichts wiederherzustellen", "Нечего восстанавливать"),
        checking = t("Checking Google Play", "Google Play wird geprüft", "Проверяем Google Play"),
        cantLoadPrice = t("Can't load the price", "Preis kann nicht geladen werden", "Не удаётся загрузить цену"),
        checkConnection = t("Check your connection", "Prüfe deine Verbindung", "Проверьте подключение"),
        retry = t("Try again", "Erneut versuchen", "Повторить"),
        switching = t("Switching", "Wechsel läuft", "Переключение"),
        buyLoading = t("Loading", "Wird geladen", "Загрузка"),
        priceChecking = t("Checking price", "Preis wird geprüft", "Проверяем цену"),
    )
    val actions = ProActions(
        buy = {},
        notNow = {},
        restore = {},
        privacy = {},
        terms = {},
        manage = {},
        choose = {},
        done = {},
        close = {},
        switchToLifetime = {},
        retry = {},
    )
    ProSurface(ui = ui, labels = labels, actions = actions, onDismiss = {})
}

// ---- the room: tiers, notice bar, grid, floating button ----

/** The tier the preview is drawn in, with the spacing it gives. Compare the same words at 1x, 1.3x and 2x. */
@KitRoomGallery
@Composable
private fun RoomTierPreview() = PvBox { t ->
    val room = Kit.room
    val space = Kit.space
    PvStack {
        PvCaption(t("The room of this preview", "Der Platz dieser Vorschau", "Место в этом превью"))
        KitRow(
            title = "${room.tier} (${room.room.toInt()})",
            subtitle = t(
                "page ${space.page.value.toInt()}, card ${space.cardPad.value.toInt()}, tile gap ${space.tileGap.value.toInt()}, end gap ${space.endGap.value.toInt()}",
                "Rand ${space.page.value.toInt()}, Karte ${space.cardPad.value.toInt()}, Symbolabstand ${space.tileGap.value.toInt()}, Endabstand ${space.endGap.value.toInt()}",
                "поля ${space.page.value.toInt()}, карточка ${space.cardPad.value.toInt()}, отступ значка ${space.tileGap.value.toInt()}, отступ справа ${space.endGap.value.toInt()}",
            ),
            icon = KitIcons.info,
        )
    }
}

/** Rows at each tier: the tile gap and padding shrink, a Pill row puts its pill under the words when they need a second line. */
@KitRoomGallery
@Composable
private fun RoomRowsPreview() = PvBox { t ->
    UnderControlScope {
        PvStack {
            RowGroup {
                KitRow(
                    title = t("Schedules might start late", "Zeitpläne starten evtl. spät", "Расписания могут запаздывать"),
                    icon = KitIcons.warning,
                    tone = TileTone.Warn,
                    trailing = RowTrailing.Pill(t("Fix", "Beheben", "Исправить"), null) {},
                )
                KitRow(
                    title = t("Notifications", "Benachrichtigungen", "Уведомления"),
                    subtitle = t("Sound, vibration and banners", "Ton, Vibration und Banner", "Звук, вибрация и баннеры"),
                    icon = KitIcons.info,
                    trailing = RowTrailing.Switch(true, {}),
                )
                KitRow(
                    title = t("Language", "Sprache", "Язык"),
                    icon = KitIcons.info,
                    trailing = RowTrailing.Value(t("System default", "Systemstandard", "Как в системе"), chevron = true),
                    onClick = {},
                )
                KitRow(
                    title = t("Privacy policy", "Datenschutzerklärung", "Политика конфиденциальности"),
                    icon = KitIcons.info,
                    trailing = RowTrailing.Chevron,
                    onClick = {},
                )
            }
        }
    }
}

/** The notice bar, every level: with and without a body, the action and the X. At 2x the action drops under the words. */
@KitRoomGallery
@Composable
private fun NoticeBarPreview() = PvBox { t ->
    Column(Modifier.fillMaxWidth().padding(16.dp)) {
        val gap = Modifier.padding(bottom = NoticeGapStack)
        NoticeBar(
            title = t("Your rules aren't backed up yet", "Deine Regeln sind noch nicht gesichert", "Ваши правила ещё не сохранены"),
            modifier = gap,
            level = NoticeLevel.Info,
            action = t("Back up", "Sichern", "Сохранить"),
            onAction = {},
            onDismiss = {},
        )
        NoticeBar(
            title = t("Quiet hours are on until 7:00 AM", "Ruhezeit bis 7:00 Uhr", "Тихие часы до 7:00"),
            modifier = gap,
            level = NoticeLevel.Info,
            onDismiss = {},
        )
        NoticeBar(
            title = t("Alarms may be late", "Wecker können sich verspäten", "Будильники могут опаздывать"),
            modifier = gap,
            level = NoticeLevel.Warn,
            body = t(
                "Alarms and reminders is off.",
                "Wecker und Erinnerungen ist aus.",
                "Будильники и напоминания отключены.",
            ),
            action = t("Fix", "Beheben", "Исправить"),
            onAction = {},
        )
        NoticeBar(
            title = t("Battery saver may stop replies", "Der Energiesparmodus kann Antworten stoppen", "Экономия заряда может остановить ответы"),
            modifier = gap,
            level = NoticeLevel.Warn,
            onClick = {},
        )
        NoticeBar(
            title = t("Alarms can't ring", "Wecker können nicht klingeln", "Будильники не могут звонить"),
            modifier = gap,
            level = NoticeLevel.Error,
            body = t(
                "Notifications for this app are off.",
                "Mitteilungen für diese App sind aus.",
                "Уведомления для этого приложения отключены.",
            ),
            action = t("Fix", "Beheben", "Исправить"),
            onAction = {},
            onDismiss = {},
        )
        NoticeBar(
            title = t("Echo can't see new messages", "Echo sieht keine neuen Nachrichten", "Echo не видит новые сообщения"),
            modifier = Modifier.padding(bottom = NoticeGapAfter),
            level = NoticeLevel.Error,
            action = t("Fix", "Beheben", "Исправить"),
            onAction = {},
        )
    }
}

/** The grid: two columns while a cell keeps 120 room dp, one column at big text. */
@KitRoomGallery
@Composable
private fun KitGridPreview() = PvBox { t ->
    val c = Kit.colors
    PvStack {
        KitGrid {
            for (i in 1..4) {
                Row(
                    Modifier
                        .fillMaxSize()
                        .clip(RoundedCornerShape(16.dp))
                        .background(c.card)
                        .padding(Kit.space.cardPad),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(Kit.space.tileGap),
                ) {
                    IconTile(KitIcons.info)
                    Text(
                        text = if (i % 2 == 0) {
                            t("Quiet hours", "Ruhezeiten", "Тихие часы")
                        } else {
                            t("Prayer times and long reminders", "Gebetszeiten und lange Erinnerungen", "Время молитв и длинные напоминания")
                        },
                        style = Kit.type.title,
                        color = c.ink,
                    )
                }
            }
        }
    }
}

/**
 * The floating button over a list. Only 411 wide at 1x (Roomy, 380 dp or wider) shows the pill at the
 * top of the list; 360 wide, Snug and Tight have no button: the page bar carries the "+" instead.
 */
@KitRoomScreens
@Composable
private fun KitFabPreview() = FabPage(crown = false)

/** The same page at a Pro limit: the gold crown sits in the pill, after the word. */
@KitRoomScreens
@Composable
private fun KitFabCrownPreview() = FabPage(crown = true)

@Composable
private fun FabPage(crown: Boolean) = PvBox(fill = true) { t ->
    val list = rememberLazyListState()
    val fab = rememberKitFabState(list)
    UnderControlScope {
        Box(Modifier.fillMaxSize()) {
            KitScreen(
                title = t("Reminders", "Erinnerungen", "Напоминания"),
                onBack = null,
                state = list,
                modifier = Modifier.kitFabScroll(fab),
                actions = {
                    if (fab.inBar) {
                        TapBox(visible = 40.dp, shape = CircleShape, onClick = {}, label = t("Add", "Hinzufügen", "Добавить")) {
                            Text("+", style = Kit.type.title, color = Kit.colors.primaryInk)
                        }
                    }
                },
            ) {
                item { SectionHeading(t("Today", "Heute", "Сегодня"), first = true) }
                items(12) { i ->
                    Box(Modifier.padding(bottom = Kit.space.cardGap)) {
                        KitRow(
                            title = t("Reminder $i", "Erinnerung $i", "Напоминание $i"),
                            subtitle = t("Every day at 8:00", "Täglich um 8:00", "Каждый день в 8:00"),
                            icon = KitIcons.info,
                            onClick = {},
                        )
                    }
                }
                item { Spacer(Modifier.height(fab.listBottom())) }
            }
            KitFab(
                state = fab,
                text = t("Add reminder", "Erinnerung hinzufügen", "Добавить напоминание"),
                onClick = {},
                modifier = Modifier.align(Alignment.BottomEnd),
                icon = KitIcons.check,
                crown = crown,
            )
        }
    }
}
