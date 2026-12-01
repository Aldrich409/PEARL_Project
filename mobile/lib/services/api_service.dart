import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';

class ApiService {
  static const String baseUrl = 'http://localhost:8000';

  // --- AUTHENTICATION ---
  static Future<Map<String, dynamic>?> login(String username, String password) async {
    final url = Uri.parse('$baseUrl/api/login');
    try {
      final response = await http.post(
        url,
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'username': username, 'password': password}),
      );
      if (response.statusCode == 200) {
        final data = jsonDecode(response.body) as Map<String, dynamic>;
        final prefs = await SharedPreferences.getInstance();
        await prefs.setInt('user_id', data['id']);
        await prefs.setString('username', data['username']);
        await prefs.setString('role', data['role']);
        return data;
      }
    } catch (e) {
      return null;
    }
    return null;
  }

  static Future<void> logout() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('user_id');
    await prefs.remove('username');
    await prefs.remove('role');
  }

  // --- ACCOUNT MANAGEMENT ---
  static Future<List<dynamic>> getAllAccounts() async {
    final url = Uri.parse('$baseUrl/api/admin/accounts'); // 👈 FIXED
    try {
      final res = await http.get(url);
      if (res.statusCode == 200) {
        final decoded = jsonDecode(res.body);
        if (decoded is Map<String, dynamic> && decoded.containsKey('accounts')) {
          return decoded['accounts']; 
        }
        return decoded as List<dynamic>;
      } else {
        debugPrint("Backend returned status code: ${res.statusCode}");
      }
    } catch (e) {
      debugPrint("Error fetching accounts: $e");
    }
    return [];
  }
  
  static Future<bool> adminCreateAccount(Map<String, dynamic> payload) async {
    final url = Uri.parse('$baseUrl/api/admin/accounts/create'); // 👈 FIXED
    try {
      final res = await http.post(
        url,
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode(payload),
      );
      return res.statusCode == 200 || res.statusCode == 201;
    } catch (e) {
      return false;
    }
  }

  static Future<bool> adminUpdatePassword(int userId, String newPassword) async {
    final url = Uri.parse('$baseUrl/api/admin/accounts/$userId/password'); // 👈 FIXED
    try {
      final res = await http.put(
        url,
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'password': newPassword}),
      );
      return res.statusCode == 200;
    } catch (e) {
      return false;
    }
  }

  static Future<bool> adminDeleteAccount(int userId) async {
    final url = Uri.parse('$baseUrl/api/admin/accounts/$userId'); // 👈 FIXED
    try {
      final res = await http.delete(url);
      return res.statusCode == 200;
    } catch (e) {
      return false;
    }
  }

  // --- DATA FETCHING ---
  static Future<List<dynamic>> getDevices(int userId, String role) async {
    final url = Uri.parse('$baseUrl/api/devices?user_id=$userId&role=$role');
    try {
      final res = await http.get(url);
      if (res.statusCode == 200) return jsonDecode(res.body);
    } catch (e) {
      debugPrint('Error fetching devices: $e');
    }
    return [];
  }

  static Future<bool> updateDeviceSettings(Map<String, dynamic> deviceData) async {
    final url = Uri.parse('$baseUrl/api/devices/update');
    try {
      final res = await http.put(
        url,
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode(deviceData),
      );
      return res.statusCode == 200;
    } catch (e) {
      return false;
    }
  }

  // --- FISH SPECIES LIBRARY & AI SUGGESTIONS ---
  static Future<List<dynamic>> getFishProfiles() async {
    final url = Uri.parse('$baseUrl/api/fish-profiles');
    try {
      final res = await http.get(url);
      if (res.statusCode == 200) return jsonDecode(res.body);
    } catch (e) {
      debugPrint('Error fetching fish profiles: $e');
    }
    return [];
  }

  static Future<dynamic> getFishSuggestion(String fishName) async {
    final url = Uri.parse('$baseUrl/api/fish-profiles/suggest?fish_name=${Uri.encodeComponent(fishName)}');
    try {
      final res = await http.get(url);
      if (res.statusCode == 200) return jsonDecode(res.body);
    } catch (e) {
      debugPrint('Error fetching fish suggestion: $e');
    }
    return null;
  }

  static Future<bool> saveFishProfile(Map<String, dynamic> profileData) async {
    final url = Uri.parse('$baseUrl/api/fish-profiles');
    try {
      final res = await http.post(
        url,
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode(profileData),
      );
      return res.statusCode == 200;
    } catch (e) {
      return false;
    }
  }

  // --- TELEMETRY & FORECASTING ---
  static Future<dynamic> getLatestTelemetry(String deviceSn) async {
    final url = Uri.parse('$baseUrl/api/telemetry/latest?device_sn=$deviceSn');
    try {
      final res = await http.get(url);
      if (res.statusCode == 200) return jsonDecode(res.body);
    } catch (e) {
      debugPrint('Error fetching latest telemetry: $e');
    }
    return null;
  }

  static Future<List<dynamic>> getHistory(String deviceSn, {int limit = 50}) async {
    final url = Uri.parse('$baseUrl/api/telemetry/history?device_sn=$deviceSn&limit=$limit');
    try {
      final res = await http.get(url);
      if (res.statusCode == 200) return jsonDecode(res.body);
    } catch (e) {
      debugPrint('Error fetching telemetry history: $e');
    }
    return [];
  }

  static Future<dynamic> getCurrentWeather() async {
    final url = Uri.parse(
      'https://api.open-meteo.com/v1/forecast?latitude=14.5264&longitude=121.1558&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m,precipitation&hourly=precipitation_probability,precipitation&forecast_days=2&timezone=Asia%2FManila',
    );
    try {
      final res = await http.get(url);
      if (res.statusCode == 200) {
        final decoded = jsonDecode(res.body) as Map<String, dynamic>;
        final current = Map<String, dynamic>.from(decoded['current'] ?? {});
        final hourly = decoded['hourly'] as Map<String, dynamic>?;
        if (hourly != null) {
          final probs = (hourly['precipitation_probability'] as List<dynamic>? ?? []);
          final precips = (hourly['precipitation'] as List<dynamic>? ?? []);
          final nowHour = DateTime.now().hour;
          final endIdx = (nowHour + 24) < probs.length ? (nowHour + 24) : probs.length;
          double rainSum = 0.0;
          int maxProb = 0;
          for (int i = nowHour; i < endIdx; i++) {
            if (i < precips.length && precips[i] != null) {
              rainSum += (precips[i] as num).toDouble();
            }
            if (i < probs.length && probs[i] != null) {
              final p = (probs[i] as num).toInt();
              if (p > maxProb) maxProb = p;
            }
          }
          current['rain_24h_mm'] = double.parse(rainSum.toStringAsFixed(1));
          current['max_rain_prob'] = maxProb;
        }
        return current;
      }
    } catch (e) {
      debugPrint('Error fetching current weather: $e');
    }
    return null;
  }

  static Future<List<dynamic>> getForecast(String deviceSn, {int days = 7}) async {
    final url = Uri.parse('$baseUrl/api/forecast/breeding?device_sn=$deviceSn&days_ahead=$days');
    try {
      final res = await http.get(url);
      if (res.statusCode == 200) return jsonDecode(res.body)['forecast'];
    } catch (e) {
      debugPrint('Error fetching forecast: $e');
    }
    return [];
  }
}