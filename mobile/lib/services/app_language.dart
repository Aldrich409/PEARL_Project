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
