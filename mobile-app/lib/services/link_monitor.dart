import "dart:async";

import "package:http/http.dart" as http;

enum LinkState { online, degraded, offline }

class LinkMonitor {
  LinkMonitor({required this.apiBase, this.interval = const Duration(seconds: 10)});

  final String apiBase;
  final Duration interval;
  final StreamController<LinkState> _states = StreamController<LinkState>.broadcast();
  Timer? _timer;
  LinkState current = LinkState.offline;

  Stream<LinkState> get states => _states.stream;

  void start() {
    _timer ??= Timer.periodic(interval, (_) => ping());
    ping();
  }

  Future<void> ping() async {
    final started = DateTime.now();
    try {
      final response = await http.get(Uri.parse("$apiBase/api/v1/health/ping")).timeout(const Duration(seconds: 3));
      final elapsed = DateTime.now().difference(started);
      current = response.statusCode == 200 && elapsed.inMilliseconds < 500 ? LinkState.online : LinkState.degraded;
    } catch (_) {
      current = LinkState.offline;
    }
    if (!_states.isClosed) _states.add(current);
  }

  Future<void> dispose() async {
    _timer?.cancel();
    await _states.close();
  }
}
