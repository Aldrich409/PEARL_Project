import 'package:flutter/material.dart';
import '../main.dart';
import '../services/api_service.dart';
import '../services/app_language.dart';
import 'login_screen.dart';
import 'live_telemetry_screen.dart';
import 'forecast_screen.dart';
import 'network_overview_screen.dart';
import 'records_screen.dart';
import 'settings_screen.dart';
import 'account_management_screen.dart'; // 👈 ADDED IMPORT

class DashboardScreen extends StatefulWidget {
  final Map<String, dynamic> userData;
  const DashboardScreen({super.key, required this.userData});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  String _currentPage = 'Live Telemetry';
  List<dynamic> _devices = [];
  String? _selectedDeviceSn;
  final Set<String> _visitedPages = {'Live Telemetry'};

  @override
  void initState() {
    super.initState();
    _fetchDevices();
  }

  // Fetch the devices so the Admin dropdown has options
  Future<void> _fetchDevices() async {
    final devices = await ApiService.getDevices(widget.userData['id'], widget.userData['role']);
    if (mounted) {
      setState(() {
        _devices = devices;
        if (_devices.isNotEmpty) {
          _selectedDeviceSn = _devices[0]['device_sn'];
        }
      });
    }
  }

  void _logout() async {
    await ApiService.logout();
    if (mounted) {
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (context) => const LoginScreen()),
      );
    }
  }

  static const List<String> _pageOrder = [
    'Live Telemetry',
    'Breeding Forecast',
    'Fish Species & Thresholds',
    'Network Overview',
    'Telemetry Records',
    'System Settings',
    'Account Management',
  ];

  void _selectPage(String page) {
    setState(() {
      _currentPage = page;
      _visitedPages.add(page);
    });
  }

  Widget _buildPageWidget(String page) {
    switch (page) {
      case 'Live Telemetry':
        return LiveTelemetryScreen(userData: widget.userData, activeDeviceSn: _selectedDeviceSn);
      case 'Breeding Forecast':
        return ForecastScreen(userData: widget.userData, activeDeviceSn: _selectedDeviceSn);
      case 'Fish Species & Thresholds':
        return SettingsScreen(userData: widget.userData, activeDeviceSn: _selectedDeviceSn, fishOnlyMode: true);
      case 'Network Overview':
        return NetworkOverviewScreen(userData: widget.userData);
      case 'Telemetry Records':
        return RecordsScreen(userData: widget.userData, activeDeviceSn: _selectedDeviceSn);
      case 'System Settings':
        return SettingsScreen(userData: widget.userData, activeDeviceSn: _selectedDeviceSn, fishOnlyMode: false);
      case 'Account Management':
        return AccountManagementScreen(userData: widget.userData);
      default:
        return const Center(child: Text('Page Not Found'));
    }
  }

  Widget _buildBody() {
    final activeIndex = _pageOrder.indexOf(_currentPage);
    return IndexedStack(
      index: activeIndex >= 0 ? activeIndex : 0,
      children: _pageOrder.map((page) {
        if (!_visitedPages.contains(page)) {
          return const SizedBox.shrink();
        }
        return _buildPageWidget(page);
      }).toList(),
    );
  }

  String _pageTitle(String page) {
    switch (page) {
      case 'Live Telemetry':
        return tr('Live Telemetry', 'Kasalukuyang Sukat');
      case 'Breeding Forecast':
        return tr('Breeding Forecast', 'Hula sa Pagpaparami');
      case 'Fish Species & Thresholds':
        return tr('Fish Species & Thresholds', 'Uri ng Isda at Limitasyon');
      case 'Network Overview':
        return tr('Network Overview', 'Lahat ng Palaisdaan');
      case 'Telemetry Records':
        return tr('Telemetry Records', 'Mga Talaan ng Tubig');
      case 'Account Management':
        return tr('Account Management', 'Pamamahala ng Account');
      case 'System Settings':
        return tr('System Settings', 'Mga Setting ng Sistema');
      default:
        return page;
    }
  }

  @override
  Widget build(BuildContext context) {
    final role = widget.userData['role'] ?? 'farmer';
    final username = widget.userData['username'] ?? 'User';
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final primaryColor = Theme.of(context).primaryColor;

    return Scaffold(
      appBar: AppBar(
        title: Text(_pageTitle(_currentPage)),
        centerTitle: true,
        actions: [
          TextButton.icon(
            onPressed: toggleAppLanguage,
            icon: Icon(Icons.translate, size: 18, color: primaryColor),
            label: Text(
              isFilipino ? 'FIL' : 'EN',
              style: TextStyle(fontWeight: FontWeight.bold, color: primaryColor),
            ),
          ),
          IconButton(
            icon: Icon(isDark ? Icons.light_mode : Icons.dark_mode),
            tooltip: isDark ? tr('Switch to Light Mode', 'Lumipat sa Maliwanag') : tr('Switch to Dark Mode', 'Lumipat sa Madilim'),
            onPressed: toggleAppTheme,
          ),
          // 🚀 ADMIN ONLY: Active Node Selector Dropdown
          if (role == 'admin' && _devices.isNotEmpty)
            PopupMenuButton<String>(
              icon: const Icon(Icons.sensors),
              tooltip: 'Select Active Node',
              onSelected: (String newValue) {
                setState(() => _selectedDeviceSn = newValue);
              },
              itemBuilder: (BuildContext context) {
                return _devices.map<PopupMenuItem<String>>((dynamic dev) {
                  final ownerName = dev['username'] ?? "Farmer ${dev['owner_id']}";
                  return PopupMenuItem<String>(
                    value: dev['device_sn'],
                    child: Text(
                      "$ownerName (${dev['pond_name']} • ${dev['fish_type'] ?? 'Tilapia'})",
                      style: TextStyle(
                        fontWeight: _selectedDeviceSn == dev['device_sn'] ? FontWeight.bold : FontWeight.normal,
                        color: _selectedDeviceSn == dev['device_sn'] ? primaryColor : null,
                      ),
                    ),
                  );
                }).toList();
              },
            ),
        ],
      ),
      drawer: Drawer(
        backgroundColor: isDark ? const Color(0xFF16213E) : const Color(0xFFF0F9FF),
        child: ListView(
          padding: EdgeInsets.zero,
          children: [
            DrawerHeader(
              decoration: BoxDecoration(
                color: isDark ? const Color(0xFF1A1A2E) : const Color(0xFFE0F2FE),
                border: Border(bottom: BorderSide(color: isDark ? const Color(0xFF2A2A4A) : const Color(0xFFBAE6FD))),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  const Text('🐟 PEARL System', style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Text('User: $username', style: const TextStyle(fontSize: 16)),
                  Text('Role: ${role.toString().toUpperCase()}', style: TextStyle(fontSize: 12, color: primaryColor, fontWeight: FontWeight.bold)),
                ],
              ),
            ),
            ListTile(
              leading: const Icon(Icons.analytics_outlined),
              title: Text(tr('Live Telemetry', 'Kasalukuyang Sukat')),
              selected: _currentPage == 'Live Telemetry',
              selectedColor: primaryColor,
              onTap: () {
                _selectPage('Live Telemetry');
                Navigator.pop(context);
              },
            ),
            ListTile(
              leading: const Icon(Icons.online_prediction),
              title: Text(tr('Breeding Forecast', 'Hula sa Pagpaparami')),
              selected: _currentPage == 'Breeding Forecast',
              selectedColor: primaryColor,
              onTap: () {
                _selectPage('Breeding Forecast');
                Navigator.pop(context);
              },
            ),
            ListTile(
              leading: const Icon(Icons.pets),
              title: Text(tr('Fish Species & Thresholds', 'Uri ng Isda at Limitasyon')),
              selected: _currentPage == 'Fish Species & Thresholds',
              selectedColor: primaryColor,
              onTap: () {
                _selectPage('Fish Species & Thresholds');
                Navigator.pop(context);
              },
            ),
            if (role == 'admin')
              ListTile(
                leading: const Icon(Icons.public),
                title: Text(tr('Network Overview', 'Lahat ng Palaisdaan')),
                selected: _currentPage == 'Network Overview',
                selectedColor: primaryColor,
                onTap: () {
                  _selectPage('Network Overview');
                  Navigator.pop(context);
                },
              ),
            ListTile(
              leading: const Icon(Icons.folder_open),
              title: Text(tr('Telemetry Records', 'Mga Talaan ng Tubig')),
              selected: _currentPage == 'Telemetry Records',
              selectedColor: primaryColor,
              onTap: () {
                _selectPage('Telemetry Records');
                Navigator.pop(context);
              },
            ),
            const Divider(),
            
            // 👈 ADDED ACCOUNT MANAGEMENT BUTTON
            ListTile(
              leading: const Icon(Icons.manage_accounts),
              title: Text(tr('Account Management', 'Pamamahala ng Account')),
              selected: _currentPage == 'Account Management',
              selectedColor: primaryColor,
              onTap: () {
                _selectPage('Account Management');
                Navigator.pop(context);
              },
            ),
            
            ListTile(
              leading: const Icon(Icons.settings),
              title: Text(tr('System Settings', 'Mga Setting ng Sistema')),
              selected: _currentPage == 'System Settings',
              selectedColor: primaryColor,
              onTap: () {
                _selectPage('System Settings');
                Navigator.pop(context);
              },
            ),
            SwitchListTile(
              secondary: Icon(Icons.translate, color: primaryColor),
              title: Text(isFilipino ? 'Wika: Filipino' : 'Language: English'),
              value: isFilipino,
              activeThumbColor: primaryColor,
              onChanged: (val) => setAppLanguage(val ? 'fil' : 'en'),
            ),
            SwitchListTile(
              secondary: Icon(isDark ? Icons.dark_mode : Icons.light_mode, color: primaryColor),
              title: Text(isDark ? tr('Dark Mode', 'Madilim na Tema') : tr('Light Mode', 'Maliwanag na Tema')),
              value: isDark,
              activeThumbColor: primaryColor,
              onChanged: (val) => setAppTheme(val),
            ),
            ListTile(
              leading: const Icon(Icons.logout, color: Colors.redAccent),
              title: Text(tr('Logout', 'Mag-log Out'), style: const TextStyle(color: Colors.redAccent)),
              onTap: _logout,
            ),
          ],
        ),
      ),
      body: _buildBody(),
    );
  }
}