import "dart:io";

import "package:drift/native.dart";
import "package:flutter_secure_storage/flutter_secure_storage.dart";
import "package:path/path.dart" as p;
import "package:path_provider/path_provider.dart";
import "package:sqlite3/open.dart";
import "package:sqlcipher_flutter_libs/sqlcipher_flutter_libs.dart";

import "database.dart";

Future<void> prepareSqlCipher() async {
  if (Platform.isAndroid) {
    await applyWorkaroundToOpenSqlCipherOnOldAndroidVersions();
    open.overrideFor(OperatingSystem.android, openCipherOnAndroid);
  }
}

String _escapeKey(String value) => value.replaceAll("'", "''");

Future<AppDatabase> openEncryptedDatabase() async {
  await prepareSqlCipher();
  const storage = FlutterSecureStorage();
  var passphrase = await storage.read(key: "wms_db_key");
  passphrase ??= DateTime.now().microsecondsSinceEpoch.toRadixString(16);
  await storage.write(key: "wms_db_key", value: passphrase);
  final folder = await getApplicationDocumentsDirectory();
  final file = File(p.join(folder.path, "wms_laredo.sqlite"));
  final key = _escapeKey(passphrase);
  return AppDatabase(
    NativeDatabase(
      file,
      setup: (raw) {
        raw.execute("PRAGMA key = '$key';");
      },
    ),
  );
}
