import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Global language notifier supporting English ('en') and Filipino ('fil').
final ValueNotifier<String> languageNotifier = ValueNotifier<String>('en');

bool get isFilipino => languageNotifier.value == 'fil';

/// Returns Filipino text when Filipino mode is active, otherwise English.
String tr(String en, String fil) => isFilipino ? fil : en;

Future<void> loadAppLanguage() async {
  final prefs = await SharedPreferences.getInstance();
  final saved = prefs.getString('app_lang') ?? 'en';
  languageNotifier.value = saved == 'fil' ? 'fil' : 'en';
}

Future<void> setAppLanguage(String lang) async {
  final normalized = lang == 'fil' ? 'fil' : 'en';
  languageNotifier.value = normalized;
  final prefs = await SharedPreferences.getInstance();
  await prefs.setString('app_lang', normalized);
}

Future<void> toggleAppLanguage() async {
  await setAppLanguage(isFilipino ? 'en' : 'fil');
}

/// Simple plain-language guide banner at the top of each mobile page.
Widget buildFriendlyGuideBanner(BuildContext context, String enTip, String filTip) {
  final isDark = Theme.of(context).brightness == Brightness.dark;
  final primary = Theme.of(context).primaryColor;
  return Container(
    margin: const EdgeInsets.only(bottom: 14),
    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
    decoration: BoxDecoration(
      color: primary.withValues(alpha: isDark ? 0.16 : 0.08),
      borderRadius: BorderRadius.circular(10),
      border: Border.all(color: primary.withValues(alpha: 0.3)),
    ),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(Icons.lightbulb_outline, size: 18, color: primary),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            '${tr("Quick Guide:", "Gabay:")} ${tr(enTip, filTip)}',
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w500,
              color: isDark ? Colors.white70 : const Color(0xFF1E293B),
            ),
          ),
        ),
      ],
    ),
  );
}
