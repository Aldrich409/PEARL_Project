import 'dart:async';
import 'package:flutter/material.dart';
import 'package:fl_chart/fl_chart.dart';
import '../services/api_service.dart';
import '../services/app_language.dart';

class LiveTelemetryScreen extends StatefulWidget {
  final Map<String, dynamic> userData;
  final String? activeDeviceSn; 
  const LiveTelemetryScreen({super.key, required this.userData, this.activeDeviceSn});

  @override
  State<LiveTelemetryScreen> createState() => _LiveTelemetryScreenState();
}

class _LiveTelemetryScreenState extends State<LiveTelemetryScreen> {
  bool _isLoading = true;
  String? _activeDeviceSn;
  Map<String, dynamic>? _device;
  Map<String, dynamic>? _latest;
  List<dynamic> _history = [];
  Map<String, dynamic>? _weather;
  
  List<dynamic> _allDevices = [];
  final Map<String, dynamic> _allLatestReadings = {};

  // 🚀 LIVE 2-SECOND TELEMETRY ENGINE
  Timer? _telemetryTimer;
  bool _isAutoRefresh = true;
  int _selectedChartTab = 0; // 0: Overview, 1: Temp, 2: pH, 3: Water Level, 4: Turbidity, 5: Risk

  @override
  void initState() {
    super.initState();
    _loadData();
    _startLiveStream();
  }

  @override
  void dispose() {
    _telemetryTimer?.cancel();
    super.dispose();
  }

  @override
  void didUpdateWidget(covariant LiveTelemetryScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.activeDeviceSn != widget.activeDeviceSn) {
      _loadData();
      _startLiveStream();
    }
  }

  void _startLiveStream() {
    _telemetryTimer?.cancel();
    if (!_isAutoRefresh) return;
    _telemetryTimer = Timer.periodic(const Duration(seconds: 2), (timer) async {
      if (!mounted || _activeDeviceSn == null) return;
      await _pollLatestTelemetry();
    });
  }

  Future<void> _pollLatestTelemetry() async {
    if (_activeDeviceSn == null) return;
    try {
      final latest = await ApiService.getLatestTelemetry(_activeDeviceSn!);
      if (latest != null && mounted) {
        setState(() {
          if (_latest == null || _latest!['timestamp'] != latest['timestamp']) {
            _latest = latest;
            _history.insert(0, latest);
            if (_history.length > 40) {
              _history.removeLast();
            }
          } else {
            _latest = latest;
          }
        });
      }
    } catch (e) {
      debugPrint("Telemetry live stream error: $e");
    }
  }

  Future<void> _loadData() async {
    setState(() => _isLoading = true);
    final devices = await ApiService.getDevices(widget.userData['id'], widget.userData['role']);
    
    if (devices.isNotEmpty) {
      _device = devices.firstWhere((d) => d['device_sn'] == widget.activeDeviceSn, orElse: () => devices[0]);
      _activeDeviceSn = _device!['device_sn'];
      
      final results = await Future.wait([
        ApiService.getLatestTelemetry(_activeDeviceSn!),
        ApiService.getHistory(_activeDeviceSn!, limit: 30),
        ApiService.getCurrentWeather(),
      ]);
      
      _latest = results[0] as Map<String, dynamic>?;
      _history = results[1] as List<dynamic>? ?? [];
      _weather = results[2] as Map<String, dynamic>?;

      if (widget.userData['role'] == 'admin') {
        _allDevices = List.from(devices);
        final latestList = await Future.wait(
          _allDevices.map((dev) => ApiService.getLatestTelemetry(dev['device_sn'])),
        );
        for (int i = 0; i < _allDevices.length; i++) {
          final reading = latestList[i];
          if (reading != null) _allLatestReadings[_allDevices[i]['device_sn']] = reading;
        }
        _allDevices.sort((a, b) {
          double scoreA = _calculateContinuousRiskScore(_allLatestReadings[a['device_sn']]);
          double scoreB = _calculateContinuousRiskScore(_allLatestReadings[b['device_sn']]);
          return scoreB.compareTo(scoreA);
        });
      }
    }
    if (mounted) setState(() => _isLoading = false);
  }

  double _calculateContinuousRiskScore(Map<String, dynamic>? reading) {
    if (reading == null) return 0;
    double temp = (reading['temperature'] as num).toDouble();
    double ph = (reading['ph'] as num).toDouble();
    double turb = (reading['turbidity'] as num).toDouble();

    double score = 0;
    if (temp < 26 || temp > 33) {
      score += 40;
    }
    else if (temp < 28 || temp > 31) {
      score += 20;
    }
    
    if (ph < 6.5 || ph > 9.0) {
      score += 50;
    } else if (ph < 7.0 || ph > 8.5) {
      score += 20;
    }
    
    if (turb > 100) {
      score += 40;
    } else if (turb > 80) {
      score += 20;
    }
    
    return score > 100 ? 100 : score;
  }

  Map<String, dynamic> _getRiskStyling(double score) {
    if (score >= 50) return {'color': Colors.redAccent, 'label': 'Danger'};
    if (score >= 20) return {'color': Colors.orangeAccent, 'label': 'Warning'};
    return {'color': Colors.green, 'label': 'Stable'};
  }

  Map<String, dynamic> _evaluateEnvironment(double temp, double ph, double turb) {
    if (turb > 100) return {'color': Colors.red, 'icon': '🚨', 'msg': tr('High Algal Bloom Risk (Danger)', 'PANGANIB: Sobrang labo ng tubig (Panganib ng lumot)')};
    if (ph < 6.5 || ph > 9.0) return {'color': Colors.red, 'icon': '🚨', 'msg': tr('Critical Water Warning (Danger)', 'PANGANIB: Kritikal ang antas ng pH sa tubig')};
    if (temp < 24 || temp > 35) return {'color': Colors.red, 'icon': '🚨', 'msg': tr('Extreme Temperature (Danger)', 'PANGANIB: Sobrang init o lamig ng tubig')};
    if (turb > 80) return {'color': Colors.orange, 'icon': '⚠️', 'msg': tr('Approaching High Turbidity (Warning)', 'BABALA: Nagsisimulang lumabo ang tubig')};
    if (ph < 7.0 || ph > 8.5) return {'color': Colors.orange, 'icon': '⚠️', 'msg': tr('pH Level Imbalance (Warning)', 'BABALA: Hindi balanse ang antas ng pH')};
    if (temp < 26 || temp > 33) return {'color': Colors.orange, 'icon': '⚠️', 'msg': tr('Temperature Stress (Warning)', 'BABALA: Hindi mainam ang temperatura')};
    if (temp >= 28 && temp <= 31 && ph >= 7.0 && ph <= 8.5 && turb <= 80) {
      return {'color': Colors.green, 'icon': '✅', 'msg': tr('Optimal Breeding Environment', 'MAAYOS: Maganda para sa pagpaparami ng isda')};
    }
    return {'color': Colors.blue, 'icon': 'ℹ️', 'msg': tr('System Stable', 'LIGTAS: Maayos ang kalagayan ng tubig')};
  }

  Widget _buildMetricCard(String title, String value, bool isDark, {String? subtitle, Color? color}) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: isDark ? const Color(0xFF1E293B) : Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: isDark ? Colors.transparent : const Color(0xFFE2E8F0)),
        boxShadow: isDark ? [] : [BoxShadow(color: Colors.black.withValues(alpha: 0.02), blurRadius: 4, offset: const Offset(0, 2))],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(title, style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: isDark ? const Color(0xFF94A3B8) : const Color(0xFF64748B))),
              if (color != null)
                Container(width: 6, height: 6, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
            ],
          ),
          const SizedBox(height: 4),
          Text(value, style: TextStyle(fontSize: 18, fontWeight: FontWeight.w900, color: color ?? (isDark ? Colors.white : const Color(0xFF0F172A)))),
          if (subtitle != null) ...[
            const SizedBox(height: 2),
            Text(subtitle, style: TextStyle(fontSize: 9, color: isDark ? Colors.grey : const Color(0xFF94A3B8))),
          ]
        ],
      ),
    );
  }

  Widget _buildSpecColumn(String title, String value, bool isDark) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title, style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: isDark ? const Color(0xFF94A3B8) : const Color(0xFF64748B))),
        const SizedBox(height: 4),
        Text(value, style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: isDark ? Colors.white : const Color(0xFF0F172A))),
      ],
    );
  }

  Widget _buildChartTabButton(int index, String label, IconData icon, Color color, bool isDark) {
    final isSelected = _selectedChartTab == index;
    return Padding(
      padding: const EdgeInsets.only(right: 8.0),
      child: FilterChip(
        selected: isSelected,
        showCheckmark: false,
        avatar: Icon(icon, size: 14, color: isSelected ? Colors.white : color),
        label: Text(
          label,
          style: TextStyle(
            fontSize: 12,
            fontWeight: isSelected ? FontWeight.bold : FontWeight.w500,
            color: isSelected ? Colors.white : (isDark ? Colors.white70 : const Color(0xFF0F172A)),
          ),
        ),
        backgroundColor: isDark ? const Color(0xFF1E293B) : Colors.white,
        selectedColor: color,
        side: BorderSide(
          color: isSelected ? color : (isDark ? const Color(0xFF334155) : const Color(0xFFCBD5E1)),
        ),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        onSelected: (_) => setState(() => _selectedChartTab = index),
      ),
    );
  }

  Widget _buildMiniTrendCard({
    required String title,
    required String value,
    required String status,
    required Color color,
    required List<FlSpot> spots,
    required bool isDark,
  }) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: isDark ? const Color(0xFF1E293B) : Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: isDark ? Colors.transparent : const Color(0xFFE2E8F0)),
        boxShadow: isDark ? [] : [BoxShadow(color: Colors.black.withValues(alpha: 0.02), blurRadius: 4, offset: const Offset(0, 2))],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(title, style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: isDark ? const Color(0xFF94A3B8) : const Color(0xFF64748B))),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(color: color.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(6)),
                child: Text(status, style: TextStyle(fontSize: 8, fontWeight: FontWeight.bold, color: color)),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(value, style: TextStyle(fontSize: 16, fontWeight: FontWeight.w900, color: color)),
          const SizedBox(height: 8),
          SizedBox(
            height: 50,
            child: spots.isEmpty
                ? Center(child: Text("No data", style: TextStyle(fontSize: 10, color: Colors.grey.shade500)))
                : LineChart(
                    LineChartData(
                      gridData: const FlGridData(show: false),
                      titlesData: const FlTitlesData(
                        topTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        bottomTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        leftTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        rightTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                      ),
                      borderData: FlBorderData(show: false),
                      lineBarsData: [
                        LineChartBarData(
                          spots: spots,
                          isCurved: true,
                          color: color,
                          barWidth: 2,
                          dotData: const FlDotData(show: false),
                          belowBarData: BarAreaData(show: true, color: color.withValues(alpha: 0.12)),
                        ),
                      ],
                    ),
                  ),
          ),
        ],
      ),
    );
  }

  Widget _buildSingleLineChartCard({
    required String title,
    required String subtitle,
    required String curValue,
    required String minValue,
    required String maxValue,
    required Color lineColor,
    required List<FlSpot> spots,
    required bool isDark,
    required double minY,
    required double maxY,
    List<HorizontalLine>? horizontalLines,
  }) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: isDark ? const Color(0xFF1E293B) : Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: isDark ? Colors.transparent : const Color(0xFFE2E8F0)),
        boxShadow: isDark ? [] : [BoxShadow(color: Colors.black.withValues(alpha: 0.03), blurRadius: 6, offset: const Offset(0, 3))],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    const SizedBox(height: 2),
                    Text(subtitle, style: TextStyle(fontSize: 11, color: isDark ? Colors.grey : const Color(0xFF64748B))),
                  ],
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: lineColor.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: lineColor.withValues(alpha: 0.5)),
                ),
                child: Text(
                  curValue,
                  style: TextStyle(fontWeight: FontWeight.w900, color: lineColor, fontSize: 13),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          // STATS STRIP (Min / Max / Window)
          Row(
            children: [
              Text("Min: $minValue", style: TextStyle(fontSize: 10, color: isDark ? Colors.grey : const Color(0xFF64748B), fontWeight: FontWeight.w600)),
              const SizedBox(width: 16),
              Text("Max: $maxValue", style: TextStyle(fontSize: 10, color: isDark ? Colors.grey : const Color(0xFF64748B), fontWeight: FontWeight.w600)),
              const Spacer(),
              const Text("2s live stream", style: TextStyle(fontSize: 10, color: Colors.green, fontWeight: FontWeight.bold)),
            ],
          ),
          const SizedBox(height: 16),
          SizedBox(
            height: 220,
            child: spots.isEmpty
                ? const Center(child: Text("No telemetry data points available"))
                : LineChart(
                    LineChartData(
                      minY: minY,
                      maxY: maxY,
                      gridData: FlGridData(
                        show: true,
                        drawVerticalLine: false,
                        getDrawingHorizontalLine: (value) => FlLine(
                          color: isDark ? Colors.white10 : Colors.black.withValues(alpha: 0.05),
                          strokeWidth: 1,
                        ),
                      ),
                      titlesData: const FlTitlesData(
                        topTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        bottomTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        rightTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                      ),
                      borderData: FlBorderData(
                        show: true,
                        border: Border(
                          bottom: BorderSide(color: isDark ? Colors.grey.shade800 : const Color(0xFFE2E8F0)),
                          left: BorderSide(color: isDark ? Colors.grey.shade800 : const Color(0xFFE2E8F0)),
                        ),
                      ),
                      extraLinesData: ExtraLinesData(horizontalLines: horizontalLines ?? []),
                      lineBarsData: [
                        LineChartBarData(
                          spots: spots,
                          isCurved: true,
                          color: lineColor,
                          barWidth: 2.5,
                          dotData: FlDotData(
                            show: spots.length <= 15,
                            getDotPainter: (spot, percent, barData, index) => FlDotCirclePainter(
                              radius: 2.5,
                              color: lineColor,
                              strokeColor: Colors.white,
                              strokeWidth: 1,
                            ),
                          ),
                          belowBarData: BarAreaData(
                            show: true,
                            color: lineColor.withValues(alpha: 0.12),
                          ),
                        ),
                      ],
                    ),
                  ),
          ),
        ],
      ),
    );
  }

  Widget _buildOverviewChartCard(
    bool isDark,
    Color primaryColor,
    List<FlSpot> tempSpots,
    List<FlSpot> phSpots,
    double curTemp,
    double curPh,
  ) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: isDark ? const Color(0xFF1E293B) : Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: isDark ? Colors.transparent : const Color(0xFFE2E8F0)),
        boxShadow: isDark ? [] : [BoxShadow(color: Colors.black.withValues(alpha: 0.03), blurRadius: 6, offset: const Offset(0, 3))],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text("Live Water Conditions (Temp & pH)", style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    const SizedBox(height: 2),
                    Text("Dual real-time stream • Auto-updated every 2s", style: TextStyle(fontSize: 11, color: isDark ? Colors.grey : const Color(0xFF64748B))),
                  ],
                ),
              ),
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 3),
                    decoration: BoxDecoration(
                      color: const Color(0xFFEF4444).withValues(alpha: 0.15),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text("$curTemp°C", style: const TextStyle(color: Color(0xFFEF4444), fontSize: 11, fontWeight: FontWeight.bold)),
                  ),
                  const SizedBox(width: 6),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 3),
                    decoration: BoxDecoration(
                      color: const Color(0xFF0EA5E9).withValues(alpha: 0.15),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text("pH $curPh", style: const TextStyle(color: Color(0xFF0EA5E9), fontSize: 11, fontWeight: FontWeight.bold)),
                  ),
                ],
              ),
            ],
          ),
          const SizedBox(height: 16),
          SizedBox(
            height: 220,
            child: tempSpots.isEmpty
                ? const Center(child: Text("No telemetry data points available"))
                : LineChart(
                    LineChartData(
                      gridData: FlGridData(
                        show: true,
                        drawVerticalLine: false,
                        getDrawingHorizontalLine: (value) => FlLine(
                          color: isDark ? Colors.white10 : Colors.black.withValues(alpha: 0.05),
                          strokeWidth: 1,
                        ),
                      ),
                      titlesData: const FlTitlesData(
                        topTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        bottomTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        rightTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                      ),
                      borderData: FlBorderData(
                        show: true,
                        border: Border(
                          bottom: BorderSide(color: isDark ? Colors.grey.shade800 : const Color(0xFFE2E8F0)),
                          left: BorderSide(color: isDark ? Colors.grey.shade800 : const Color(0xFFE2E8F0)),
                        ),
                      ),
                      lineBarsData: [
                        LineChartBarData(
                          spots: tempSpots,
                          isCurved: true,
                          color: const Color(0xFFEF4444),
                          barWidth: 2.5,
                          dotData: const FlDotData(show: false),
                        ),
                        LineChartBarData(
                          spots: phSpots,
                          isCurved: true,
                          color: const Color(0xFF0EA5E9),
                          barWidth: 2.5,
                          dotData: const FlDotData(show: false),
                        ),
                      ],
                    ),
                  ),
          ),
          const SizedBox(height: 12),
          const Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.circle, color: Color(0xFFEF4444), size: 10),
              SizedBox(width: 4),
              Text("Water Temp (°C)", style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
              SizedBox(width: 20),
              Icon(Icons.circle, color: Color(0xFF0EA5E9), size: 10),
              SizedBox(width: 4),
              Text("pH Level", style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildRiskTrendChartCard(bool isDark, Color primaryColor, List<FlSpot> riskSpots) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: isDark ? const Color(0xFF1E293B) : Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: isDark ? Colors.transparent : const Color(0xFFE2E8F0)),
        boxShadow: isDark ? [] : [BoxShadow(color: Colors.black.withValues(alpha: 0.03), blurRadius: 6, offset: const Offset(0, 3))],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text("📊 Water Quality Risk Trend", style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
          const SizedBox(height: 2),
          Text("Continuous risk score (0-100) • Live 2s assessment", style: TextStyle(fontSize: 11, color: isDark ? Colors.grey : const Color(0xFF64748B))),
          const SizedBox(height: 16),
          SizedBox(
            height: 240,
            child: riskSpots.isEmpty
                ? const Center(child: Text("No data"))
                : LineChart(
                    LineChartData(
                      minY: 0,
                      maxY: 100,
                      gridData: const FlGridData(show: false),
                      titlesData: const FlTitlesData(
                        topTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        bottomTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                        rightTitles: AxisTitles(sideTitles: SideTitles(showTitles: false)),
                      ),
                      borderData: FlBorderData(
                        show: true,
                        border: Border(
                          bottom: BorderSide(color: isDark ? Colors.grey.shade800 : const Color(0xFFE2E8F0)),
                          left: BorderSide(color: isDark ? Colors.grey.shade800 : const Color(0xFFE2E8F0)),
                        ),
                      ),
                      extraLinesData: ExtraLinesData(
                        horizontalLines: [
                          HorizontalLine(
                            y: 10,
                            color: const Color(0xFF10B981).withValues(alpha: 0.15),
                            strokeWidth: 20,
                            label: HorizontalLineLabel(
                              show: true,
                              alignment: Alignment.topLeft,
                              padding: const EdgeInsets.only(left: 4, bottom: 4),
                              labelResolver: (_) => 'Optimal',
                              style: const TextStyle(color: Color(0xFF10B981), fontSize: 10, fontWeight: FontWeight.bold),
                            ),
                          ),
                          HorizontalLine(
                            y: 35,
                            color: const Color(0xFFF59E0B).withValues(alpha: 0.15),
                            strokeWidth: 30,
                            label: HorizontalLineLabel(
                              show: true,
                              alignment: Alignment.topLeft,
                              padding: const EdgeInsets.only(left: 4, bottom: 4),
                              labelResolver: (_) => 'Warning',
                              style: const TextStyle(color: Color(0xFFF59E0B), fontSize: 10, fontWeight: FontWeight.bold),
                            ),
                          ),
                          HorizontalLine(
                            y: 75,
                            color: const Color(0xFFEF4444).withValues(alpha: 0.15),
                            strokeWidth: 50,
                            label: HorizontalLineLabel(
                              show: true,
                              alignment: Alignment.topLeft,
                              padding: const EdgeInsets.only(left: 4, bottom: 4),
                              labelResolver: (_) => 'Critical',
                              style: const TextStyle(color: Color(0xFFEF4444), fontSize: 10, fontWeight: FontWeight.bold),
                            ),
                          ),
                        ],
                      ),
                      lineBarsData: [
                        LineChartBarData(
                          spots: riskSpots,
                          isCurved: true,
                          color: isDark ? Colors.white : const Color(0xFF1E293B),
                          barWidth: 2.5,
                          dotData: const FlDotData(show: false),
                        ),
                      ],
                    ),
                  ),
          ),
        ],
      ),
    );
  }

  Widget _buildActiveChart(
    bool isDark,
    Color primaryColor,
    List<FlSpot> tempSpots,
    List<FlSpot> phSpots,
    List<FlSpot> waterLevelSpots,
    List<FlSpot> turbSpots,
    List<FlSpot> riskSpots,
    List<BarChartGroupData> turbBars,
    double curTemp,
    double curPh,
    double curWl,
    double curTurb,
    double minTemp,
    double maxTemp,
    double minPh,
    double maxPh,
    double minWl,
    double maxWl,
    double minTurb,
    double maxTurb,
  ) {
    switch (_selectedChartTab) {
      case 1: // Temperature (°C)
        return _buildSingleLineChartCard(
          title: "Water Temperature Trend",
          subtitle: "Target range: 26.0 - 33.0 °C • Live tracking",
          curValue: "$curTemp °C",
          minValue: "${minTemp == 999 ? curTemp : minTemp.toStringAsFixed(1)} °C",
          maxValue: "${maxTemp == -999 ? curTemp : maxTemp.toStringAsFixed(1)} °C",
          lineColor: const Color(0xFFEF4444),
          spots: tempSpots,
          isDark: isDark,
          minY: (minTemp - 2).clamp(10.0, 45.0),
          maxY: (maxTemp + 2).clamp(25.0, 50.0),
          horizontalLines: [
            HorizontalLine(
              y: 26.0,
              color: Colors.green.withValues(alpha: 0.4),
              strokeWidth: 1.5,
              dashArray: [5, 5],
              label: HorizontalLineLabel(
                show: true,
                alignment: Alignment.topRight,
                labelResolver: (_) => 'Min Opt (26°C)',
                style: const TextStyle(color: Colors.green, fontSize: 9, fontWeight: FontWeight.bold),
              ),
            ),
            HorizontalLine(
              y: 33.0,
              color: Colors.redAccent.withValues(alpha: 0.4),
              strokeWidth: 1.5,
              dashArray: [5, 5],
              label: HorizontalLineLabel(
                show: true,
                alignment: Alignment.topRight,
                labelResolver: (_) => 'Max Opt (33°C)',
                style: const TextStyle(color: Colors.redAccent, fontSize: 9, fontWeight: FontWeight.bold),
              ),
            ),
          ],
        );

      case 2: // pH Level
        return _buildSingleLineChartCard(
          title: "pH Level Trend",
          subtitle: "Target range: 7.0 - 8.5 • Biological balance",
          curValue: "$curPh",
          minValue: minPh == 999 ? "$curPh" : minPh.toStringAsFixed(2),
          maxValue: maxPh == -999 ? "$curPh" : maxPh.toStringAsFixed(2),
          lineColor: const Color(0xFF0EA5E9),
          spots: phSpots,
          isDark: isDark,
          minY: (minPh - 0.5).clamp(4.0, 14.0),
          maxY: (maxPh + 0.5).clamp(7.0, 14.0),
          horizontalLines: [
            HorizontalLine(
              y: 7.0,
              color: Colors.green.withValues(alpha: 0.4),
              strokeWidth: 1.5,
              dashArray: [5, 5],
              label: HorizontalLineLabel(
                show: true,
                alignment: Alignment.topRight,
                labelResolver: (_) => 'Neutral (7.0)',
                style: const TextStyle(color: Colors.green, fontSize: 9, fontWeight: FontWeight.bold),
              ),
            ),
            HorizontalLine(
              y: 8.5,
              color: Colors.orange.withValues(alpha: 0.4),
              strokeWidth: 1.5,
              dashArray: [5, 5],
              label: HorizontalLineLabel(
                show: true,
                alignment: Alignment.topRight,
                labelResolver: (_) => 'Max Safe (8.5)',
                style: const TextStyle(color: Colors.orange, fontSize: 9, fontWeight: FontWeight.bold),
              ),
            ),
          ],
        );

      case 3: // Water Level (cm)
        return _buildSingleLineChartCard(
          title: "Water Level Trend",
          subtitle: "Real-time ultrasonic water depth • Centimeters",
          curValue: "$curWl cm",
          minValue: minWl == 999 ? "$curWl cm" : "${minWl.toStringAsFixed(1)} cm",
          maxValue: maxWl == -999 ? "$curWl cm" : "${maxWl.toStringAsFixed(1)} cm",
          lineColor: const Color(0xFF10B981),
          spots: waterLevelSpots,
          isDark: isDark,
          minY: (minWl - 2).clamp(0.0, 100.0),
          maxY: (maxWl + 2).clamp(5.0, 100.0),
          horizontalLines: [
            HorizontalLine(
              y: 15.0,
              color: const Color(0xFF10B981).withValues(alpha: 0.4),
              strokeWidth: 1.5,
              dashArray: [5, 5],
              label: HorizontalLineLabel(
                show: true,
                alignment: Alignment.topRight,
                labelResolver: (_) => 'Nominal (15cm)',
                style: const TextStyle(color: Color(0xFF10B981), fontSize: 9, fontWeight: FontWeight.bold),
              ),
            ),
          ],
        );

      case 4: // Turbidity (NTU)
        return _buildSingleLineChartCard(
          title: "Turbidity (Water Murkiness) Trend",
          subtitle: "Target: ≤ 80 NTU (Warning > 80, Hazard > 100)",
          curValue: "$curTurb NTU",
          minValue: minTurb == 999 ? "$curTurb NTU" : "${minTurb.toStringAsFixed(1)} NTU",
          maxValue: maxTurb == -999 ? "$curTurb NTU" : "${maxTurb.toStringAsFixed(1)} NTU",
          lineColor: const Color(0xFFF59E0B),
          spots: turbSpots,
          isDark: isDark,
          minY: (minTurb - 5).clamp(0.0, 200.0),
          maxY: (maxTurb + 10).clamp(50.0, 250.0),
          horizontalLines: [
            HorizontalLine(
              y: 80.0,
              color: Colors.orange.withValues(alpha: 0.5),
              strokeWidth: 1.5,
              dashArray: [5, 5],
              label: HorizontalLineLabel(
                show: true,
                alignment: Alignment.topRight,
                labelResolver: (_) => 'Warn (80 NTU)',
                style: const TextStyle(color: Colors.orange, fontSize: 9, fontWeight: FontWeight.bold),
              ),
            ),
            HorizontalLine(
              y: 100.0,
              color: Colors.redAccent.withValues(alpha: 0.5),
              strokeWidth: 1.5,
              dashArray: [5, 5],
              label: HorizontalLineLabel(
                show: true,
                alignment: Alignment.topRight,
                labelResolver: (_) => 'Danger (100 NTU)',
                style: const TextStyle(color: Colors.redAccent, fontSize: 9, fontWeight: FontWeight.bold),
              ),
            ),
          ],
        );

      case 5: // Water Quality Risk Trend
        return _buildRiskTrendChartCard(isDark, primaryColor, riskSpots);

      case 0: // Overview (Dual-Axis Temp + pH)
      default:
        return _buildOverviewChartCard(isDark, primaryColor, tempSpots, phSpots, curTemp, curPh);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_isLoading) return const Center(child: CircularProgressIndicator());
    if (_activeDeviceSn == null) return const Center(child: Text("No assigned pond nodes."));

    final isDark = Theme.of(context).brightness == Brightness.dark;
    final primaryColor = Theme.of(context).primaryColor;

    double temp = (_latest?['temperature'] as num?)?.toDouble() ?? 0.0;
    double ph = (_latest?['ph'] as num?)?.toDouble() ?? 0.0;
    double turb = (_latest?['turbidity'] as num?)?.toDouble() ?? 0.0;
    double lvl = (_latest?['water_level_cm'] as num?)?.toDouble() ?? 0.0;
    
    double length = (_device?['length'] as num?)?.toDouble() ?? 0.0;
    double width = (_device?['width'] as num?)?.toDouble() ?? 0.0;
    double depth = (_device?['depth'] as num?)?.toDouble() ?? 0.0;
    int fishCount = (_device?['fish_count'] as num?)?.toInt() ?? 0;
    String fishType = _device?['fish_type'] ?? 'Tilapia';
    double volume = length * width * depth;
    
    final aiStatus = _evaluateEnvironment(temp, ph, turb);

    List<FlSpot> tempSpots = [];
    List<FlSpot> phSpots = [];
    List<FlSpot> waterLevelSpots = [];
    List<FlSpot> turbSpots = [];
    List<FlSpot> riskSpots = [];
    List<BarChartGroupData> turbBars = [];

    double minTemp = 999, maxTemp = -999;
    double minPh = 999, maxPh = -999;
    double minWl = 999, maxWl = -999;
    double minTurb = 999, maxTurb = -999;

    if (_history.isNotEmpty) {
      final chronologicalHistory = _history.reversed.toList();
      for (int i = 0; i < chronologicalHistory.length; i++) {
        var item = chronologicalHistory[i];
        double t = ((item['temperature'] ?? 0) as num).toDouble();
        double p = ((item['ph'] ?? 0) as num).toDouble();
        double tb = ((item['turbidity'] ?? 0) as num).toDouble();
        double wl = ((item['water_level_cm'] ?? 15.0) as num).toDouble();
        double r = _calculateContinuousRiskScore(item);

        if (t < minTemp) minTemp = t;
        if (t > maxTemp) maxTemp = t;
        if (p < minPh) minPh = p;
        if (p > maxPh) maxPh = p;
        if (wl < minWl) minWl = wl;
        if (wl > maxWl) maxWl = wl;
        if (tb < minTurb) minTurb = tb;
        if (tb > maxTurb) maxTurb = tb;
        
        tempSpots.add(FlSpot(i.toDouble(), t));
        phSpots.add(FlSpot(i.toDouble(), p));
        waterLevelSpots.add(FlSpot(i.toDouble(), wl));
        turbSpots.add(FlSpot(i.toDouble(), tb));
        riskSpots.add(FlSpot(i.toDouble(), r));
        turbBars.add(BarChartGroupData(
          x: i,
          barRods: [BarChartRodData(toY: tb, color: tb > 80 ? Colors.orange : const Color(0xFF93C5FD), width: 8, borderRadius: BorderRadius.circular(3))]
        ));
      }
    }

    return RefreshIndicator(
      onRefresh: _loadData,
      child: ListView(
        padding: const EdgeInsets.all(16.0),
        children: [
          buildFriendlyGuideBanner(
            context,
            "Green means your pond water is safe. Yellow means watch closely. Red means take action right away.",
            "Berde = Ligtas ang tubig. Dilaw = Bantayan ang palaisdaan. Pula = Kumilos agad para sa mga isda.",
          ),
          // =========================================================
          // 0. LOCAL WEATHER & 24H ACID-RUNOFF EARLY WARNING BANNER
          // =========================================================
          if (_weather != null) ...[
            Text("🌤️ ${tr('Local Weather', 'Lokal na Panahon')} (${_device?['location'] ?? 'Angono, Rizal'})", style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: primaryColor)),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(child: _buildMetricCard(tr("AIR TEMP", "INIT NG HANGIN"), "${_weather!['temperature_2m']} °C", isDark)),
                const SizedBox(width: 8),
                Expanded(child: _buildMetricCard(tr("HUMIDITY", "HALUMIGMIG"), "${_weather!['relative_humidity_2m']} %", isDark)),
                const SizedBox(width: 8),
                Expanded(child: _buildMetricCard(tr("WIND", "HANGIN"), "${_weather!['wind_speed_10m']} km/h", isDark)),
              ],
            ),
            const SizedBox(height: 8),
            Builder(
              builder: (context) {
                final rainMm = ((_weather!['rain_24h_mm'] ?? 0.0) as num).toDouble();
                final rainProb = ((_weather!['max_rain_prob'] ?? 0) as num).toInt();
                final isHighRain = rainMm >= 15.0 || rainProb >= 75;
                final isModRain = !isHighRain && (rainMm >= 5.0 || rainProb >= 45);
                final rainColor = isHighRain
                    ? Colors.redAccent
                    : (isModRain ? Colors.orangeAccent : const Color(0xFF0EA5E9));
                final limeKg = isHighRain
                    ? (volume * 0.10).toStringAsFixed(1)
                    : (volume * 0.05).toStringAsFixed(1);
                final rainTitle = isHighRain
                    ? tr("🌧️ 24h Heavy Rain & Acid-Runoff Warning ($rainMm mm • $rainProb%)", "🌧️ Babala sa Malakas na Ulan at Asido ($rainMm mm • $rainProb%)")
                    : isModRain
                        ? tr("🌦️ 24h Moderate Rain & pH Buffer Watch ($rainMm mm • $rainProb%)", "🌦️ Paalala sa Katamtamang Ulan ($rainMm mm • $rainProb%)")
                        : tr("☀️ 24h Rainfall & Acid-Runoff Outlook: Clear ($rainMm mm • $rainProb%)", "☀️ Taya ng Ulan sa 24 Oras: Maayos ($rainMm mm • $rainProb%)");
                final rainAction = isHighRain
                    ? tr("Pre-apply $limeKg kg Agricultural Lime (Apog) on dikes for ${volume.toStringAsFixed(0)} m³ pond & check overflow screens.", "Maglagay ng $limeKg kg na Apog sa pilapil para sa ${volume.toStringAsFixed(0)} m³ na palaisdaan at suriin ang mga lambat.")
                    : isModRain
                        ? tr("Prepare $limeKg kg standby Lime (Apog) buffer & reduce feeding by 25% during heavy showers.", "Maghanda ng $limeKg kg na Apog at bawasan ng 25% ang pakain habang umuulan.")
                        : tr("Low acid-rain runoff risk in Angono / Laguna de Bay over the next 24 hours.", "Mababa ang panganib ng ulan sa susunod na 24 oras.");

                return Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: rainColor.withValues(alpha: 0.12),
                    border: Border(left: BorderSide(color: rainColor, width: 4)),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        rainTitle,
                        style: TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.bold,
                          color: isDark ? Colors.white : const Color(0xFF0F172A),
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        rainAction,
                        style: TextStyle(
                          fontSize: 11,
                          color: isDark ? Colors.white70 : const Color(0xFF334155),
                        ),
                      ),
                    ],
                  ),
                );
              },
            ),
            const SizedBox(height: 24),
          ],
          
          // =========================================================
          // 1. LIVE TELEMETRY HEADER WITH 2-SECOND PULSE BADGE
          // =========================================================
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text("📡 ${tr('Live Telemetry & Quality', 'Kasalukuyang Sukat ng Tubig')}", style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: primaryColor)),
                    const SizedBox(height: 2),
                    Text(
                      _isAutoRefresh
                          ? tr("Real-time streaming • 2s auto-refresh", "Live na pagbabasa • Awtomatikong nag-a-update")
                          : tr("Stream paused • Tap badge to resume", "Naka-pause • Pindutin upang ituloy"),
                      style: TextStyle(fontSize: 11, color: isDark ? Colors.grey : const Color(0xFF64748B)),
                    ),
                  ],
                ),
              ),
              InkWell(
                onTap: () {
                  setState(() {
                    _isAutoRefresh = !_isAutoRefresh;
                    if (_isAutoRefresh) {
                      _startLiveStream();
                    } else {
                      _telemetryTimer?.cancel();
                    }
                  });
                },
                borderRadius: BorderRadius.circular(20),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                  decoration: BoxDecoration(
                    color: _isAutoRefresh ? Colors.green.withValues(alpha: 0.15) : Colors.grey.withValues(alpha: 0.15),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: _isAutoRefresh ? Colors.green : Colors.grey, width: 1.2),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Container(
                        width: 8,
                        height: 8,
                        decoration: BoxDecoration(
                          color: _isAutoRefresh ? Colors.green : Colors.grey,
                          shape: BoxShape.circle,
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(
                        _isAutoRefresh ? "2s LIVE" : "PAUSED",
                        style: TextStyle(
                          color: _isAutoRefresh ? Colors.green : Colors.grey,
                          fontSize: 11,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(width: 4),
                      Icon(
                        _isAutoRefresh ? Icons.pause : Icons.play_arrow,
                        size: 14,
                        color: _isAutoRefresh ? Colors.green : Colors.grey,
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: (aiStatus['color'] as Color).withValues(alpha: 0.15),
              border: Border(left: BorderSide(color: aiStatus['color'], width: 4)),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Row(
              children: [
                Text(aiStatus['icon'], style: const TextStyle(fontSize: 24)),
                const SizedBox(width: 12),
                Expanded(child: Text(aiStatus['msg'], style: TextStyle(fontWeight: FontWeight.bold, color: isDark ? Colors.white : Colors.black87))),
              ],
            ),
          ),
          const SizedBox(height: 16),
          
          // =========================================================
          // 2. 2x2 LIVE SENSOR METRICS (Tracking 4 parameters)
          // =========================================================
          Row(
            children: [
              Expanded(child: _buildMetricCard(tr("WATER TEMP", "TEMPERATURA"), "$temp °C", isDark, subtitle: tr("Target: 26 - 33°C", "Tamang Sukat: 26 - 33°C"), color: const Color(0xFFEF4444))),
              const SizedBox(width: 8),
              Expanded(child: _buildMetricCard(tr("pH LEVEL", "ANTAS NG pH"), "$ph", isDark, subtitle: tr("Target: 7.0 - 8.5", "Tamang Sukat: 7.0 - 8.5"), color: const Color(0xFF0EA5E9))),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(child: _buildMetricCard(tr("WATER LEVEL", "LALIM NG TUBIG"), "$lvl cm", isDark, subtitle: tr("Baseline: 15 cm", "Karaniwan: 15 cm"), color: const Color(0xFF10B981))),
              const SizedBox(width: 8),
              Expanded(child: _buildMetricCard(tr("TURBIDITY", "LABO NG TUBIG"), "$turb NTU", isDark, subtitle: tr("Threshold: ≤ 80 NTU", "Ligtas: ≤ 80 NTU"), color: const Color(0xFFF59E0B))),
            ],
          ),
          const SizedBox(height: 24),

          // =========================================================
          // 3. LIVE WATER QUALITY DASHBOARD CHARTS (2s Stream)
          // =========================================================
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text("🌊 ${tr('Water Quality Charts', 'Mga Tsart ng Kalidad ng Tubig')}", style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: primaryColor)),
              Text("${_history.length} ${tr('pts (2s)', 'datos (2s)')}", style: TextStyle(fontSize: 11, color: isDark ? Colors.grey : const Color(0xFF64748B), fontStyle: FontStyle.italic)),
            ],
          ),
          const SizedBox(height: 10),

          // Parameter filter chips
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                _buildChartTabButton(0, tr("Overview (All)", "Lahat (Buod)"), Icons.dashboard_outlined, primaryColor, isDark),
                _buildChartTabButton(1, tr("Temp (°C)", "Temperatura (°C)"), Icons.thermostat, const Color(0xFFEF4444), isDark),
                _buildChartTabButton(2, tr("pH Level", "Antas ng pH"), Icons.science_outlined, const Color(0xFF0EA5E9), isDark),
                _buildChartTabButton(3, tr("Water Level", "Lalim ng Tubig"), Icons.waves, const Color(0xFF10B981), isDark),
                _buildChartTabButton(4, tr("Turbidity", "Labo ng Tubig"), Icons.opacity, const Color(0xFFF59E0B), isDark),
                _buildChartTabButton(5, tr("Risk Trend", "Antas ng Panganib"), Icons.analytics_outlined, Colors.purpleAccent, isDark),
              ],
            ),
          ),
          const SizedBox(height: 12),

          // Render selected live water quality chart
          _buildActiveChart(
            isDark,
            primaryColor,
            tempSpots,
            phSpots,
            waterLevelSpots,
            turbSpots,
            riskSpots,
            turbBars,
            temp,
            ph,
            lvl,
            turb,
            minTemp,
            maxTemp,
            minPh,
            maxPh,
            minWl,
            maxWl,
            minTurb,
            maxTurb,
          ),

          // In Overview mode, also show quick real-time mini-cards for Water Level & Turbidity
          if (_selectedChartTab == 0) ...[
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: _buildMiniTrendCard(
                    title: "WATER LEVEL",
                    value: "$lvl cm",
                    status: lvl >= 12 && lvl <= 20 ? "Normal" : "Check Depth",
                    color: const Color(0xFF10B981),
                    spots: waterLevelSpots,
                    isDark: isDark,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: _buildMiniTrendCard(
                    title: "TURBIDITY",
                    value: "$turb NTU",
                    status: turb <= 80 ? "Clear" : (turb <= 100 ? "Warning" : "Murky"),
                    color: const Color(0xFFF59E0B),
                    spots: turbSpots,
                    isDark: isDark,
                  ),
                ),
              ],
            ),
          ],
          const SizedBox(height: 24),

          // =========================================================
          // 4. POND SPECIFICATIONS
          // =========================================================
          Text("📏 ${tr('Pond Specifications', 'Sukat ng Palaisdaan')}", style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: primaryColor)),
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: isDark ? const Color(0xFF1E293B) : Colors.white,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: isDark ? Colors.transparent : const Color(0xFFE2E8F0)),
            ),
            child: Column(
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    _buildSpecColumn(tr("Species", "Uri ng Isda"), fishType, isDark),
                    _buildSpecColumn(tr("Dimensions", "Sukat"), "${length}x${width}x${depth}m", isDark),
                  ],
                ),
                const SizedBox(height: 16),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    _buildSpecColumn(tr("Volume", "Laki ng Tubig"), "${volume.toStringAsFixed(1)} m³", isDark),
                    _buildSpecColumn(tr("Livestock", "Bilang ng Isda"), "$fishCount ${tr('Fish', 'Isda')}", isDark),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 24),

          // =========================================================
          // 5. ADMIN NETWORK PRIORITY
          // =========================================================
          if (widget.userData['role'] == 'admin' && _allDevices.isNotEmpty) ...[
            Text("🚨 ${tr('Network Risk Rankings', 'Antas ng Panganib sa Palaisdaan')}", style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: primaryColor)),
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: isDark ? const Color(0xFF1E293B) : Colors.white,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: isDark ? Colors.transparent : const Color(0xFFE2E8F0)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: _allDevices.map((dev) {
                  final sn = dev['device_sn'];
                  final score = _calculateContinuousRiskScore(_allLatestReadings[sn]);
                  final style = _getRiskStyling(score);
                  final barColor = style['color'] as Color;
                  final ownerLabel = dev['username'] ?? "F${dev['owner_id']}";
                  
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 16.0),
                    child: Row(
                      children: [
                        Expanded(
                          flex: 3,
                          child: Text(
                            "$ownerLabel (${dev['pond_name']})",
                            style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: isDark ? Colors.white : Colors.black87),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          flex: 7,
                          child: Stack(
                            children: [
                              Container(height: 18, decoration: BoxDecoration(color: barColor.withValues(alpha: 0.1), borderRadius: BorderRadius.circular(4))),
                              FractionallySizedBox(
                                widthFactor: (score / 100).clamp(0.05, 1.0),
                                child: Container(
                                  height: 18,
                                  alignment: Alignment.centerRight,
                                  padding: const EdgeInsets.only(right: 6),
                                  decoration: BoxDecoration(
                                    borderRadius: BorderRadius.circular(4),
                                    color: barColor,
                                  ),
                                  child: Text(
                                    "${score.toInt()}",
                                    style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w900, color: Colors.white),
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  );
                }).toList(),
              ),
            ),
            const SizedBox(height: 24),
          ]
        ],
      ),
    );
  }
}