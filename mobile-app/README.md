# App de piso

Un proyecto Flutter, tres sabores. La base local es Drift sobre SQLCipher.

```bash
flutter pub get
dart run build_runner build --delete-conflicting-outputs
flutter test
flutter run --dart-define=APP_FLAVOR=guardia
flutter run --dart-define=APP_FLAVOR=recibo
flutter run --dart-define=APP_FLAVOR=bodega
```

`API_BASE` apunta al API. En el emulador de Android suele ser `http://10.0.2.2:8000`.

En Linux los tests abren `libsqlite3.so.0` (paquete `libsqlite3-0`) y no usan SQLCipher. El cifrado queda en `lib/data/encrypted_database.dart`, con `PRAGMA key`, sobre `sqlcipher_flutter_libs` en Android. Esa apertura no entra en el arranque web, así Chrome puede compilar el esqueleto.

Los tokens de sesión van a `flutter_secure_storage`. La cola `sync_queue` guarda cada hecho con `device_captured_at` y estado `PENDING_SYNC` antes de subirlo. Este corte deja el esqueleto de esa cola; las pantallas GUA, REC y BOD completas llegan en el corte de piso.
