import "package:flutter/material.dart";

import "../data/database.dart";
import "../flavor.dart";
import "../services/link_monitor.dart";

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.flavor, required this.apiBase, this.monitor, this.database});

  final AppFlavor flavor;
  final String apiBase;
  final LinkMonitor? monitor;
  final AppDatabase? database;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int pending = 0;
  LinkState link = LinkState.offline;

  @override
  void initState() {
    super.initState();
    widget.monitor?.states.listen((state) {
      if (mounted) setState(() => link = state);
    });
    widget.monitor?.start();
    _count();
  }

  Future<void> _count() async {
    final database = widget.database;
    if (database == null) return;
    final rows = await database.pending();
    if (mounted) setState(() => pending = rows.length);
  }

  Future<void> _queueSample() async {
    final database = widget.database;
    if (database == null) return;
    await database.enqueue(
      idempotencyKey: DateTime.now().microsecondsSinceEpoch.toString(),
      entity: widget.flavor.name,
      operation: "CHECK_IN",
      payloadJson: "{}",
      deviceCapturedAt: DateTime.now(),
    );
    await _count();
  }

  @override
  void dispose() {
    widget.monitor?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final linkLabel = switch (link) {
      LinkState.online => "En línea",
      LinkState.degraded => "Red degradada",
      LinkState.offline => "Sin enlace",
    };
    return Scaffold(
      appBar: AppBar(title: Text("WMS Laredo · ${flavorLabel(widget.flavor)}")),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(linkLabel, key: const Key("link-state")),
            const SizedBox(height: 8),
            Text("$pending escaneos pendientes de subir", key: const Key("pending-count")),
            const SizedBox(height: 16),
            const Text("La cola local guarda el hecho antes de subir. El orden es FIFO por operación."),
            const SizedBox(height: 16),
            FilledButton(onPressed: widget.database == null ? null : _queueSample, child: const Text("Guardar en cola local")),
          ],
        ),
      ),
    );
  }
}
