import "package:flutter/material.dart";

import "data/database.dart";
import "flavor.dart";
import "services/link_monitor.dart";
import "ui/home_screen.dart";

class WmsApp extends StatelessWidget {
  const WmsApp({super.key, required this.flavor, required this.apiBase, this.enableMonitor = true, this.database});

  final AppFlavor flavor;
  final String apiBase;
  final bool enableMonitor;
  final AppDatabase? database;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: "WMS Laredo ${flavorLabel(flavor)}",
      theme: ThemeData(
        brightness: Brightness.dark,
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFFF59E0B), brightness: Brightness.dark),
        useMaterial3: true,
      ),
      home: HomeScreen(
        flavor: flavor,
        apiBase: apiBase,
        monitor: enableMonitor ? LinkMonitor(apiBase: apiBase) : null,
        database: database,
      ),
    );
  }
}
