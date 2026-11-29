import "dart:ffi";
import "dart:io";

import "package:drift/native.dart";
import "package:flutter_test/flutter_test.dart";
import "package:sqlite3/open.dart";
import "package:wms_laredo/app.dart";
import "package:wms_laredo/data/database.dart";
import "package:wms_laredo/flavor.dart";

DynamicLibrary _openHostSqlite() => DynamicLibrary.open("libsqlite3.so.0");

void main() {
  if (Platform.isLinux) {
    open.overrideFor(OperatingSystem.linux, _openHostSqlite);
  }
  test("la cola guarda el escaneo como pendiente", () async {
    final database = AppDatabase(NativeDatabase.memory());
    addTearDown(database.close);
    await database.enqueue(
      idempotencyKey: "11111111-1111-1111-1111-111111111111",
      entity: "yard",
      operation: "CHECK_IN",
      payloadJson: '{"trailer_number":"TR-1"}',
      deviceCapturedAt: DateTime.utc(2026, 11, 28, 12),
    );
    final rows = await database.pending();
    expect(rows, hasLength(1));
    expect(rows.single.status, "PENDING_SYNC");
    expect(rows.single.operation, "CHECK_IN");
  });

  testWidgets("el esqueleto de guardia muestra la cola", (tester) async {
    final database = AppDatabase(NativeDatabase.memory());
    addTearDown(database.close);
    await tester.pumpWidget(
      WmsApp(
        flavor: AppFlavor.guardia,
        apiBase: "http://127.0.0.1:9",
        enableMonitor: false,
        database: database,
      ),
    );
    expect(find.text("WMS Laredo · Guardia"), findsOneWidget);
    expect(find.text("0 escaneos pendientes de subir"), findsOneWidget);
    await tester.tap(find.text("Guardar en cola local"));
    await tester.pumpAndSettle();
    expect(find.text("1 escaneos pendientes de subir"), findsOneWidget);
  });
}
