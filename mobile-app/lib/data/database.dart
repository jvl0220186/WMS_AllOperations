import "package:drift/drift.dart";

part "database.g.dart";

class SyncQueue extends Table {
  IntColumn get id => integer().autoIncrement()();
  TextColumn get idempotencyKey => text()();
  TextColumn get entity => text()();
  TextColumn get operation => text()();
  TextColumn get payloadJson => text()();
  TextColumn get status => text().withDefault(const Constant("PENDING_SYNC"))();
  DateTimeColumn get deviceCapturedAt => dateTime()();
  TextColumn get localPhotoPath => text().nullable()();
}

class CatalogCache extends Table {
  TextColumn get cacheKey => text()();
  TextColumn get payloadJson => text()();
  DateTimeColumn get cachedAt => dateTime()();

  @override
  Set<Column<Object>> get primaryKey => {cacheKey};
}

@DriftDatabase(tables: [SyncQueue, CatalogCache])
class AppDatabase extends _$AppDatabase {
  AppDatabase(super.executor);

  @override
  int get schemaVersion => 1;

  Future<int> enqueue({
    required String idempotencyKey,
    required String entity,
    required String operation,
    required String payloadJson,
    required DateTime deviceCapturedAt,
    String? localPhotoPath,
  }) {
    return into(syncQueue).insert(
      SyncQueueCompanion.insert(
        idempotencyKey: idempotencyKey,
        entity: entity,
        operation: operation,
        payloadJson: payloadJson,
        deviceCapturedAt: deviceCapturedAt,
        localPhotoPath: Value(localPhotoPath),
      ),
    );
  }

  Future<List<SyncQueueData>> pending() {
    return (select(syncQueue)
          ..where((row) => row.status.equals("PENDING_SYNC"))
          ..orderBy([(row) => OrderingTerm.asc(row.deviceCapturedAt), (row) => OrderingTerm.asc(row.id)]))
        .get();
  }
}
